import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from action_runner import run


class ActionRunnerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.repo / ".acv.json").write_text(json.dumps({
            "version": 1, "allow": ["feature.py"], "requirements": [
                {"id": "feature", "kind": "exists", "path": "feature.py"}]
        }), encoding="utf-8")
        self.base = self.commit()
        (self.repo / "feature.py").write_text("pass\n", encoding="utf-8")
        self.head = self.commit()
        self.output = self.root / "outputs"
        self.env = {"GITHUB_OUTPUT": str(self.output), "RUNNER_TEMP": str(self.root),
                    "ACV_BASE": self.base, "ACV_HEAD": self.head,
                    "ACV_REPOSITORY": str(self.repo), "ACV_CONTRACT": ".acv.json"}

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args],
                                       stderr=subprocess.PIPE).decode().strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def outputs(self):
        return dict(line.split("=", 1) for line in self.output.read_text(encoding="utf-8").splitlines())

    def test_pass_and_report(self):
        self.assertEqual(run(self.env), 0)
        result = self.outputs()
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(json.loads(Path(result["report"]).read_bytes())["head"], self.head)

    def test_missing_requirement(self):
        self.env["ACV_HEAD"] = self.base
        self.assertEqual(run(self.env), 1)
        self.assertEqual(self.outputs()["verdict"], "fail")

    def test_reject_ref_alias(self):
        self.env["ACV_BASE"] = "HEAD"
        self.assertEqual(run(self.env), 3)
        self.assertEqual(self.outputs(), {"verdict": "error", "report": ""})


if __name__ == "__main__":
    unittest.main()
