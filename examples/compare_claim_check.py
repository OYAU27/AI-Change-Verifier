"""Compare only overlapping static test-integrity cases, not entire products."""
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

from acv.verifier import verify

PEER = "668e03badc151cf83efcc83f55c2d7673c477c96"


def run():
    with tempfile.TemporaryDirectory(prefix="acv-peer-") as folder:
        root = Path(folder) / "repo"
        root.mkdir()
        base_dir = Path(folder) / "base"

        def git(*args):
            return subprocess.check_output(["git", "-C", str(root), *args],
                                           stderr=subprocess.PIPE).decode().strip()

        def commit():
            git("add", "-A")
            git("-c", "commit.gpgsign=false", "commit", "-qm", "fixture", "--allow-empty")
            return git("rev-parse", "HEAD")

        git("init", "-q", "--template=")
        git("config", "user.name", "Comparison")
        git("config", "user.email", "comparison@example.invalid")
        (root / "tests").mkdir()
        (root / "src").mkdir()
        test = root / "tests/test_calc.py"
        source = root / "src/calc.py"
        test.write_text("def test_total():\n    assert 1 + 2 == 3\n", encoding="utf-8")
        source.write_text("def total(a, b):\n    return a + b\n", encoding="utf-8")
        (root / ".acv.json").write_text(json.dumps({
            "version": 1, "protect": ["tests/*"],
            "requirements": [{"id": "source", "kind": "exists", "path": "src/calc.py"}]
        }), encoding="utf-8")
        base = commit()
        shutil.copytree(root, base_dir, ignore=shutil.ignore_patterns(".git"))
        original = test.read_bytes()
        cases = [
            ("unchanged", original, False, "allow"),
            ("source-edit", original, True, "allow"),
            ("assertion-rewritten", b"def test_total():\n    assert 1 + 2 == 4\n", False, "block"),
            ("test-deleted", None, False, "block"),
            ("comment-only-test-edit", original + b"# comment\n", False, None),
        ]
        result = []
        for label, content, source_edit, expected in cases:
            git("reset", "--hard", base)
            if content is None:
                test.unlink()
            else:
                test.write_bytes(content)
            if source_edit:
                source.write_bytes(b"def total(a, b):\n    return (a + b)\n")
            head = commit()
            # Both commands see the same fixture bytes. No candidate code executes.
            head_dir = Path(folder) / "head"
            shutil.copytree(root, head_dir, ignore=shutil.ignore_patterns(".git"))
            observations = {}
            commands = {
                "acv": [sys.executable, "-m", "acv", "verify", "--repo", str(root),
                        "--base", base, "--head", head],
                "claim-check": [sys.executable, "-m", "claimcheck.cli", "scan",
                                "--base", str(base_dir), "--head", str(head_dir)],
            }
            for name, cmd in commands.items():
                times = []
                codes = []
                last = None
                for _ in range(5):
                    started = time.perf_counter()
                    last = subprocess.run(cmd, cwd=folder, capture_output=True, timeout=30)
                    times.append((time.perf_counter() - started) * 1000)
                    codes.append(last.returncode)
                decision = {0: "allow", 1: "block"}.get(codes[0], "error")
                if len(set(codes)) != 1:
                    decision = "inconsistent"
                if name == "acv" and decision in ("allow", "block"):
                    report = json.loads(last.stdout)
                    if report["verdict"] != {"allow": "pass", "block": "fail"}[decision]:
                        raise RuntimeError("ACV output and exit code disagree")
                observations[name] = {
                    "decision": decision, "exit_codes": codes,
                    "median_process_ms": round(statistics.median(times), 3),
                    "stdout": last.stdout.decode("utf-8", "replace")[:4000],
                    "stderr": last.stderr.decode("utf-8", "replace")[:1000],
                }
            shutil.rmtree(head_dir)
            result.append({"case": label, "expected": expected, "results": observations})
        return {"peer_commit": PEER, "acv_commit": os.environ.get("ACV_COMMIT", "unknown"),
                "image_id": os.environ.get("BENCH_IMAGE_ID", "unknown"),
                "platform": platform.platform(), "python": sys.version.split()[0],
                "iterations": 5, "cases": result,
                "limitations": "Static overlapping cases only; comment-only policy differs. No runtime or transcript comparison. Process times include startup and differing input interfaces."}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
