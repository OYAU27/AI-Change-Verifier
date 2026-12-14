"""Create a synthetic repository for the actual composite-action CI smoke test."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(tempfile.mkdtemp(prefix="acv-action-fixture-", dir=os.environ["RUNNER_TEMP"]))


def git(*args):
    return subprocess.check_output(["git", "-C", str(root), *args]).decode().strip()


git("init", "-q")
git("config", "user.name", "Fixture")
git("config", "user.email", "fixture@example.invalid")
(root / ".acv.json").write_text(json.dumps({
    "version": 1, "allow": ["feature.py"],
    "requirements": [{"id": "feature", "kind": "exists", "path": "feature.py"}]
}), encoding="utf-8")
git("add", "-A")
git("commit", "-qm", "approved baseline")
base = git("rev-parse", "HEAD")
(root / "feature.py").write_text("pass\n", encoding="utf-8")
git("add", "-A")
git("commit", "-qm", "candidate")
head = git("rev-parse", "HEAD")
with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
    out.write(f"repo={root}\nbase={base}\nhead={head}\n")
