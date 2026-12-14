"""Synthetic correctness and elapsed-time benchmark; not a competitor comparison."""
import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acv.verifier import verify


def run(size, iterations):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        def git(*args):
            return subprocess.check_output(["git", "-C", folder, *args],
                                           stderr=subprocess.PIPE).decode().strip()
        git("init", "-q")
        git("config", "user.name", "Benchmark")
        git("config", "user.email", "bench@example.invalid")
        (root / "src").mkdir()
        for i in range(size):
            (root / "src" / f"{i:05d}.txt").write_text(f"{i}\n", encoding="utf-8")
        (root / ".acv.json").write_text(json.dumps({
            "version": 1, "allow": ["src/*"], "protect": ["test.py"],
            "requirements": [{"id": "feature", "kind": "contains",
                              "path": "src/new.txt", "text": "implemented"}]
        }), encoding="utf-8")
        (root / "test.py").write_text("assert True", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "baseline")
        base = git("rev-parse", "HEAD")
        scenarios = [("missing", base, "fail")]
        (root / "src/new.txt").write_text("implemented", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "valid")
        scenarios.append(("valid", git("rev-parse", "HEAD"), "pass"))
        (root / "test.py").write_text("pass", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "protected mutation")
        scenarios.append(("protected-mutation", git("rev-parse", "HEAD"), "fail"))
        results = []
        for name, head, expected in scenarios:
            times = []
            for _ in range(iterations):
                start = perf_counter()
                report = verify(root, base, head)
                times.append((perf_counter() - start) * 1000)
                if report["verdict"] != expected:
                    raise RuntimeError(f"incorrect verdict for {name}")
            results.append({"scenario": name, "expected": expected,
                            "median_ms": round(median(times), 2)})
        return {"fixture_files": size, "iterations": iterations, "results": results,
                "python": sys.version.split()[0], "platform": sys.platform,
                "git": git("--version"), "limitations": "Synthetic fixture; no competitor measurement."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=1000)
    parser.add_argument("--iterations", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.files <= 20000 or not 1 <= args.iterations <= 50:
        parser.error("files must be 1–20000 and iterations 1–50")
    print(json.dumps(run(args.files, args.iterations), indent=2))
