import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from acv.contract import load
from acv.git import VerificationError
from acv.verifier import verify


class VerifierTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.contract = {"version": 1, "allow": ["src/*", "tests/*"],
                         "protect": ["tests/regression/*"],
                         "requirements": [
                             {"id": "a", "kind": "exists", "path": "src/export.py"},
                             {"id": "b", "kind": "contains", "path": "src/export.py", "text": "def export("},
                             {"id": "c", "kind": "changed", "path": "src/export.py"}]}
        self.write("tests/regression/test_export.py", "assert True\n")
        self.write("README.md", "fixture")
        self.baseline()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.PIPE).decode().strip()

    def write(self, path, content):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture", "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def baseline(self):
        self.write(".acv.json", json.dumps(self.contract))
        self.base = self.commit()

    def valid(self):
        self.write("src/export.py", "def export():\n    return 1\n")

    def check(self):
        return verify(self.root, self.base, self.commit())

    def test_pass(self):
        self.valid()
        report = self.check()
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["changed_paths"], ["src/export.py"])
        self.assertEqual(len(report["requirements"][1]["evidence"]["sha256"]), 64)

    def test_missing(self):
        self.assertEqual(self.check()["verdict"], "fail")

    def test_literal_missing(self):
        self.write("src/export.py", "pass")
        self.assertEqual(self.check()["requirements"][1]["status"], "fail")

    def test_protected_change(self):
        self.valid()
        self.write("tests/regression/test_export.py", "pass")
        self.assertEqual(self.check()["verdict"], "fail")

    def test_protected_deletion(self):
        self.valid()
        (self.root / "tests/regression/test_export.py").unlink()
        self.assertEqual(self.check()["verdict"], "fail")

    def test_protected_rename(self):
        self.valid()
        (self.root / "tests/regression/test_export.py").rename(self.root / "tests/test_export.py")
        self.assertEqual(self.check()["verdict"], "fail")

    def test_scope(self):
        self.valid()
        self.write("README.md", "other")
        self.assertIn({"code": "outside-scope", "path": "README.md"}, self.check()["findings"])

    def test_contract_tamper(self):
        self.valid()
        self.write(".acv.json", "{}")
        report = self.check()
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(len(report["requirements"]), 3)

    def test_runtime_unverified(self):
        self.contract["requirements"].append({"id": "d", "kind": "runtime"})
        self.baseline()
        self.valid()
        self.assertEqual(self.check()["verdict"], "unverified")

    def test_failure_precedence(self):
        self.contract["requirements"].append({"id": "d", "kind": "runtime"})
        self.baseline()
        self.assertEqual(self.check()["verdict"], "fail")

    def test_absent_tree(self):
        self.contract["requirements"].append({"id": "d", "kind": "absent", "path": "src/obsolete"})
        self.baseline()
        self.valid()
        self.assertEqual(self.check()["verdict"], "pass")
        self.write("src/obsolete/file", "x")
        self.assertEqual(self.check()["verdict"], "fail")

    def test_uncommitted_ignored(self):
        self.valid()
        self.assertEqual(verify(self.root, self.base, self.base)["verdict"], "fail")

    def test_unrelated_direction(self):
        self.valid()
        head = self.commit()
        with self.assertRaises(VerificationError):
            verify(self.root, head, self.base)

    def test_invalid_ref(self):
        with self.assertRaises(VerificationError):
            verify(self.root, "--help", self.base)

    def test_missing_contract(self):
        with self.assertRaises(VerificationError):
            verify(self.root, self.base, self.base, "missing.json")

    def test_duplicate_json(self):
        with self.assertRaises(VerificationError):
            load(b'{"version":1,"version":1}')

    def test_invalid_path(self):
        self.contract["requirements"][0]["path"] = "../secret"
        with self.assertRaises(VerificationError):
            load(json.dumps(self.contract).encode())

    def test_duplicate_id(self):
        self.contract["requirements"].append(self.contract["requirements"][0])
        with self.assertRaises(VerificationError):
            load(json.dumps(self.contract).encode())

    def test_empty_allow(self):
        self.contract["allow"] = []
        self.baseline()
        self.valid()
        self.assertEqual(self.check()["verdict"], "fail")

    def test_unknown_kind(self):
        self.contract["requirements"][0]["kind"] = "magic"
        with self.assertRaises(VerificationError):
            load(json.dumps(self.contract).encode())

    def test_nan_rejected(self):
        with self.assertRaises(VerificationError):
            load(b'{"version":1,"requirements":NaN}')

    def test_report_deterministic(self):
        self.valid()
        head = self.commit()
        self.assertEqual(verify(self.root, self.base, head), verify(self.root, self.base, head))

    def runtime_fixture(self, exit_code=0):
        self.contract["requirements"].append(
            {"id": "behavior", "kind": "runtime", "check": "export-integration-v1"})
        self.baseline()
        self.valid()
        head = self.commit()
        initial = verify(self.root, self.base, head)
        evidence = {"version": 1, "base": self.base, "head": head,
                    "contract_sha256": initial["contract_sha256"],
                    "checks": [{"id": "behavior", "check": "export-integration-v1",
                                "exit_code": exit_code, "log_sha256": "a" * 64}]}
        return head, evidence

    def pinned(self, head, evidence, digest=None):
        path = self.root / "observation.json"
        raw = json.dumps(evidence).encode("utf-8")
        path.write_bytes(raw)
        return verify(self.root, self.base, head, evidence_path=path,
                      evidence_sha256=digest or hashlib.sha256(raw).hexdigest())

    def test_runtime_observation_pass(self):
        head, evidence = self.runtime_fixture()
        self.assertEqual(self.pinned(head, evidence)["verdict"], "pass")

    def test_runtime_observation_failure(self):
        head, evidence = self.runtime_fixture(1)
        self.assertEqual(self.pinned(head, evidence)["verdict"], "fail")

    def test_runtime_observation_missing(self):
        head, evidence = self.runtime_fixture()
        evidence["checks"] = []
        self.assertEqual(self.pinned(head, evidence)["verdict"], "unverified")

    def test_runtime_observation_wrong_digest(self):
        head, evidence = self.runtime_fixture()
        with self.assertRaises(VerificationError):
            self.pinned(head, evidence, "0" * 64)

    def test_runtime_observation_replay(self):
        head, evidence = self.runtime_fixture()
        evidence["head"] = self.base
        with self.assertRaises(VerificationError):
            self.pinned(head, evidence)

    def test_runtime_wrong_check(self):
        head, evidence = self.runtime_fixture()
        evidence["checks"][0]["check"] = "different"
        with self.assertRaises(VerificationError):
            self.pinned(head, evidence)

    def test_runtime_duplicate_check(self):
        head, evidence = self.runtime_fixture()
        evidence["checks"].append(evidence["checks"][0])
        with self.assertRaises(VerificationError):
            self.pinned(head, evidence)

    def test_runtime_boolean_exit_code(self):
        head, evidence = self.runtime_fixture()
        evidence["checks"][0]["exit_code"] = False
        with self.assertRaises(VerificationError):
            self.pinned(head, evidence)

    def test_runtime_digest_without_file(self):
        with self.assertRaises(VerificationError):
            verify(self.root, self.base, self.base, evidence_sha256="0" * 64)


if __name__ == "__main__":
    unittest.main()
