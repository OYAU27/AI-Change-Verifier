import contextlib
import io
import json
from importlib.resources import files
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from acv.cli import main
from acv.git import Repository, VerificationError
from acv.verifier import verify
try:
    from jsonschema import Draft202012Validator, ValidationError
except ImportError:
    Draft202012Validator = None


def schema(name):
    return json.loads(files("acv").joinpath("schemas", f"{name}-v1.json").read_text(encoding="utf-8"))


class BatchAndSchemaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.contract = {"version": 1, "allow": ["src/*"], "protect": ["tests/*"],
                         "requirements": [{"id": "a", "kind": "contains", "path": "src/a", "text": "hello"},
                                          {"id": "b", "kind": "contains", "path": "src/b", "text": "world"}]}
        (self.root / ".acv.json").write_text(json.dumps(self.contract), encoding="utf-8")
        self.base = self.commit()
        (self.root / "src").mkdir()
        (self.root / "src/a").write_bytes(b"hello\n\x00")
        (self.root / "src/b").write_bytes(b"world\n")
        self.head = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], stderr=subprocess.PIPE).decode().strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def test_batch_binary_and_cache(self):
        repo = Repository(self.root)
        tree = repo.tree(self.head)
        with patch.object(repo, "run", wraps=repo.run) as run:
            repo.prefetch([tree["src/a"], tree["src/b"], tree["src/a"]])
            self.assertEqual(run.call_count, 2)
            self.assertEqual(repo.read(tree["src/a"]), b"hello\n\x00")
            self.assertEqual(repo.read(tree["src/b"]), b"world\n")
            self.assertEqual(run.call_count, 2)

    def test_batch_budget_fails_closed(self):
        repo = Repository(self.root)
        tree = repo.tree(self.head)
        with patch("acv.git.MAX_TOTAL_BLOB", 3):
            with self.assertRaises(VerificationError):
                repo.prefetch([tree["src/a"], tree["src/b"]])
        self.assertEqual(repo.cache, {})

    def test_report_real_cli(self):
        output = self.root / "report.json"
        with contextlib.redirect_stdout(io.StringIO()):
            code = main(["--repo", str(self.root), "--base", self.base, "--head", self.head,
                         "--output", str(output)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.read_bytes()), verify(self.root, self.base, self.head))

    @unittest.skipUnless(Draft202012Validator, "install test extra for schema validation")
    def test_schemas_and_actual_report(self):
        for name in ("contract", "evidence", "report"):
            Draft202012Validator.check_schema(schema(name))
        Draft202012Validator(schema("contract")).validate(self.contract)
        report = verify(self.root, self.base, self.head)
        Draft202012Validator(schema("report")).validate(report)
        Draft202012Validator(schema("evidence")).validate({
            "version": 1, "base": self.base, "head": self.head,
            "contract_sha256": report["contract_sha256"], "checks": []})
        with self.assertRaises(ValidationError):
            Draft202012Validator(schema("contract")).validate({"version": 1, "requirements": []})

    def test_schema_cli(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["schema", "report"]), 0)
        self.assertEqual(json.loads(out.getvalue()), schema("report"))


if __name__ == "__main__":
    unittest.main()
