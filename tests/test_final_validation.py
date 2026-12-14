import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from acv.contract import validate_path
from acv.evidence import read_evidence
from acv.git import VerificationError
from acv.reporting import sarif


class FinalValidationTests(unittest.TestCase):
    def test_nonportable_paths(self):
        for path in ("a\nb", "a\rb", "a\tb", "a\x7fb", "a\ud800b", "../x", "C:x", "a\\b"):
            with self.subTest(path=repr(path)), self.assertRaises(VerificationError):
                validate_path(path)
        self.assertEqual(validate_path("자료/기능.py"), "자료/기능.py")

    def test_malformed_evidence_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            for field, value in (("base", "not-a-commit"), ("head", 3), ("contract_sha256", "0"*63)):
                data = {"version": 1, "base": "a"*40, "head": "b"*40,
                        "contract_sha256": "c"*64, "checks": []}
                data[field] = value
                raw = json.dumps(data).encode()
                path.write_bytes(raw)
                with self.subTest(field=field), self.assertRaises(VerificationError):
                    read_evidence(path, hashlib.sha256(raw).hexdigest())

    def test_sarif_preserves_non_utf8_git_path_bytes(self):
        report = {"verdict": "fail", "base": "a", "head": "b", "contract_sha256": "c",
                  "requirements": [], "findings": [{"code": "outside-scope", "path": "bad\udcff.py"}]}
        result = sarif(report)["runs"][0]["results"][0]
        self.assertEqual(result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"], "bad%FF.py")


if __name__ == "__main__":
    unittest.main()
