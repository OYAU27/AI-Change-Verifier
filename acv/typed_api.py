"""Typed public verification boundary (the implementation remains in verifier.py)."""
from os import PathLike
from typing import Literal, TypedDict, cast

from .verifier import verify

Verdict = Literal["pass", "fail", "unverified"]
PathValue = str | PathLike[str]


class Finding(TypedDict):
    code: str
    path: str


class Requirement(TypedDict):
    id: str
    kind: str
    status: Verdict
    evidence: str | dict[str, object]


class Report(TypedDict):
    schema_version: int
    base: str
    head: str
    contract_path: str
    contract_sha256: str
    verdict: Verdict
    changed_paths: list[str]
    findings: list[Finding]
    requirements: list[Requirement]
    runtime_evidence_sha256: str | None
    limitations: list[str]


def verify_report(root: PathValue, base: str, head: str,
                  contract_path: str = ".acv.json", *,
                  evidence_path: PathValue | None = None,
                  evidence_sha256: str | None = None) -> Report:
    """Verify a committed change and expose the documented report shape."""
    return cast(Report, verify(root, base, head, contract_path,
                               evidence_path=evidence_path, evidence_sha256=evidence_sha256))
