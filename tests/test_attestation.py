import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from acv.attestation import sign, verify_signature
from acv.git import VerificationError


@unittest.skipUnless(shutil.which("openssl"), "requires trusted OpenSSL 3")
class AttestationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.private = self.root / "key.pem"
        self.public = self.root / "pub.pem"
        self.signature = self.root / "evidence.sig"
        self.evidence = self.root / "evidence.json"
        self.evidence.write_text(json.dumps({
            "version": 1, "base": "a" * 40, "head": "b" * 40,
            "contract_sha256": "c" * 64, "checks": []
        }), encoding="utf-8")
        self.keygen(self.private, self.public)

    def keygen(self, private, public):
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout", "-out", str(public)], check=True, capture_output=True)

    def test_sign_verify_exact_bytes(self):
        digest = sign(self.evidence, self.private, self.signature)
        self.assertEqual(digest, hashlib.sha256(self.evidence.read_bytes()).hexdigest())
        self.assertEqual(verify_signature(self.evidence, self.signature, self.public), digest)
        self.assertEqual(self.signature.stat().st_size, 64)

    def test_reject_tampered_evidence(self):
        sign(self.evidence, self.private, self.signature)
        with self.evidence.open("ab") as stream:
            stream.write(b"\n")
        with self.assertRaises(VerificationError):
            verify_signature(self.evidence, self.signature, self.public)

    def test_reject_wrong_key(self):
        sign(self.evidence, self.private, self.signature)
        private, public = self.root / "other.pem", self.root / "other.pub"
        self.keygen(private, public)
        with self.assertRaises(VerificationError):
            verify_signature(self.evidence, self.signature, public)

    def test_reject_truncated_signature(self):
        self.signature.write_bytes(b"bad")
        with self.assertRaises(VerificationError):
            verify_signature(self.evidence, self.signature, self.public)

    def test_no_overwrite(self):
        sign(self.evidence, self.private, self.signature)
        with self.assertRaises(FileExistsError):
            sign(self.evidence, self.private, self.signature)


if __name__ == "__main__":
    unittest.main()
