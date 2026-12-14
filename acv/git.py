"""Read immutable Git objects; never check out or run candidate files."""
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess

MAX_BLOB = 2_000_000
MAX_TOTAL_BLOB = 32_000_000


class VerificationError(Exception):
    """Verification cannot be performed safely."""


@dataclass(frozen=True)
class Entry:
    mode: str
    kind: str
    oid: str

    @property
    def regular(self):
        return self.mode in ("100644", "100755") and self.kind == "blob"


class Repository:
    def __init__(self, root):
        self.root = Path(root).resolve()
        # Discard inherited Git overrides, including alternate object stores.
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        self.env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1",
                        GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.cache = {}
        self.cache_bytes = 0

    def run(self, *args, allowed=(0,), input_data=None):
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

    def resolve(self, ref):
        return self.run("rev-parse", "--verify", "--end-of-options",
                        ref + "^{commit}").stdout.decode("ascii").strip()

    def ensure_ancestor(self, base, head):
        result = self.run("merge-base", "--is-ancestor", base, head, allowed=(0, 1))
        if result.returncode == 1:
            raise VerificationError("base must be an ancestor of head")

    def tree(self, commit):
        entries = {}
        raw = self.run("ls-tree", "-r", "-t", "-z", "--full-tree", commit).stdout
        for item in raw.split(b"\0"):
            if not item:
                continue
            meta, name = item.split(b"\t", 1)
            mode, kind, oid = meta.decode("ascii").split()
            entries[name.decode("utf-8", "surrogateescape")] = Entry(mode, kind, oid)
        return entries

    def prefetch(self, entries):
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

    def read(self, entry):
        if entry is None or not entry.regular:
            return None
        self.prefetch([entry])
        return self.cache[entry.oid]
