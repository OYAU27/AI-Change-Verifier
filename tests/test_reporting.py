import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from acv.cli import main
from acv.reporting import sarif


class ReportingTests(unittest.TestCase):
    def test_sarif_findings(self):
        result = sarif({"verdict": "fail", "base": "base", "head": "head",
                        "contract_sha256": "a" * 64,
                        "findings": [{"code": "outside-scope", "path": "a b#c.py"}],
                        "requirements": [{"id": "run", "status": "unverified",
                                          "evidence": "missing"}]})
        self.assertEqual(result["version"], "2.1.0")
        run = result["runs"][0]
        self.assertEqual(run["properties"]["verdict"], "fail")
        self.assertEqual(run["results"][0]["locations"][0]["physicalLocation"]
                         ["artifactLocation"]["uri"], "a%20b%23c.py")
        self.assertEqual(run["results"][1]["level"], "warning")

    def test_sarif_pass(self):
        result = sarif({"verdict": "pass", "base": "base", "head": "head",
                        "contract_sha256": "a" * 64, "findings": [],
                        "requirements": [{"id": "a", "status": "pass", "evidence": {}}]})
        self.assertEqual(result["runs"][0]["results"], [])

    def test_init_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            path = Path(directory) / "contract.json"
            args = ["init", "--output", str(path), "--require", "src/main.py",
                    "--allow", "src/*", "--protect", "tests/*"]
            self.assertEqual(main(args), 0)
            before = path.read_bytes()
            self.assertEqual(json.loads(before)["requirements"][0]["path"], "src/main.py")
            self.assertEqual(main(args), 3)
            self.assertEqual(path.read_bytes(), before)

    def test_init_rejects_invalid_path(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            path = Path(directory) / "contract.json"
            self.assertEqual(main(["init", "--output", str(path), "--require", "../a"]), 3)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
