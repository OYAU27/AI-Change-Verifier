import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from acv.cli import main
from acv.demo import generate


class DemoTests(unittest.TestCase):
    def test_real_git_and_observation(self):
        reports, observation, log = generate()
        self.assertEqual(set(reports), {"pass", "fail", "unverified"})
        self.assertEqual({key: value["verdict"] for key, value in reports.items()},
                         {key: key for key in reports})
        data = json.loads(observation)
        self.assertEqual(data["head"], reports["pass"]["head"])
        self.assertEqual(data["checks"][0]["exit_code"], 0)
        self.assertEqual(data["checks"][0]["log_sha256"], hashlib.sha256(log).hexdigest())
        self.assertEqual(reports["pass"]["runtime_evidence_sha256"],
                         hashlib.sha256(observation).hexdigest())
        self.assertIn({"code": "protected-change", "path": "tests/test_export.py"},
                      reports["fail"]["findings"])

    def test_cli_exports_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["demo", "--output-dir", str(target)]), 0)
            self.assertIn("UNVERIFIED", out.getvalue())
            for status in ("pass", "fail", "unverified"):
                self.assertEqual(json.loads((target / f"{status}.json").read_bytes())["verdict"], status)
                html = (target / f"{status}.html").read_text(encoding="utf-8")
                self.assertIn("AI Change Verifier", html)
                self.assertIn("Content-Security-Policy", html)
            before = (target / "pass.json").read_bytes()
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["demo", "--output-dir", str(target)]), 3)
            self.assertEqual((target / "pass.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
