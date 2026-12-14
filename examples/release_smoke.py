"""Exercise the installed distribution, not the source tree.

All commands and keys are synthetic fixtures; no candidate or production code
is executed. The package job runs this after installing the built wheel.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from jsonschema import Draft202012Validator


def run():
    command = shutil.which("acv")
    if not command:
        raise RuntimeError("installed acv executable not found")
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    with tempfile.TemporaryDirectory(prefix="acv-release-") as directory:
        outer = Path(directory)
        repo = outer / "fixture"
        repo.mkdir()

        def execute(args, expected=0):
            result = subprocess.run(args, cwd=repo, env=env, capture_output=True,
                                    text=True, encoding="utf-8", timeout=60)
            if result.returncode != expected:
                raise RuntimeError(f"unexpected exit {result.returncode}, expected {expected}: {args}\n{result.stderr}")
            return result.stdout

        def acv(*args, expected=0):
            return execute([command, *map(str, args)], expected)

        def git(*args):
            return execute(["git", *args]).strip()

        def commit(message):
            git("add", "-A")
            git("commit", "-qm", message)
            return git("rev-parse", "HEAD")

        git("init", "-q")
        git("config", "user.name", "Release fixture")
        git("config", "user.email", "release@example.invalid")
        acv("init", "--require", "src/feature.txt", "--allow", "src/*", "--protect", "tests/*")
        contract_file = repo / ".acv.json"
        contract = json.loads(contract_file.read_bytes())
        contract["requirements"].append({"id": "runtime", "kind": "runtime", "check": "fixture-v1"})
        contract_file.write_text(json.dumps(contract), encoding="utf-8")
        (repo / "tests").mkdir()
        (repo / "tests/check.txt").write_text("protected", encoding="utf-8")
        base = commit("approved baseline")
        (repo / "src").mkdir()
        (repo / "src/feature.txt").write_bytes(b"approved")
        head = commit("candidate")
        args = ["verify", "--repo", repo, "--base", base, "--head", head]
        schemas = {name: json.loads(acv("schema", name)) for name in ("contract", "evidence", "report")}
        for schema in schemas.values():
            Draft202012Validator.check_schema(schema)
        Draft202012Validator(schemas["contract"]).validate(contract)
        missing = json.loads(acv(*args, expected=2))
        assert missing["verdict"] == "unverified"

        plan = outer / "trusted-plan.json"
        plan.write_text(json.dumps([{"id": "runtime", "check": "fixture-v1",
            "argv": [sys.executable, "-I", "-c",
                     "from pathlib import Path; assert Path('src/feature.txt').read_bytes()==b'approved'"],
            "timeout": 30}]), encoding="utf-8")
        observations = outer / "observations"
        digest = acv("observe", "--repo", repo, "--base", base, "--head", head,
                     "--plan", plan, "--output-dir", observations, "--isolated-environment").strip()
        evidence = observations / "observation.json"
        Draft202012Validator(schemas["evidence"]).validate(json.loads(evidence.read_bytes()))

        private = outer / "supervisor.pem"
        public = outer / "supervisor.pub"
        signature = outer / "observation.sig"
        execute(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private)])
        execute(["openssl", "pkey", "-in", str(private), "-pubout", "-out", str(public)])
        assert acv("attest", "sign", "--evidence", evidence, "--private-key", private,
                   "--output", signature).strip() == digest
        assert acv("attest", "verify", "--evidence", evidence, "--signature", signature,
                   "--public-key", public).strip() == digest

        verified_args = [*args, "--evidence", evidence, "--evidence-sha256", digest]
        report = json.loads(acv(*verified_args))
        Draft202012Validator(schemas["report"]).validate(report)
        assert report["verdict"] == "pass"
        sarif = json.loads(acv(*verified_args, "--format", "sarif"))
        assert sarif["version"] == "2.1.0"
        output = outer / "report.html"
        acv(*verified_args, "--format", "html", "--output", output)
        assert "AI Change Verifier" in output.read_text(encoding="utf-8")
        acv(*verified_args, "--format", "html", "--output", output, expected=3)
        with evidence.open("ab") as stream:
            stream.write(b"\n")
        acv(*verified_args, expected=3)
        acv("attest", "verify", "--evidence", evidence, "--signature", signature,
            "--public-key", public, expected=3)

        (repo / "tests/check.txt").unlink()
        new_head = commit("protected deletion")
        failure = json.loads(acv("verify", "--repo", repo, "--base", base, "--head", new_head, expected=1))
        assert failure["verdict"] == "fail"
        assert {"code": "protected-change", "path": "tests/check.txt"} in failure["findings"]
        Draft202012Validator(schemas["report"]).validate(failure)
        print(json.dumps({"installed_cli": acv("--version").strip(),
                          "checks": ["init", "schema", "unverified", "observer", "signature",
                                     "pass", "sarif", "html", "no-overwrite", "tamper", "protected-deletion"],
                          "result": "pass"}, indent=2))


if __name__ == "__main__":
    run()
