import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from acv.container_observer import Docker, materialize, observe_container
from acv.desktop import Request, export, summary
from acv.git import Repository, VerificationError
from acv.verifier import verify


class ContainerDesktopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.root = self.folder / "repo"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        (self.root / ".acv.json").write_text(json.dumps({
            "version": 1, "requirements": [
                {"id": "feature", "kind": "exists", "path": "feature.txt"},
                {"id": "runtime", "kind": "runtime", "check": "fixture-v1"}]}), encoding="utf-8")
        self.base = self.commit()
        (self.root / "feature.txt").write_bytes(b"approved")
        self.head = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.PIPE).decode().strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def test_snapshot_exact(self):
        (self.root / "feature.txt").write_bytes(b"dirty")
        dest = self.folder / "snapshot"
        materialize(Repository(self.root), self.head, dest)
        self.assertEqual((dest / "feature.txt").read_bytes(), b"approved")
        self.assertFalse((dest / ".git").exists())

    def test_container_arguments(self):
        args = Docker.create_args("fixture", "sha256:" + "a"*64, Path("/tmp/snapshot"), ["/usr/bin/python", "-I"])
        for flag in ("--read-only", "--network", "--cap-drop", "--memory", "--pids-limit", "--user"):
            self.assertIn(flag, args)
        self.assertIn("none", args)
        self.assertIn("type=bind,source=" + str(Path("/tmp/snapshot")) + ",target=/candidate,readonly", args)
        self.assertNotIn("--privileged", args)

    def test_entrypoint_rejects_relative(self):
        with self.assertRaises(VerificationError):
            Docker.create_args("fixture", "sha256:" + "a"*64, Path("/tmp/snapshot"), ["python"])

    def test_acknowledgement(self):
        with self.assertRaises(VerificationError):
            observe_container(self.root, self.base, self.head, self.folder/"plan.json",
                              self.folder/"out", "sha256:" + "a"*64)

    def test_desktop_workflow(self):
        report = Request(str(self.root), self.base, self.head).run()
        self.assertIn("UNVERIFIED", summary(report))
        output = self.folder / "report.html"
        export(report, output, "html")
        self.assertIn("AI Change Verifier", output.read_text(encoding="utf-8"))
        with self.assertRaises(FileExistsError):
            export(report, output, "html")

    @unittest.skipUnless(sys.platform == "linux" and os.environ.get("ACV_DOCKER_IMAGE"), "requires isolated Linux Docker CI")
    def test_real_container(self):
        plan = self.folder / "plan.json"
        plan.write_text(json.dumps([{"id": "runtime", "check": "fixture-v1",
            "argv": ["/usr/local/bin/python", "-I", "-c",
                     "from pathlib import Path; import os; assert os.getuid()!=0; assert Path('feature.txt').read_bytes()==b'approved'; assert not Path('.git').exists(); assert not os.access('/candidate',os.W_OK); print('verified')"],
            "timeout": 30}]), encoding="utf-8")
        output = self.folder / "observations"
        digest = observe_container(self.root, self.base, self.head, plan, output,
                                   os.environ["ACV_DOCKER_IMAGE"], acknowledged=True)
        report = verify(self.root, self.base, self.head,
                        evidence_path=output/"observation.json", evidence_sha256=digest)
        self.assertEqual(report["verdict"], "pass")
        self.assertIn(b"verified", (output/"check-001.log").read_bytes())


if __name__ == "__main__":
    unittest.main()
