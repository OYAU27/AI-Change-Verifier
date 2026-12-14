"""Deterministic mutation fuzzing and Git object differential regression tests."""
import hashlib
import json
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

from acv.contract import load
from acv.evidence import read_evidence
from acv.git import Repository, VerificationError
from acv.verifier import leaf_changes, verify

SEED = 0xAC012026
CONTRACT = {"version": 1, "allow": ["src/*"], "protect": ["tests/*"],
            "requirements": [{"id": "feature", "kind": "exists", "path": "src/base.txt"}]}
EVIDENCE = {"version": 1, "base": "a"*40, "head": "b"*40,
            "contract_sha256": "c"*64,
            "checks": [{"id": "r", "check": "fixture", "exit_code": 0, "log_sha256": "d"*64}]}


def mutations(raw, count=512):
    rng = random.Random(SEED)
    yield b"[" * 2000
    yield b"\xff\xfe"
    yield b'{"version":1,"version":1}'
    yield b'{"version":NaN}'
    for _ in range(count):
        data = bytearray(raw)
        for _ in range(rng.randint(1, 8)):
            at = rng.randrange(len(data) + 1)
            operation = rng.randrange(3)
            if operation == 0 and at < len(data):
                del data[at]
            elif operation == 1 and at < len(data):
                data[at] = rng.randrange(256)
            else:
                data[at:at] = bytes([rng.randrange(256)])
        yield bytes(data)


class AdversarialTests(unittest.TestCase):
    def test_contract_mutations_have_controlled_outcomes(self):
        for raw in mutations(json.dumps(CONTRACT).encode()):
            try:
                result = load(raw)
            except VerificationError:
                continue
            self.assertEqual(result["version"], 1)
            self.assertTrue(result["requirements"])
            # Accepted data must remain valid after serialization.
            self.assertEqual(load(json.dumps(result).encode()), result)

    def test_evidence_mutations_have_controlled_outcomes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "evidence.json"
            for raw in mutations(json.dumps(EVIDENCE).encode()):
                path.write_bytes(raw)
                digest = hashlib.sha256(raw).hexdigest()
                try:
                    data, records, actual = read_evidence(path, digest)
                except VerificationError:
                    continue
                self.assertEqual(actual, digest)
                self.assertEqual(data["version"], 1)
                self.assertEqual(len(records), len(data["checks"]))

    def test_git_delta_matches_independent_diff(self):
        rng = random.Random(SEED)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            repo = Repository(root)
            def git(*args):
                return repo.run(*args).stdout
            def commit():
                git("add", "-A")
                git("-c", "commit.gpgsign=false", "commit", "-qm", "fixture", "--allow-empty")
                return git("rev-parse", "HEAD").decode().strip()
            git("init", "-q", "--template=")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            (root / ".acv.json").write_text(json.dumps(CONTRACT), encoding="utf-8")
            (root / "src").mkdir()
            (root / "tests").mkdir()
            (root / "src/base.txt").write_bytes(b"baseline\n")
            (root / "tests/test.txt").write_bytes(b"protected\n")
            base = commit()
            choices = ["src/base.txt", "src/new.txt", "src/space name.txt",
                       "src/\uac80\uc99d.txt", "tests/test.txt", "outside.txt"]
            for iteration in range(24):
                for _ in range(rng.randint(1, 4)):
                    path = root / rng.choice(choices)
                    if path.exists() and rng.randrange(3) == 0:
                        path.unlink()
                    else:
                        path.write_bytes(f"{iteration}-{rng.randrange(10000)}\n".encode())
                head = commit()
                oracle = sorted(p.decode("utf-8", "surrogateescape") for p in
                                git("diff", "--name-only", "--no-renames", "-z", base, head).split(b"\0") if p)
                self.assertEqual(leaf_changes(repo.tree(base), repo.tree(head)), oracle)
                report = verify(root, base, head)
                expected = ("fail" if any(not p.startswith("src/") for p in oracle)
                            or not (root / "src/base.txt").exists() else "pass")
                self.assertEqual(report["verdict"], expected)
                self.assertEqual(report, verify(root, base, head))

    def test_replayed_observation_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "evidence.json"
            raw = json.dumps(EVIDENCE).encode()
            path.write_bytes(raw)
            with self.assertRaisesRegex(VerificationError, "digest mismatch"):
                read_evidence(path, "0"*64)
