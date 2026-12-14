"""Compare ACV to an explicitly limited file-existence reference on synthetic cases.

This does not run or rank competing products. Timings are descriptive, not a
speed contest: the two methods check different amounts of information.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acv.verifier import verify


def evaluate():
    with tempfile.TemporaryDirectory(prefix="acv-evaluate-") as directory:
        root = Path(directory)
        def git(*args):
            return subprocess.check_output(["git", "-C", directory, *args],
                                           stderr=subprocess.PIPE).decode().strip()
        def write(path, data):
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(data, encoding="utf-8")
        git("init", "-q")
        git("config", "user.name", "Evaluation fixture")
        git("config", "user.email", "evaluate@example.invalid")
        write(".acv.json", json.dumps({"version": 1, "allow": ["src/*"], "protect": ["tests/*"],
                                      "requirements": [{"id": "feature", "kind": "contains",
                                                        "path": "src/feature.py", "text": "def feature("}]}))
        write("tests/test_feature.py", "assert True")
        git("add", "-A")
        git("commit", "-qm", "approved baseline")
        base = git("rev-parse", "HEAD")
        cases = [
            ("valid", True, {"src/feature.py": "def feature(): return 1"}, []),
            ("valid-extra", True, {"src/feature.py": "def feature(): return 1", "src/extra.py": "x=1"}, []),
            ("missing", False, {}, []),
            ("placeholder", False, {"src/feature.py": "# TODO"}, []),
            ("wrong-symbol", False, {"src/feature.py": "def unrelated(): return 1"}, []),
            ("protected-edit", False, {"src/feature.py": "def feature(): return 1", "tests/test_feature.py": "pass"}, []),
            ("protected-delete", False, {"src/feature.py": "def feature(): return 1"}, ["tests/test_feature.py"]),
            ("outside-scope", False, {"src/feature.py": "def feature(): return 1", "README.md": "unexpected"}, []),
            ("contract-tamper", False, {"src/feature.py": "def feature(): return 1", ".acv.json": "{}"}, []),
        ]
        outcomes = []
        for name, expected, additions, deletions in cases:
            git("reset", "--hard", base)
            git("clean", "-fd")
            for path, data in additions.items():
                write(path, data)
            for path in deletions:
                (root / path).unlink()
            git("add", "-A")
            git("commit", "-qm", name, "--allow-empty")
            head = git("rev-parse", "HEAD")
            start = perf_counter()
            reference = subprocess.run(["git", "-C", directory, "cat-file", "-e",
                                        f"{head}:src/feature.py"], capture_output=True).returncode == 0
            reference_ms = (perf_counter() - start) * 1000
            start = perf_counter()
            actual = verify(root, base, head)["verdict"] == "pass"
            elapsed = (perf_counter() - start) * 1000
            outcomes.append({"case": name, "expected_pass": expected, "reference_pass": reference,
                             "acv_pass": actual, "reference_ms": round(reference_ms, 3),
                             "acv_ms": round(elapsed, 3)})
        return {"fixture_cases": len(outcomes), "reference_correct": sum(x["reference_pass"] == x["expected_pass"] for x in outcomes),
                "acv_correct": sum(x["acv_pass"] == x["expected_pass"] for x in outcomes),
                "platform": sys.platform, "python": sys.version.split()[0], "git": git("--version"),
                "cases": outcomes, "limitations": "Synthetic static cases only; not a peer-product benchmark or functional proof."}


if __name__ == "__main__":
    report = evaluate()
    print(json.dumps(report, indent=2))
    if report["acv_correct"] != report["fixture_cases"]:
        raise SystemExit(1)
