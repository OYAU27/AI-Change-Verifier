"""Reproducible synthetic demonstration; not external adoption evidence."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acv.verifier import verify


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        def git(*args):
            return subprocess.check_output(["git", "-C", folder, *args]).decode().strip()
        git("init", "-q")
        git("config", "user.name", "Demo")
        git("config", "user.email", "demo@example.invalid")
        (root / ".acv.json").write_text(json.dumps({
            "version": 1, "allow": ["feature.py"], "protect": ["test.py"],
            "requirements": [{"id": "feature", "kind": "exists", "path": "feature.py"}]
        }), encoding="utf-8")
        (root / "test.py").write_text("assert True", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "approved baseline")
        base = git("rev-parse", "HEAD")
        (root / "feature.py").write_text("def feature(): return 1", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "in-scope change")
        assert verify(root, base, "HEAD")["verdict"] == "pass"
        (root / "test.py").write_text("pass", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "protected test changed")
        report = verify(root, base, "HEAD")
        assert report["verdict"] == "fail"
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
