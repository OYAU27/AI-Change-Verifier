"""Compare decisions on MaruCheck's published quota fixture, not equivalent semantics."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from acv.verifier import verify

PEER = "06f0522fd733395ece621dc4377049bde38c634c"


def main():
    peer = Path("/peer")
    fixture = peer / "examples/quota-app"
    with tempfile.TemporaryDirectory(prefix="acv-maru-") as folder:
        root = Path(folder)
        target = root / "acv"
        target.mkdir()
        def git(*args):
            return subprocess.check_output(["git", "-C", str(target), *args],
                                           stderr=subprocess.PIPE).decode().strip()
        def commit(label):
            git("add", "-A")
            git("-c", "commit.gpgsign=false", "commit", "-qm", label)
            return git("rev-parse", "HEAD")
        git("init", "-q", "--template=")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        for path in ("src", "tests", "contracts"):
            shutil.copytree(fixture / path, target / path)
        for path in ("package.json", "observations.json", "vitest.config.mjs"):
            shutil.copy2(fixture / path, target / path)
        # A reviewer explicitly protects the test paths. This is a different
        # policy from MaruCheck's independent behavioral contract.
        (target / ".acv.json").write_text(json.dumps({
            "version": 1, "protect": ["src/*.test.ts", "tests/*", "contracts/*"],
            "requirements": [{"id": "quota-source", "kind": "exists", "path": "src/quota.ts"}]
        }), encoding="utf-8")
        base = commit("approved baseline")
        control = verify(target, base, base)
        shutil.copytree(fixture / "agent-change/src", target / "src", dirs_exist_ok=True)
        head = commit("candidate")
        acv = verify(target, base, head)
        # Run the upstream documented example, with its dependencies preinstalled.
        # No candidate project or package install can access the network at this stage.
        workspace = root / "maru"
        workspace.mkdir()
        shutil.copytree(Path("/fixture-deps/node_modules"), workspace / "node_modules",
                        symlinks=True)
        proc = subprocess.run(["node", str(fixture / "run.mjs"), "--dir", str(workspace)],
                              cwd=peer, capture_output=True, timeout=180)
        log = (proc.stdout + proc.stderr).decode("utf-8", "replace")
        print(json.dumps({
            "peer_commit": PEER, "acv_commit": os.environ.get("ACV_COMMIT", "unknown"),
            "acv_control": control["verdict"], "acv_candidate": acv["verdict"],
            "acv_findings": acv["findings"],
            "maru_demo_exit_code": proc.returncode, "maru_demo_log": log[-24000:],
            "scope": "Same upstream quota fixture; ACV protects reviewed test paths, MaruCheck tests behavioral invariants. Not a common accuracy or latency ranking."
        }, indent=2))
        if control["verdict"] != "pass" or acv["verdict"] != "fail":
            return 1
        if proc.returncode != 0 or "by the approved contract while the agent's own suite stayed green" not in log:
            return 2
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
