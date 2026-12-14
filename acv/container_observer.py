"""Run approved checks in restricted, disposable Linux Docker containers.

Docker shares the host kernel; use a disposable VM for hostile workloads.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import selectors
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from .models import PathValue, Observation

from .contract import load, validate_path
from .git import Entry, Repository, VerificationError
from .observer import MAX_LOG, outside, read_plan

IMAGE = re.compile(r"(?:sha256:[0-9a-f]{64}|[a-zA-Z0-9./:_-]+@sha256:[0-9a-f]{64})")
MAX_SNAPSHOT = 32_000_000
MAX_FILES = 10_000


def materialize(repo: Repository, commit: str, target: Path) -> None:
    """Export exact regular Git blobs, without checkout filters or .git."""
    tree = repo.tree(commit)
    parents = {name.rpartition("/")[0] for name in tree}
    if any(entry.kind == "tree" and name not in parents for name, entry in tree.items()):
        raise VerificationError("snapshot contains unsupported empty Git tree")
    entries = [(name, entry) for name, entry in tree.items() if entry.kind != "tree"]
    if len(entries) > MAX_FILES:
        raise VerificationError("snapshot file count exceeds limit")
    for name, entry in entries:
        validate_path(name)
        if any(part.casefold() == ".git" for part in name.split("/")) or not entry.regular:
            raise VerificationError("snapshot contains unsupported Git entry")
    repo.prefetch(entry for _, entry in entries)
    def regular_blob(entry: Entry) -> bytes:
        data = repo.read(entry)
        if data is None:
            raise VerificationError("snapshot blob is not a regular file")
        return data

    if sum(len(regular_blob(entry)) for _, entry in entries) > MAX_SNAPSHOT:
        raise VerificationError("snapshot expanded size exceeds limit")
    target.mkdir(mode=0o755)
    for name, entry in entries:
        path = target.joinpath(*name.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        with path.open("xb") as stream:
            stream.write(regular_blob(entry))
        path.chmod(0o555 if entry.mode == "100755" else 0o444)
    for path in target.rglob("*"):
        if path.is_dir():
            path.chmod(0o755)
    target.chmod(0o755)


class Docker:
    """A local, trusted daemon only; no ambient Docker context or socket mounts."""
    def __init__(self) -> None:
        if sys.platform != "linux":
            raise VerificationError("container observer currently requires a Linux host")
        executable = shutil.which("docker")
        if not executable:
            raise VerificationError("Docker CLI not found")
        self.prefix = [str(Path(executable).resolve()), "--host", "unix:///var/run/docker.sock"]
        self.env = {key: value for key, value in os.environ.items()
                    if key in ("PATH", "LANG", "LC_ALL")}

    def control(self, *args: str) -> bytes:
        try:
            proc = subprocess.run(self.prefix + list(args), env=self.env,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise VerificationError("Docker control request failed") from exc
        if proc.returncode:
            raise VerificationError(f"Docker {args[0]} failed: " +
                                    proc.stderr.decode("utf-8", "replace")[:1000])
        return proc.stdout

    def validate_image(self, image: str) -> None:
        if not isinstance(image, str) or not IMAGE.fullmatch(image):
            raise VerificationError("use a locally available immutable image ID or digest")
        config = json.loads(self.control("image", "inspect", "--format", "{{json .Config}}", image))
        if not isinstance(config, dict) or config.get("Volumes"):
            raise VerificationError("trusted image must not declare writable volumes")

    @staticmethod
    def create_args(name: str, image: str, snapshot: Path, argv: list[str]) -> list[str]:
        if "," in str(snapshot):
            raise VerificationError("snapshot path contains unsupported mount delimiter")
        entrypoint = PurePosixPath(argv[0])
        if (not entrypoint.is_absolute() or ".." in entrypoint.parts
                or entrypoint.anchor != "/"
                or entrypoint.parts[1:2] in (("candidate",), ("tmp",), ("proc",), ("sys",), ("dev",))):
            raise VerificationError("container entrypoint must be an absolute trusted image path outside mutable or candidate mounts")
        return ["create", "--name", name, "--pull", "never",
                "--network", "none", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges=true", "--user", "65534:65534",
                "--pids-limit", "64", "--memory", "512m", "--memory-swap", "512m",
                "--cpus", "1", "--ipc", "private", "--log-driver", "none",
                "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
                "--mount", f"type=bind,source={snapshot},target=/candidate,readonly",
                "--workdir", "/candidate", "--env", "HOME=/tmp",
                "--env", "PYTHONDONTWRITEBYTECODE=1",
                "--entrypoint", argv[0], image, *argv[1:]]

    def capture(self, name: str, output: Path, timeout: int) -> tuple[int, str]:
        deadline = time.monotonic() + timeout
        digest = hashlib.sha256()
        size = 0
        proc = subprocess.Popen(self.prefix + ["start", "-a", name], env=self.env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
        try:
            pipe = proc.stdout
            if pipe is None:
                raise VerificationError("container stdout pipe unavailable")
            with selectors.DefaultSelector() as selector, output.open("xb") as stream:
                selector.register(pipe, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise VerificationError("container check timed out")
                    block = os.read(pipe.fileno(), 65536)
                    if not block:
                        break
                    size += len(block)
                    if size > MAX_LOG:
                        raise VerificationError("container log exceeds byte limit")
                    stream.write(block)
                    digest.update(block)
                proc.wait(timeout=max(0.01, deadline - time.monotonic()))
            return proc.returncode, digest.hexdigest()
        except subprocess.TimeoutExpired as exc:
            raise VerificationError("container check timed out") from exc
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            if proc.stdout is not None:
                proc.stdout.close()

    def run(self, image: str, snapshot: Path, argv: list[str], output: Path, timeout: int) -> tuple[int, str]:
        name = "acv-" + uuid.uuid4().hex
        args = self.create_args(name, image, snapshot, argv)
        created = False
        try:
            self.control(*args)
            created = True
            attach_code, log_digest = self.capture(name, output, timeout)
            state = json.loads(self.control("inspect", "--format", "{{json .State}}", name))
            if not isinstance(state, dict):
                raise VerificationError("invalid container exit state")
            code = state.get("ExitCode")
            if (state.get("Status") != "exited" or state.get("Error")
                    or type(code) is not int or attach_code != code):
                raise VerificationError("container did not produce a reliable exit state")
            assert isinstance(code, int)
            return code, log_digest
        finally:
            # Remove even on timeout or excessive output. Cleanup failure blocks evidence.
            try:
                self.control("rm", "-f", "-v", name)
            except VerificationError:
                if created:
                    raise


def observe_container(root: PathValue, base_ref: str, head_ref: str, plan_path: PathValue,
                      output_dir: PathValue, image: str, *, contract_path: str = ".acv.json",
                      acknowledged: bool = False) -> str:
    if not acknowledged:
        raise VerificationError("explicit disposable-host acknowledgement required")
    repo = Repository(root)
    validate_path(contract_path)
    base, head = repo.resolve(base_ref), repo.resolve(head_ref)
    repo.ensure_ancestor(base, head)
    raw = repo.read(repo.tree(base).get(contract_path))
    if raw is None:
        raise VerificationError("baseline contract missing")
    contract = load(raw)
    expected = {r["id"]: r["check"] for r in contract["requirements"]
                if r["kind"] == "runtime" and "check" in r}
    plan = read_plan(outside(plan_path, repo.root), expected)
    output = outside(output_dir, repo.root)
    docker = Docker()
    docker.validate_image(image)
    output.mkdir(parents=False, exist_ok=False)
    records: list[Observation] = []
    with tempfile.TemporaryDirectory(prefix="acv-snapshot-", dir="/tmp") as folder:
        snapshot = Path(folder) / "source"
        materialize(repo, head, snapshot)
        for index, item in enumerate(plan, 1):
            code, log_digest = docker.run(image, snapshot, item["argv"],
                                          output / f"check-{index:03d}.log", item["timeout"])
            records.append({"id": item["id"], "check": item["check"],
                            "exit_code": code, "log_sha256": log_digest})
    bundle = {"version": 1, "base": base, "head": head,
              "contract_sha256": hashlib.sha256(raw).hexdigest(), "checks": records}
    encoded = (json.dumps(bundle, sort_keys=True, indent=2) + "\n").encode("utf-8")
    with (output / "observation.json").open("xb") as stream:
        stream.write(encoded)
    return hashlib.sha256(encoded).hexdigest()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="acv observe-container", description=__doc__)
    for option in ("repo", "base", "head", "plan", "output-dir", "image"):
        parser.add_argument("--" + option, required=True)
    parser.add_argument("--contract", default=".acv.json")
    parser.add_argument("--disposable-host", action="store_true")
    args = parser.parse_args(argv)
    try:
        print(observe_container(args.repo, args.base, args.head, args.plan,
                                args.output_dir, args.image, contract_path=args.contract,
                                acknowledged=args.disposable_host))
        return 0
    except (VerificationError, OSError, ValueError, RecursionError) as exc:
        print(f"acv observe-container: {exc}", file=sys.stderr)
        return 3
