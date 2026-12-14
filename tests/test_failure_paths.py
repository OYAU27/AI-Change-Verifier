"""Exercise documented rejection paths and real CLI entrypoints."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from acv import attestation as attest, cli, container_observer as container, desktop, observer
from acv.contract import load
from acv.evidence import read_evidence
from acv.git import Repository, VerificationError


class FailurePathTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "--template=")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.contract = {"version": 1, "requirements": [
            {"id": "file", "kind": "exists", "path": "feature"},
            {"id": "runtime", "kind": "runtime", "check": "fixture"}]}
        self.raw = json.dumps(self.contract).encode()
        (self.repo / ".acv.json").write_bytes(self.raw)
        (self.repo / "feature").write_bytes(b"approved")
        self.git("add", "-A")
        self.git("-c", "commit.gpgsign=false", "commit", "-qm", "baseline")
        self.base = self.git("rev-parse", "HEAD")
        self.evidence = self.root / "evidence.json"
        self.evidence.write_text(json.dumps({
            "version": 1, "base": self.base, "head": self.base,
            "contract_sha256": hashlib.sha256(self.raw).hexdigest(),
            "checks": [{"id": "runtime", "check": "fixture", "exit_code": 0,
                        "log_sha256": "a"*64}]}), encoding="utf-8")
        self.plan = self.root / "plan.json"
        self.plan.write_text(json.dumps([{"id": "runtime", "check": "fixture",
                              "argv": [str(Path(sys.executable).resolve()), "-I", "-c", "print('ok')"],
                              "timeout": 5}]), encoding="utf-8")

    def git(self, *args):
        return Repository(self.repo).run(*args).stdout.decode().strip()

    def command(self, argv, expected):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(argv), expected)

    def test_cli_real_reports_and_errors(self):
        args = ["verify", "--repo", str(self.repo), "--base", self.base, "--head", self.base]
        out = self.root / "report.html"
        self.command(args + ["--format", "html", "--output", str(out)], 2)
        self.assertIn("UNVERIFIED", out.read_text(encoding="utf-8"))
        self.command(args + ["--format", "html", "--output", str(out)], 3)
        self.command(args + ["--evidence", str(self.evidence)], 3)
        self.command(args + ["--evidence", str(self.evidence),
                             "--evidence-sha256", hashlib.sha256(self.evidence.read_bytes()).hexdigest()], 0)
        with patch("acv.desktop.main", side_effect=RuntimeError("fixture")):
            self.command(["desktop"], 3)
        with patch("acv.desktop.main", return_value=0):
            self.command(["desktop"], 0)

    def test_observer_cli_and_plan_rejections(self):
        args = ["--repo", str(self.repo), "--base", self.base, "--head", self.base,
                "--plan", str(self.plan), "--output-dir", str(self.root / "out")]
        self.command(["observe", *args], 3)
        self.command(["observe", *args, "--isolated-environment"], 0)
        self.assertTrue((self.root / "out/observation.json").is_file())
        self.command(["observe-container", *args, "--image", "sha256:"+"a"*64], 3)
        valid = json.loads(self.plan.read_bytes())[0]
        for value in ([], [{}], [valid, valid], [{**valid, "argv": []}],
                      [{**valid, "argv": ["relative"]}], [{**valid, "timeout": False}],
                      [{**valid, "timeout": 1801}], [{**valid, "check": "unapproved"}]):
            self.plan.write_text(json.dumps(value), encoding="utf-8")
            with self.subTest(value=value), self.assertRaises(VerificationError):
                observer.read_plan(self.plan, {"runtime": "fixture"})
        with patch("acv.observer.MAX_PLAN", 1), self.assertRaises(VerificationError):
            observer.read_plan(self.plan, {})
        with self.assertRaises(VerificationError):
            observer.outside(self.repo / "plan.json", self.repo.resolve())
        (self.repo / "dirty").write_bytes(b"untracked")
        with self.assertRaises(VerificationError):
            observer.clean_checkout(Repository(self.repo), self.base)
        with patch("acv.observer.MAX_LOG", 1), self.assertRaises(VerificationError):
            observer.hash_log(self.evidence)

    def test_contract_and_evidence_reject_bad_types(self):
        for rule in ({"id":"r","kind":"runtime","check":""},
                     {"id":"r","kind":"contains","path":"feature","text":""},
                     {"id":"r","kind":"contains","path":"feature","text":"\ud800"},
                     {"id":"r","kind":"exists","path":"feature","description":5}):
            with self.subTest(rule=rule), self.assertRaises(VerificationError):
                load(json.dumps({"version":1,"requirements":[rule]}).encode())
        raw = json.loads(self.evidence.read_bytes())
        for data in ({**raw, "checks": {}}, {**raw, "checks": [{"id":"r"}]},
                     {**raw, "checks": [{**raw["checks"][0],"exit_code": True}]},
                     {**raw, "checks": [{**raw["checks"][0],"id": ""}]}):
            data_bytes = json.dumps(data).encode()
            self.evidence.write_bytes(data_bytes)
            with self.subTest(data=data), self.assertRaises(VerificationError):
                read_evidence(self.evidence, hashlib.sha256(data_bytes).hexdigest())
        with self.assertRaises(VerificationError):
            read_evidence(self.evidence, "not-a-digest")
        with patch("acv.evidence.MAX_EVIDENCE_BYTES", 1), self.assertRaises(VerificationError):
            read_evidence(self.evidence, "a"*64)

    def test_attestation_capability_errors(self):
        attest.openssl_executable.cache_clear()
        self.addCleanup(attest.openssl_executable.cache_clear)
        with patch("acv.attestation.shutil.which", return_value=None):
            self.assertFalse(attest.supported())
        with patch("acv.attestation.shutil.which", return_value="/fixture/openssl"):
            with patch("acv.attestation.subprocess.run", side_effect=OSError("fixture")):
                with self.assertRaises(VerificationError):
                    attest.openssl_executable()
            with patch("acv.attestation.subprocess.run", return_value=subprocess.CompletedProcess([],0,b"OpenSSL 1.1",b"")):
                with self.assertRaises(VerificationError):
                    attest.openssl_executable()
        with patch("acv.attestation.openssl_executable", return_value="openssl"):
            with patch("acv.attestation.subprocess.run", side_effect=OSError("fixture")):
                with self.assertRaises(VerificationError):
                    attest.openssl("version")
            with patch("acv.attestation.subprocess.run", return_value=subprocess.CompletedProcess([],1,b"",b"error")):
                with self.assertRaises(VerificationError):
                    attest.openssl("version")
        with patch("acv.attestation.openssl", return_value=b"not-ed25519"):
            with self.assertRaises(VerificationError):
                attest.check_key(self.evidence, public=True)
        with self.assertRaises(VerificationError):
            attest.bounded_read(self.evidence, 1)

    @unittest.skipUnless(attest.supported(), "requires OpenSSL 3")
    def test_attestation_cli_roundtrip_and_bad_signature(self):
        exe = attest.openssl_executable()
        key, public, sig = (self.root / x for x in ("key.pem","pub.pem","sig"))
        subprocess.run([exe,"genpkey","-algorithm","Ed25519","-out",str(key)], check=True, capture_output=True)
        subprocess.run([exe,"pkey","-in",str(key),"-pubout","-out",str(public)], check=True, capture_output=True)
        self.command(["attest","sign","--evidence",str(self.evidence),"--private-key",str(key),"--output",str(sig)], 0)
        args = ["attest","verify","--evidence",str(self.evidence),"--signature",str(sig),"--public-key",str(public)]
        self.command(args, 0)
        sig.write_bytes(b"x")
        self.command(args, 3)

    def test_container_rejections_and_unreliable_exit(self):
        with patch("acv.container_observer.sys.platform", "win32"), self.assertRaises(VerificationError):
            container.Docker()
        with patch("acv.container_observer.sys.platform", "linux"), patch("acv.container_observer.shutil.which", return_value=None):
            with self.assertRaises(VerificationError):
                container.Docker()
        docker = object.__new__(container.Docker)
        docker.prefix, docker.env = ["docker"], {}
        with patch("acv.container_observer.subprocess.run", side_effect=OSError("fixture")):
            with self.assertRaises(VerificationError):
                docker.control("inspect")
        with patch("acv.container_observer.subprocess.run", return_value=subprocess.CompletedProcess([],1,b"",b"error")):
            with self.assertRaises(VerificationError):
                docker.control("inspect")
        with self.assertRaises(VerificationError):
            docker.validate_image("mutable:latest")
        with patch.object(docker,"control",return_value=b'{"Volumes":{"/w":{}}}'):
            with self.assertRaises(VerificationError):
                docker.validate_image("sha256:"+"a"*64)
        with self.assertRaises(VerificationError):
            docker.create_args("x","sha256:"+"a"*64,Path("/tmp/a,b"),["/bin/true"])
        with patch.object(docker,"control",side_effect=[b"",b'{"Status":"running","ExitCode":0}',b""]) as calls:
            with patch.object(docker,"capture",return_value=(0,"a"*64)):
                with self.assertRaises(VerificationError):
                    docker.run("sha256:"+"a"*64,Path("/tmp/fixture"),["/bin/true"],self.root/"log",1)
            self.assertEqual(calls.call_args.args[:2], ("rm","-f"))
        with patch("acv.container_observer.MAX_FILES",1), self.assertRaises(VerificationError):
            container.materialize(Repository(self.repo),self.base,self.root/"snap")
        with patch("acv.container_observer.MAX_SNAPSHOT",1), self.assertRaises(VerificationError):
            container.materialize(Repository(self.repo),self.base,self.root/"snap")

    def test_desktop_export_errors_and_dialogs(self):
        with self.assertRaises(ValueError):
            desktop.Request("", "").run()
        report = desktop.Request(str(self.repo), self.base).run()
        dest = self.root / "export.json"
        desktop.export(report,dest,"json")
        self.assertEqual(json.loads(dest.read_bytes())["verdict"],"unverified")
        with self.assertRaises(ValueError):
            desktop.export(report,dest,"unsupported")
        app = object.__new__(desktop.DesktopApp)
        app.root, app.dialog, app.messagebox = MagicMock(), MagicMock(), MagicMock()
        app.fields = {"repo": MagicMock(), "evidence": MagicMock()}
        app.dialog.askdirectory.return_value = str(self.repo)
        app.browse("repo")
        app.fields["repo"].set.assert_called_once_with(str(self.repo))
        app.dialog.askopenfilename.return_value = str(self.evidence)
        app.browse("evidence")
        app.fields["evidence"].set.assert_called_once_with(str(self.evidence))
        app.current = report
        app.dialog.asksaveasfilename.return_value = str(dest)
        app.save("json")
        app.messagebox.showerror.assert_called_once()
        app.busy = True
        app.close()
        app.messagebox.showinfo.assert_called_once()
        app.start()
        app.current = None
        app.save("json")
        app.busy = False
        app.executor = MagicMock()
        app.close()
        app.executor.shutdown.assert_called_once_with(wait=False)
        app.root.destroy.assert_called_once()
