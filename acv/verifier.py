"""Deterministic evaluation against an approved baseline."""
import fnmatch
import hashlib
import re

from .contract import load, validate_path
from .git import Entry, Repository, VerificationError
from .models import Finding, Observation, PathValue, Report, Requirement, Verdict
from .evidence import bind_evidence


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compile_patterns(patterns: list[str]) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(fnmatch.translate(pattern)) for pattern in patterns)


def matches(name: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    return any(pattern.match(name) for pattern in patterns)


def leaf_changes(before: dict[str, Entry], after: dict[str, Entry]) -> list[str]:
    # Nonempty directory IDs change with their children. Empty tree objects
    # are leaves too: omitting them hides legitimate committed tree changes.
    def leaves(entries: dict[str, Entry]) -> dict[str, Entry]:
        parents = {path.rpartition("/")[0] for path in entries}
        return {path: entry for path, entry in entries.items()
                if entry.kind != "tree" or path not in parents}

    old, new = leaves(before), leaves(after)
    return sorted(p for p in old.keys() | new.keys() if old.get(p) != new.get(p))


def verify(root: PathValue, base_ref: str, head_ref: str,
           contract_path: str = ".acv.json", *,
           evidence_path: PathValue | None = None,
           evidence_sha256: str | None = None) -> Report:
    repo = Repository(root)
    validate_path(contract_path)
    base, head = repo.resolve(base_ref), repo.resolve(head_ref)
    repo.ensure_ancestor(base, head)
    before, after = repo.tree(base), repo.tree(head)
    raw = repo.read(before.get(contract_path))
    if raw is None:
        raise VerificationError("baseline contract missing or not a regular file")
    contract = load(raw)
    contract_digest = digest(raw)
    if (evidence_path is None) != (evidence_sha256 is None):
        raise VerificationError("evidence path and trusted digest must be supplied together")
    records: dict[str, Observation] = {}
    evidence_digest: str | None = None
    if evidence_path is not None and evidence_sha256 is not None:
        records, evidence_digest = bind_evidence(
            evidence_path, evidence_sha256, base, head, contract_digest, contract["requirements"]
        )
    repo.prefetch(after.get(rule['path']) for rule in contract['requirements'] if rule['kind'] == 'contains')
    protected = compile_patterns(contract.get('protect', []))
    allowed = compile_patterns(contract.get('allow', []))
    changed = leaf_changes(before, after)
    changed_set = set(changed)
    findings: list[Finding] = []
    for name in changed:
        if name == contract_path or matches(name, protected):
            findings.append({"code": "protected-change", "path": name})
        if "allow" in contract and not matches(name, allowed):
            findings.append({"code": "outside-scope", "path": name})
    outcomes: list[Requirement] = []
    for rule in contract["requirements"]:
        kind = rule["kind"]
        status: Verdict
        evidence: str | dict[str, object]
        if kind == "runtime":
            observation = records.get(rule["id"])
            if observation is None:
                status, evidence = "unverified", "No pinned observation for approved check."
            else:
                status = "pass" if observation["exit_code"] == 0 else "fail"
                evidence = {**observation, "bundle_sha256": evidence_digest,
                            "trust": "caller-pinned external observation"}
        else:
            name = rule["path"]
            entry = after.get(name)
            evidence = {"path": name, "head": head}
            if entry:
                evidence.update(mode=entry.mode, object_id=entry.oid)
            if kind == "exists":
                ok = entry is not None and entry.regular
            elif kind == "absent":
                ok = entry is None
            elif kind == "changed":
                ok = name in changed_set
            else:
                data = repo.read(entry)
                ok = data is not None and rule["text"].encode("utf-8") in data
                if data is not None:
                    evidence["sha256"] = digest(data)
            status = "pass" if ok else "fail"
        outcomes.append({"id": rule["id"], "kind": kind, "status": status, "evidence": evidence})
    statuses = {r["status"] for r in outcomes}
    verdict: Verdict = "fail" if findings or "fail" in statuses else (
        "unverified" if "unverified" in statuses else "pass"
    )
    return {"schema_version": 1, "base": base, "head": head,
            "contract_path": contract_path, "contract_sha256": contract_digest,
            "verdict": verdict, "changed_paths": changed, "findings": findings,
            "requirements": outcomes,
            "runtime_evidence_sha256": evidence_digest,
            "limitations": ["Static checks are not behavioral proof.",
                            "Runtime observations depend on the caller trusted collector and digest.",
                            "Reports are unsigned.", "Only committed snapshots are inspected."]}
