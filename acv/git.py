"""Read immutable Git objects; never check out or run candidate files."""
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess

MAX_BLOB = 2_000_000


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

    def run(self, *args, allowed=(0,)):
        try:
            proc = subprocess.run(
                ["git", "-C", str(self.root), *args],
                capture_output=True, timeout=30, env=self.env,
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

    def read(self, entry):
        if entry is None or not entry.regular:
            return None
        if entry.oid not in self.cache:
            size = int(self.run("cat-file", "-s", entry.oid).stdout)
            if size > MAX_BLOB:
                raise VerificationError(f"blob exceeds {MAX_BLOB} bytes")
            self.cache[entry.oid] = self.run("cat-file", "blob", entry.oid).stdout
        return self.cache[entry.oid]
