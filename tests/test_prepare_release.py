"""Release asset checks use local synthetic distributions, never a real upload."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
import zipfile

from examples.prepare_release import prepare


class PrepareReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "acv").mkdir()
        (self.root / "acv/__init__.py").write_text('__version__ = "2.3.4"\n')
        self.inputs = self.root / "inputs"
        (self.inputs / "dist").mkdir(parents=True)
        (self.inputs / "demo-reports").mkdir()
        self.output = self.root / "release"
        self.wheel = self.inputs / "dist/ai_change_verifier-2.3.4-py3-none-any.whl"
        self.sdist = self.inputs / "dist/ai_change_verifier-2.3.4.tar.gz"
        self.metadata = b"Name: ai-change-verifier\nVersion: 2.3.4\n\n"
        self.write_wheel(self.metadata)
        with tarfile.open(self.sdist, "w:gz") as archive:
            member = tarfile.TarInfo("ai_change_verifier-2.3.4/PKG-INFO")
            member.size = len(self.metadata)
            archive.addfile(member, io.BytesIO(self.metadata))
        for name in ("evaluation.json", "benchmark.json"):
            (self.inputs / name).write_text("{}")
        for verdict in ("pass", "fail", "unverified"):
            (self.inputs / "demo-reports" / f"{verdict}.html").write_text(verdict)
            (self.inputs / "demo-reports" / f"{verdict}.json").write_text(json.dumps({"verdict": verdict}))

    def write_wheel(self, metadata):
        with zipfile.ZipFile(self.wheel, "w") as archive:
            archive.writestr("ai_change_verifier-2.3.4.dist-info/METADATA", metadata)

    def test_verified_assets_and_checksums(self):
        self.assertEqual(prepare(self.root, self.inputs, self.output), "2.3.4")
        lines = (self.output / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(lines), 5)
        self.assertEqual(len(list(self.output.iterdir())), 6)
        for line in lines:
            digest, name = line.split("  ")
            self.assertEqual(digest, hashlib.sha256((self.output / name).read_bytes()).hexdigest())
        with zipfile.ZipFile(self.output / "demo-reports.zip") as archive:
            self.assertEqual(len(archive.namelist()), 6)

    def test_wrong_metadata_fails_before_output(self):
        self.write_wheel(self.metadata.replace(b"2.3.4", b"2.3.5"))
        with self.assertRaisesRegex(ValueError, "metadata"):
            prepare(self.root, self.inputs, self.output)
        self.assertFalse(self.output.exists())

    def test_wrong_demo_fails_before_output(self):
        (self.inputs / "demo-reports/pass.json").write_text('{"verdict":"fail"}')
        with self.assertRaisesRegex(ValueError, "wrong demo verdict"):
            prepare(self.root, self.inputs, self.output)
        self.assertFalse(self.output.exists())

    def test_extra_distribution_fails(self):
        (self.inputs / "dist/extra.whl").touch()
        with self.assertRaisesRegex(ValueError, "exactly"):
            prepare(self.root, self.inputs, self.output)

    def test_existing_output_is_preserved(self):
        self.output.mkdir()
        marker = self.output / "keep"
        marker.write_text("unchanged")
        with self.assertRaises(FileExistsError):
            prepare(self.root, self.inputs, self.output)
        self.assertEqual(marker.read_text(), "unchanged")

    def test_quality_assets_are_required_and_checksummed(self):
        quality = self.root / "quality"
        quality.mkdir()
        (quality / "coverage.json").write_text('{"totals":{"percent_covered":90.5}}')
        (quality / "real-benchmark.json").write_text("{}")
        (quality / "strict-mypy.txt").write_text("Success: no issues found")
        prepare(self.root, self.inputs, self.output, quality)
        self.assertEqual(len((self.output / "SHA256SUMS").read_text().splitlines()), 8)
        self.assertEqual(len(list(self.output.iterdir())), 9)

    def test_quality_gate_rejects_low_coverage(self):
        quality = self.root / "quality"
        quality.mkdir()
        (quality / "coverage.json").write_text('{"totals":{"percent_covered":89.9}}')
        (quality / "real-benchmark.json").write_text("{}")
        (quality / "strict-mypy.txt").write_text("Success: no issues found")
        with self.assertRaisesRegex(ValueError, "coverage"):
            prepare(self.root, self.inputs, self.output, quality)
        self.assertFalse(self.output.exists())

    def test_prerelease_not_published(self):
        (self.root / "acv/__init__.py").write_text('__version__ = "2.3.4rc1"\n')
        with self.assertRaisesRegex(ValueError, "stable"):
            prepare(self.root, self.inputs, self.output)


if __name__ == "__main__":
    unittest.main()
