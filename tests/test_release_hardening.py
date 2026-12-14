"""Regression fixtures for v1.0.1 release hardening."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from acv.container_observer import Docker, materialize
from acv.contract import load
from acv.git import Repository, VerificationError
from acv.verifier import verify


class ReleaseHardeningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = Repository(self.root)
        self.git("init", "-q", "--template=")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.contract = {"version": 1, "allow": [], "protect": ["hidden"],
                         "requirements": [{"id": "existing", "kind": "exists", "path": "existing"}]}
        (self.root / ".acv.json").write_text(json.dumps(self.contract), encoding="utf-8")
        (self.root / "existing").write_text("fixture", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "baseline")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args, input_data=None):
        return self.repo.run(*args, input_data=input_data).stdout.decode("ascii").strip()

    def empty_tree_commit(self):
        empty = self.git("mktree", input_data=b"")
        original = self.repo.run("ls-tree", self.base).stdout
        tree = self.git("mktree", input_data=original + f"040000 tree {empty}\thidden\n".encode("ascii"))
        return self.git("commit-tree", tree, "-p", self.base, "-m", "add empty tree")

    def test_empty_tree_change_is_not_a_pass(self):
        head = self.empty_tree_commit()
        report = verify(self.root, self.base, head)
        self.assertEqual(report["verdict"], "fail")
        self.assertIn("hidden", report["changed_paths"])
        self.assertIn({"code": "protected-change", "path": "hidden"}, report["findings"])
        self.assertIn({"code": "outside-scope", "path": "hidden"}, report["findings"])

    def test_snapshot_rejects_empty_tree(self):
        head = self.empty_tree_commit()
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "snapshot"
            with self.assertRaisesRegex(VerificationError, "empty Git tree"):
                materialize(self.repo, head, output)
            self.assertFalse(output.exists())

    def test_tree_byte_limit_before_parse(self):
        with patch("acv.git.MAX_TREE_BYTES", 10), self.assertRaisesRegex(VerificationError, "byte limit"):
            self.repo.tree(self.base)

    def test_tree_entry_limit_before_parse(self):
        with patch("acv.git.MAX_TREE_ENTRIES", 1), self.assertRaisesRegex(VerificationError, "entry limit"):
            self.repo.tree(self.base)

    def test_malformed_or_duplicate_tree_fails_closed(self):
        item = b"100644 blob " + b"a"*40 + b"\texisting\0"
        for raw in (item + item, item[:-1], b"invalid\0"):
            with self.subTest(raw=raw), patch.object(self.repo, "tree_bytes", return_value=raw):
                with self.assertRaises(VerificationError):
                    self.repo.tree(self.base)

    def test_contract_complexity_limits(self):
        for key, value in (("allow", ["x"]*257), ("protect", ["x"*513]),
                           ("requirements", [{"id": str(i), "kind": "exists", "path": "x"}
                                             for i in range(1001)])):
            with self.subTest(key=key), self.assertRaises(VerificationError):
                load(json.dumps({**self.contract, key: value}).encode())

    def test_container_rejects_untrusted_entrypoint_mounts(self):
        for executable in ("/candidate/check", "/tmp/check", "/proc/self/exe",
                           "/sys/check", "/dev/check", "//candidate/check"):
            with self.subTest(executable=executable), self.assertRaises(VerificationError):
                Docker.create_args("fixture", "sha256:"+"a"*64, Path("/tmp/snapshot"), [executable])
        self.assertIn("/usr/local/bin/python", Docker.create_args(
            "fixture", "sha256:"+"a"*64, Path("/tmp/snapshot"), ["/usr/local/bin/python", "-I"]))


if __name__ == "__main__":
    unittest.main()
