import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from acv.git import VerificationError
from acv.observer import observe
from acv.verifier import verify
from acv.html_report import render


class ObserverTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.root = self.folder / "candidate"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.root / ".acv.json").write_text(json.dumps({
            "version": 1, "requirements": [
                {"id": "behavior", "kind": "runtime", "check": "trusted-v1"}]
        }), encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "baseline")
        self.base = self.git("rev-parse", "HEAD")
        self.plan = self.folder / "plan.json"
        self.out = self.folder / "observations"

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.PIPE).decode().strip()

    def setup_plan(self, code="print('trusted fixture')", check="trusted-v1"):
        self.plan.write_text(json.dumps([{"id": "behavior", "check": check,
            "argv": [sys.executable, "-I", "-c", code], "timeout": 30}]), encoding="utf-8")

    def collect(self, **kwargs):
        return observe(self.root, self.base, self.base, self.plan, self.out,
                       isolated=kwargs.pop("isolated", True), **kwargs)

    def test_actual_execution_and_verify(self):
        self.setup_plan()
        digest = self.collect()
        log = (self.out / "check-001.log").read_bytes()
        self.assertIn(b"trusted fixture", log)
        bundle = self.out / "observation.json"
        data = json.loads(bundle.read_bytes())
        self.assertEqual(data["checks"][0]["log_sha256"], hashlib.sha256(log).hexdigest())
        report = verify(self.root, self.base, self.base, evidence_path=bundle, evidence_sha256=digest)
        self.assertEqual(report["verdict"], "pass")

    def test_actual_failed_command(self):
        self.setup_plan("raise SystemExit(7)")
        digest = self.collect()
        report = verify(self.root, self.base, self.base,
                        evidence_path=self.out / "observation.json", evidence_sha256=digest)
        self.assertEqual(report["verdict"], "fail")

    def test_requires_acknowledgement(self):
        self.setup_plan()
        with self.assertRaises(VerificationError):
            self.collect(isolated=False)
        self.assertFalse(self.out.exists())

    def test_dirty_checkout(self):
        self.setup_plan()
        (self.root / "untracked").write_text("dirty")
        with self.assertRaises(VerificationError):
            self.collect()
        self.assertFalse(self.out.exists())

    def test_reject_unapproved_check(self):
        self.setup_plan(check="wrong")
        with self.assertRaises(VerificationError):
            self.collect()

    def test_reject_plan_in_checkout(self):
        self.plan = self.root / "plan.json"
        self.setup_plan()
        self.git("add", "-A")
        self.git("commit", "-qm", "plan")
        with self.assertRaises(VerificationError):
            observe(self.root, self.base, "HEAD", self.plan, self.out, isolated=True)

    def test_detect_checkout_mutation(self):
        self.setup_plan("from pathlib import Path; Path('dirty').write_text('x')")
        with self.assertRaises(VerificationError):
            self.collect()
        self.assertFalse((self.out / "observation.json").exists())

    def test_no_overwrite(self):
        self.setup_plan()
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            self.collect()

    def test_html_escapes_candidate_content(self):
        report = verify(self.root, self.base, self.base)
        report["requirements"][0]["id"] = "<script>alert(1)</script>"
        report["changed_paths"] = ['<img src=x onerror=alert(1)>']
        html = render(report)
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img ", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("Content-Security-Policy", html)


if __name__ == "__main__":
    unittest.main()
