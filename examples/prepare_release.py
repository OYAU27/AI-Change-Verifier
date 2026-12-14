"""Prepare version-bound release assets in a fresh output directory.

Maintainer-only tooling; never run against an unreviewed checkout.
"""
import argparse
import ast
from email.parser import BytesParser
import hashlib
import json
from pathlib import Path
import re
import shutil
import tarfile
import zipfile


PROJECT = "ai-change-verifier"
STEM = "ai_change_verifier"
VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
VERDICTS = ("pass", "fail", "unverified")


def source_version(root):
    module = ast.parse((root / "acv/__init__.py").read_text(encoding="utf-8"))
    values = [ast.literal_eval(node.value) for node in module.body
              if isinstance(node, ast.Assign)
              and any(isinstance(target, ast.Name) and target.id == "__version__"
                      for target in node.targets)]
    if len(values) != 1 or not isinstance(values[0], str) or not VERSION.fullmatch(values[0]):
        raise ValueError("expected exactly one stable X.Y.Z source version")
    return values[0]


def check_metadata(data, version):
    metadata = BytesParser().parsebytes(data)
    if metadata.get_all("Name") != [PROJECT] or metadata.get_all("Version") != [version]:
        raise ValueError("distribution metadata does not match the release")


def regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or non-regular release file: {path}")
    return path


def prepare(root, inputs, output, quality=None):
    version = source_version(root)
    wheel = f"{STEM}-{version}-py3-none-any.whl"
    sdist = f"{STEM}-{version}.tar.gz"
    dist = inputs / "dist"
    if {path.name for path in dist.iterdir()} != {wheel, sdist}:
        raise ValueError("expected exactly the versioned wheel and source distribution")
    with zipfile.ZipFile(regular(dist / wheel)) as archive:
        metadata = f"{STEM}-{version}.dist-info/METADATA"
        if archive.namelist().count(metadata) != 1 or archive.testzip() is not None:
            raise ValueError("invalid wheel archive")
        check_metadata(archive.read(metadata), version)
    with tarfile.open(regular(dist / sdist), "r:gz") as archive:
        matches = [member for member in archive.getmembers()
                   if member.name == f"{STEM}-{version}/PKG-INFO"]
        if len(matches) != 1 or not matches[0].isfile():
            raise ValueError("missing or ambiguous source distribution metadata")
        with archive.extractfile(matches[0]) as stream:
            check_metadata(stream.read(), version)
    for name in ("evaluation.json", "benchmark.json"):
        with regular(inputs / name).open(encoding="utf-8") as stream:
            json.load(stream)
    demo = inputs / "demo-reports"
    for verdict in VERDICTS:
        regular(demo / f"{verdict}.html")
        with regular(demo / f"{verdict}.json").open(encoding="utf-8") as stream:
            if json.load(stream)["verdict"] != verdict:
                raise ValueError(f"wrong demo verdict: {verdict}")
    files = sorted(demo.rglob("*"))
    if any(path.is_symlink() or not (path.is_dir() or path.is_file()) for path in files):
        raise ValueError("unsupported demo entry")
    quality_names = ("coverage.json", "real-benchmark.json", "strict-mypy.txt")
    if quality is not None:
        for name in quality_names:
            regular(quality / name)
        with (quality / "coverage.json").open(encoding="utf-8") as stream:
            coverage = json.load(stream)["totals"]["percent_covered"]
        if isinstance(coverage, bool) or not isinstance(coverage, (int, float)) or not 90 <= coverage <= 100:
            raise ValueError("quality coverage is below the required threshold or invalid")
        with (quality / "real-benchmark.json").open(encoding="utf-8") as stream:
            json.load(stream)
        if not (quality / "strict-mypy.txt").read_text(encoding="utf-8").strip():
            raise ValueError("missing strict type-check output")
    output.mkdir(parents=False, exist_ok=False)
    try:
        for name in (wheel, sdist):
            shutil.copyfile(dist / name, output / name)
        for name in ("evaluation.json", "benchmark.json"):
            shutil.copyfile(inputs / name, output / name)
        with zipfile.ZipFile(output / "demo-reports.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                if path.is_file():
                    archive.write(path, Path("demo-reports") / path.relative_to(demo))
        if quality is not None:
            for name in quality_names:
                shutil.copyfile(quality / name, output / name)
        lines = []
        for path in sorted(output.iterdir()):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            lines.append(f"{digest}  {path.name}\n")
        (output / "SHA256SUMS").write_text("".join(lines), encoding="ascii", newline="\n")
    except Exception:
        shutil.rmtree(output)
        raise
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--quality", type=Path, help="required quality artifacts for publication")
    args = parser.parse_args()
    print(prepare(args.source, args.inputs, args.output, args.quality))


if __name__ == "__main__":
    main()
