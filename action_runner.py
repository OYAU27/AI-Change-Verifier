"""Trusted composite-action entry point; never import candidate modules."""
import json
from collections.abc import Mapping
import os
from pathlib import Path
import re
import sys
import tempfile

# -I ignores the candidate cwd and PYTHONPATH; import the action's own package.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from acv.git import VerificationError
from acv.verifier import verify

OBJECT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
EXIT_CODES = {"pass": 0, "fail": 1, "unverified": 2}


def run(env: Mapping[str, str]) -> int:
    output = Path(env["GITHUB_OUTPUT"])
    verdict, report_path = "error", ""
    code = 3
    try:
        base, head = env["ACV_BASE"], env["ACV_HEAD"]
        if not OBJECT_ID.fullmatch(base) or not OBJECT_ID.fullmatch(head):
            raise VerificationError("Action requires full lowercase commit IDs")
        report = verify(env["ACV_REPOSITORY"], base, head, env["ACV_CONTRACT"])
        if (report["base"], report["head"]) != (base, head):
            raise VerificationError("resolved commit IDs differ from supplied identities")
        folder = Path(tempfile.mkdtemp(prefix="acv-report-", dir=env["RUNNER_TEMP"]))
        path = folder / "report.json"
        with path.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=True, sort_keys=True)
            stream.write("\n")
        report_path = str(path.resolve())
        if "\r" in report_path or "\n" in report_path:
            raise VerificationError("unsafe runner output path")
        verdict = report["verdict"]
        code = EXIT_CODES[verdict]
        print(f"ACV verdict: {verdict}; findings: {len(report['findings'])}")
    except (VerificationError, OSError, ValueError, KeyError) as exc:
        # Avoid interpreting candidate-controlled text as workflow commands.
        print("ACV error: " + repr(str(exc)), file=sys.stderr)
        report_path = ""
    with output.open("a", encoding="utf-8") as stream:
        stream.write(f"verdict={verdict}\nreport={report_path}\n")
    return code


if __name__ == "__main__":
    raise SystemExit(run(os.environ))
