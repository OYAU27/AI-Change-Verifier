"""Read a pinned public source tree; never check out or execute its code."""
import argparse
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acv.git import Repository
from acv.verifier import verify

SOURCE = "https://github.com/python/cpython.git"
REVISION = "60403a5409ff2c3f3b07dd2ca91a7a3e096839c7"
PATH = "README.rst"


def benchmark(iterations=5):
    with tempfile.TemporaryDirectory(prefix="acv-real-bench-") as folder:
        root = Path(folder)
        repo = Repository(root)
        def git(*args, data=None):
            return repo.run(*args, input_data=data).stdout
        # Only Git objects are imported; no source checkout, hooks or candidate execution.
        git("init", "--bare", "-q", "--template=")
        subprocess.run(["git", "-C", str(root), "-c", "core.hooksPath=/dev/null",
                        "fetch", "--depth=1", "--no-tags", SOURCE, REVISION],
                       check=True, timeout=180, env=repo.env, stdout=subprocess.DEVNULL)
        original = git("rev-parse", "FETCH_HEAD").decode().strip()
        if original != REVISION:
            raise RuntimeError("source revision mismatch")
        entries = repo.tree(original)
        if ".acv.json" in entries or "acv-benchmark.txt" in entries:
            raise RuntimeError("fixture path collision")
        # Extend the original root tree with two synthetic objects; preserve source blobs.
        contract = json.dumps({"version": 1, "allow": ["acv-benchmark.txt"],
                                "protect": [PATH],
                                "requirements": [{"id": "marker", "kind": "contains",
                                                  "path": "acv-benchmark.txt", "text": "verified"}]}).encode()
        def blob(data):
            return git("hash-object", "-w", "--stdin", data=data).decode().strip()
        def tree(base_tree, name, oid):
            listing = git("ls-tree", "-z", base_tree)
            return git("mktree", "-z", data=listing + f"100644 blob {oid}\t{name}\0".encode()).decode().strip()
        git("config", "user.name", "ACV Benchmark")
        git("config", "user.email", "benchmark@example.invalid")
        def commit(tree_id, parent):
            return git("-c", "commit.gpgsign=false", "commit-tree", tree_id,
                       "-p", parent, "-m", "ACV benchmark fixture").decode().strip()
        base = commit(tree(original, ".acv.json", blob(contract)), original)
        head = commit(tree(base, "acv-benchmark.txt", blob(b"verified\n")), base)
        samples = []
        for _ in range(iterations):
            start = time.perf_counter()
            result = verify(root, base, head)
            samples.append(round((time.perf_counter() - start) * 1000, 3))
            if result["verdict"] != "pass" or result["changed_paths"] != ["acv-benchmark.txt"]:
                raise RuntimeError("unexpected verification result")
        return {"source": SOURCE, "source_commit": original, "git_entries": len(entries),
                "regular_files": sum(e.regular for e in entries.values()),
                "samples_ms": samples, "median_ms": statistics.median(samples),
                "python": sys.version.split()[0], "platform": platform.platform(),
                "git": git("--version").decode().strip(),
                "scope": "Real source tree with synthetic baseline and one-file change; no source executed."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.iterations <= 20:
        parser.error("iterations must be 1–20")
    print(json.dumps(benchmark(args.iterations), indent=2))
