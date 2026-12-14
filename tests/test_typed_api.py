"""Exercise the typed entry point and module CLI without excluding their code."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from acv.typed_api import verify_report
from acv.verifier import verify


class TypedApiTests(unittest.TestCase):
    def test_typed_report_matches_core(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def git(*args):
                return subprocess.check_output(["git", "-C", folder, *args],
                                               stderr=subprocess.PIPE).decode().strip()
            git("init", "-q", "--template=")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            (root / ".acv.json").write_text(json.dumps({
                "version": 1, "requirements": [
                    {"id": "file", "kind": "exists", "path": "feature.txt"}]
            }), encoding="utf-8")
            (root / "feature.txt").write_text("approved", encoding="utf-8")
            git("add", "-A")
            git("-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
            base = git("rev-parse", "HEAD")
            self.assertEqual(verify_report(root, base, base), verify(root, base, base))
            self.assertEqual(verify_report(root, base, base)["verdict"], "pass")

    def test_module_version_entrypoint(self):
        with patch.object(sys, "argv", ["acv", "--version"]), contextlib.redirect_stdout(io.StringIO()) as output:
            with self.assertRaises(SystemExit) as result:
                runpy.run_module("acv", run_name="__main__")
        self.assertEqual(result.exception.code, 0)
        self.assertTrue(output.getvalue().strip())
