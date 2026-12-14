"""Read immutable Git objects; never check out or run candidate files."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
import os
from collections.abc import Iterable, Sequence
from .models import PathValue
from pathlib import Path
import subprocess

MAX_BLOB = 2_000_000
MAX_TOTAL_BLOB = 32_000_000
MAX_TREE_BYTES = 16_000_000
MAX_TREE_ENTRIES = 100_000


class VerificationError(Exception):
    """Verification cannot be performed safely."""


@dataclass(frozen=True)
class Entry:
    mode: str
    kind: str
    oid: str

    @property
    def regular(self) -> bool:
        return self.mode in ("100644", "100755") and self.kind == "blob"


class Repository:
    def __init__(self, root: PathValue) -> None:
        self.root = Path(root).resolve()
        # Discard inherited Git overrides, including alternate object stores.
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        self.env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1",
                        GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.cache: dict[str, bytes] = {}
        self.cache_bytes = 0

    def run(self, *args: str, allowed: Sequence[int] = (0,), input_data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
        try:
            proc = subprocess.run(
                ["git", "-C", str(self.root), "-c", "core.fsmonitor=false", *args],
                capture_output=True, timeout=30, env=self.env, input=input_data,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise VerificationError(str(exc)) from exc
        if proc.returncode not in allowed:
            raise VerificationError(proc.stderr.decode("utf-8", "replace").strip()
                                    or f"Git exited {proc.returncode}")
        return proc

    def resolve(self, ref: str) -> str:
        return self.run("rev-parse", "--verify", "--end-of-options",
                        ref + "^{commit}").stdout.decode("ascii").strip()

    def ensure_ancestor(self, base: str, head: str) -> None:
        result = self.run("merge-base", "--is-ancestor", base, head, allowed=(0, 1))
        if result.returncode == 1:
            raise VerificationError("base must be an ancestor of head")

    def tree_bytes(self, commit: str) -> bytes:
        """Bound the tree stream before allocation; Git is a trusted local executable."""
        try:
            with subprocess.Popen(
                ["git", "-C", str(self.root), "-c", "core.fsmonitor=false",
                 "ls-tree", "-r", "-t", "-z", "--full-tree", commit],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, env=self.env,
            ) as proc:
                with ThreadPoolExecutor(max_workers=1) as reader:
                    try:
                        if proc.stdout is None:
                            raise VerificationError("Git tree stdout pipe unavailable")
                        raw = reader.submit(proc.stdout.read, MAX_TREE_BYTES + 1).result(timeout=30)
                        if len(raw) > MAX_TREE_BYTES:
                            raise VerificationError("Git tree exceeds byte limit")
                        if proc.wait(timeout=5):
                            raise VerificationError("Git tree enumeration failed")
                        return raw
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                        proc.wait()
        except (OSError, FutureTimeout, subprocess.TimeoutExpired) as exc:
            raise VerificationError("Git tree enumeration failed or timed out") from exc

    def tree(self, commit: str) -> dict[str, Entry]:
        entries = {}
        raw = self.tree_bytes(commit)
        if raw and not raw.endswith(b"\0"):
            raise VerificationError("truncated Git tree")
        if raw.count(b"\0") > MAX_TREE_ENTRIES:
            raise VerificationError("Git tree exceeds entry limit")
        try:
            for item in raw.split(b"\0"):
                if not item:
                    continue
                meta, name = item.split(b"\t", 1)
                mode, kind, oid = meta.decode("ascii").split()
                path = name.decode("utf-8", "surrogateescape")
                if not path or path in entries or any(
                    part in ("", ".", "..") for part in path.split("/")
                ):
                    raise VerificationError("ambiguous or malformed Git tree path")
                entries[path] = Entry(mode, kind, oid)
        except (UnicodeError, ValueError) as exc:
            raise VerificationError("malformed Git tree entry") from exc
        return entries

    def prefetch(self, entries: Iterable[Entry | None]) -> None:
        """Read unique regular blobs with two Git calls and bounded total bytes."""
        oids = sorted({e.oid for e in entries if e and e.regular and e.oid not in self.cache})
        if not oids:
            return
        request = ("\n".join(oids) + "\n").encode("ascii")
        sizes = self.run("cat-file", "--batch-check", input_data=request).stdout.splitlines()
        if len(sizes) != len(oids):
            raise VerificationError("unexpected Git batch metadata")
        total = 0
        expected = []
        for oid, line in zip(oids, sizes):
            fields = line.split()
            if len(fields) != 3 or fields[:2] != [oid.encode("ascii"), b"blob"]:
                raise VerificationError("invalid or missing Git blob")
            size = int(fields[2])
            if not 0 <= size <= MAX_BLOB:
                raise VerificationError(f"blob exceeds {MAX_BLOB} bytes")
            total += size
            expected.append((oid, size))
        if self.cache_bytes + total > MAX_TOTAL_BLOB:
            raise VerificationError("total blob read limit exceeded")
        raw = self.run("cat-file", "--batch", input_data=request).stdout
        cursor = 0
        pending = {}
        for oid, size in expected:
            header = f"{oid} blob {size}\n".encode("ascii")
            if not raw.startswith(header, cursor):
                raise VerificationError("Git batch header mismatch")
            start = cursor + len(header)
            end = start + size
            if raw[end:end + 1] != b"\n":
                raise VerificationError("Git batch body truncated")
            pending[oid] = raw[start:end]
            cursor = end + 1
        if cursor != len(raw):
            raise VerificationError("unexpected trailing Git batch bytes")
        self.cache.update(pending)
        self.cache_bytes += total

    def read(self, entry: Entry | None) -> bytes | None:
        if entry is None or not entry.regular:
            return None
        self.prefetch([entry])
        return self.cache[entry.oid]
