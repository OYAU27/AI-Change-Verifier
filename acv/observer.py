"""Optional runtime observer for a caller-provisioned isolated environment."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import cast
from .models import PathValue, PlanItem, Observation

from .contract import load, reject_constant, unique_object, validate_path
from .git import Repository, VerificationError

MAX_PLAN = 256_000
MAX_LOG = 16_000_000


def outside(path: PathValue, root: Path) -> Path:
    resolved = Path(path).resolve()
    if resolved == root or root in resolved.parents:
        raise VerificationError("trusted plan, executable and output must be outside candidate checkout")
    return resolved


def clean_checkout(repo: Repository, head: str) -> None:
    root = Path(os.fsdecode(repo.run("rev-parse", "--show-toplevel").stdout.rstrip(b"\r\n"))).resolve()
    if root != repo.root or repo.resolve("HEAD") != head:
        raise VerificationError("observer requires the exact candidate checkout root and HEAD")
    if repo.run("status", "--porcelain=v1", "-z", "--untracked-files=all",
                "--ignored", "--ignore-submodules=none").stdout:
        raise VerificationError("observer requires a clean checkout including ignored files")


def read_plan(path: Path, expected: dict[str, str]) -> list[PlanItem]:
    with path.open("rb") as stream:
        raw = stream.read(MAX_PLAN + 1)
    if len(raw) > MAX_PLAN:
        raise VerificationError("observer plan too large")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)
    if not isinstance(data, list) or not data or len(data) > 100:
        raise VerificationError("observer plan must contain 1–100 checks")
    seen = set()
    for item in data:
        if not isinstance(item, dict) or set(item) != {"id", "check", "argv", "timeout"}:
            raise VerificationError("invalid observer plan item")
        identifier, check = item["id"], item["check"]
        if (not isinstance(identifier, str) or not isinstance(check, str)
                or identifier in seen or expected.get(identifier) != check):
            raise VerificationError("observer check not approved or duplicated")
        seen.add(identifier)
        argv = item["argv"]
        if not isinstance(argv, list) or not argv or not all(
            isinstance(arg, str) and arg and "\x00" not in arg for arg in argv
        ):
            raise VerificationError("observer argv must be non-empty strings")
        if type(item["timeout"]) is not int or not 1 <= item["timeout"] <= 1800:
            raise VerificationError("observer timeout must be 1–1800 seconds")
        executable = Path(argv[0])
        if not executable.is_absolute() or executable.suffix.lower() in (".bat", ".cmd"):
            raise VerificationError("use an absolute native executable, not a shell batch file")
    return cast(list[PlanItem], data)


def hash_log(path: Path) -> str:
    total = 0
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            total += len(block)
            if total > MAX_LOG:
                raise VerificationError("observer log exceeds size limit; no evidence issued")
            digest.update(block)
    return digest.hexdigest()


def observe(root: PathValue, base_ref: str, head_ref: str, plan_path: PathValue,
            output_dir: PathValue, *, isolated: bool = False, contract_path: str = ".acv.json") -> str:
    if not isolated:
        raise VerificationError("explicit isolated-environment acknowledgement required")
    repo = Repository(root)
    validate_path(contract_path)
    base, head = repo.resolve(base_ref), repo.resolve(head_ref)
    repo.ensure_ancestor(base, head)
    clean_checkout(repo, head)
    raw = repo.read(repo.tree(base).get(contract_path))
    if raw is None:
        raise VerificationError("baseline contract missing")
    contract = load(raw)
    expected = {rule["id"]: rule["check"] for rule in contract["requirements"]
                if rule["kind"] == "runtime" and "check" in rule}
    plan = read_plan(outside(plan_path, repo.root), expected)
    destination = outside(output_dir, repo.root)
    for item in plan:
        executable = outside(item["argv"][0], repo.root)
        if not executable.is_file():
            raise VerificationError("trusted executable not found")
        item["argv"][0] = str(executable)
    destination.mkdir(parents=False, exist_ok=False)
    records: list[Observation] = []
    # No ambient secret variables. This is not a security sandbox.
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP",
               "TMPDIR", "LANG", "LC_ALL", "HOME", "USERPROFILE"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for index, item in enumerate(plan, 1):
        clean_checkout(repo, head)
        log_path = destination / f"check-{index:03d}.log"
        try:
            with log_path.open("xb") as log:
                process = subprocess.run(item["argv"], cwd=repo.root, env=env,
                                         stdin=subprocess.DEVNULL, stdout=log,
                                         stderr=subprocess.STDOUT, shell=False,
                                         timeout=item["timeout"])
        except subprocess.TimeoutExpired as exc:
            raise VerificationError("observer timed out; no evidence issued") from exc
        clean_checkout(repo, head)
        records.append({"id": item["id"], "check": item["check"],
                        "exit_code": process.returncode, "log_sha256": hash_log(log_path)})
    bundle = {"version": 1, "base": base, "head": head,
              "contract_sha256": hashlib.sha256(raw).hexdigest(), "checks": records}
    encoded = (json.dumps(bundle, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    with (destination / "observation.json").open("xb") as stream:
        stream.write(encoded)
    return hashlib.sha256(encoded).hexdigest()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="acv observe", description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--contract", default=".acv.json")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--isolated-environment", action="store_true",
                        help="acknowledge that execution is isolated by the caller")
    args = parser.parse_args(argv)
    try:
        digest = observe(args.repo, args.base, args.head, args.plan, args.output_dir,
                         isolated=args.isolated_environment, contract_path=args.contract)
        print(digest)
        return 0
    except (VerificationError, OSError, ValueError, RecursionError) as exc:
        print(f"acv observe: {exc}", file=sys.stderr)
        return 3
