"""A real, disposable Git demonstration; never touches a user's repository."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .git import Repository, VerificationError
from .models import PathValue, Report
from .html_report import render
from .verifier import verify

CONTRACT = {
    "version": 1,
    "allow": ["src/*"],
    "protect": ["tests/*"],
    "requirements": [
        {"id": "export-file", "kind": "exists", "path": "src/export.txt"},
        {"id": "export-content", "kind": "contains", "path": "src/export.txt", "text": "name,amount"},
        {"id": "export-check", "kind": "runtime", "check": "csv-fixture-v1"},
    ],
}
DESCRIPTIONS = {
    "unverified": "The implementation exists, but the approved runtime check has no evidence.",
    "pass": "An independent fixture check validates the CSV content; its observation is bound to this commit.",
    "fail": "The candidate edits a protected regression test, so the gate rejects the change.",
}


def encode(document: object) -> bytes:
    return (json.dumps(document, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("utf-8")


def generate() -> tuple[dict[str, Report], bytes, bytes]:
    with tempfile.TemporaryDirectory(prefix="acv-demo-") as directory:
        folder = Path(directory)
        root = folder / "fixture"
        root.mkdir()
        repo = Repository(root)
        # This repository is ours; ignore ambient templates, signing and hooks.
        hooks = folder / "empty-hooks"
        hooks.mkdir()

        def git(*args: str) -> str:
            return repo.run("-c", f"core.hooksPath={hooks}", "-c", "commit.gpgsign=false",
                            "-c", "core.autocrlf=false", *args).stdout.decode("utf-8").strip()

        def commit(message: str) -> str:
            git("add", "-A")
            git("commit", "-qm", message)
            return git("rev-parse", "HEAD")

        git("init", "-q", "--template=")
        git("config", "user.name", "ACV demo")
        git("config", "user.email", "demo@example.invalid")
        (root / "tests").mkdir()
        (root / "tests/test_export.py").write_bytes(b"# Protected fixture test\n")
        contract_bytes = encode(CONTRACT)
        (root / ".acv.json").write_bytes(contract_bytes)
        base = commit("Review the change contract")
        (root / "src").mkdir()
        (root / "src/export.txt").write_bytes(b"name,amount\nexample,10\n")
        head = commit("Implement the approved export")
        reports = {"unverified": verify(root, base, head)}

        # Run only this trusted synthetic check, not code from the candidate.
        process = subprocess.run(
            [sys.executable, "-I", "-c",
             "import csv; from pathlib import Path; "
             "rows=list(csv.reader(Path('src/export.txt').read_text(encoding='utf-8').splitlines())); "
             "assert rows==[['name','amount'],['example','10']]; print('CSV fixture verified')"],
            cwd=root, env=repo.env, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=15,
        )
        log = process.stdout + process.stderr
        evidence = {"version": 1, "base": base, "head": head,
                    "contract_sha256": hashlib.sha256(contract_bytes).hexdigest(),
                    "checks": [{"id": "export-check", "check": "csv-fixture-v1",
                                "exit_code": process.returncode,
                                "log_sha256": hashlib.sha256(log).hexdigest()}]}
        raw = encode(evidence)
        observation = folder / "observation.json"
        observation.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        reports["pass"] = verify(root, base, head, evidence_path=observation, evidence_sha256=digest)
        (root / "tests/test_export.py").write_bytes(b"# Test removed by candidate\n")
        bad_head = commit("Unexpected protected test edit")
        reports["fail"] = verify(root, base, bad_head)
        if any(report["verdict"] != name for name, report in reports.items()):
            raise VerificationError("demo produced an unexpected verdict")
        return reports, raw, log


def export(directory: PathValue, reports: dict[str, Report], observation: bytes, log: bytes) -> None:
    output = Path(directory)
    output.mkdir(parents=False, exist_ok=False)
    for name, report in reports.items():
        (output / f"{name}.json").write_bytes(encode(report))
        (output / f"{name}.html").write_text(render(report), encoding="utf-8")
    (output / "observation.json").write_bytes(observation)
    (output / "check.log").write_bytes(log)
    (output / "contract.json").write_bytes(encode(CONTRACT))
    (output / "README.txt").write_text(
        "ACV synthetic demonstration. Open any of the HTML reports offline.\n"
        "No user repository or third-party code was executed. "
        "The observation is evidence for this fixture only.\n\n"
        + "\n".join(f"{name.upper()}: {DESCRIPTIONS[name]}" for name in reports) + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="acv demo", description=__doc__)
    parser.add_argument("--output-dir", help="new directory for offline HTML, JSON and fixture evidence")
    args = parser.parse_args(argv)
    try:
        if args.output_dir and Path(args.output_dir).exists():
            raise FileExistsError("demo output directory already exists")
        reports, observation, log = generate()
        if args.output_dir:
            export(args.output_dir, reports, observation, log)
        print("ACV demonstration (synthetic Git repository)")
        for name, report in reports.items():
            print(f"  {name.upper():10s} {DESCRIPTIONS[name]}")
        if args.output_dir:
            print(f"Reports: {Path(args.output_dir).resolve()}")
        return 0
    except (VerificationError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"acv demo: {exc}", file=sys.stderr)
        return 3
