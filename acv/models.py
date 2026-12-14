"""Validated wire models shared by the verifier, observers and presentation layers."""
from os import PathLike
from typing import Literal, TypedDict

Verdict = Literal["pass", "fail", "unverified"]
PathValue = str | PathLike[str]


class _RuleOptional(TypedDict, total=False):
    path: str
    text: str
    check: str
    description: str


class Rule(_RuleOptional):
    id: str
    kind: str


class _ContractOptional(TypedDict, total=False):
    allow: list[str]
    protect: list[str]


class Contract(_ContractOptional):
    version: int
    requirements: list[Rule]


class Observation(TypedDict):
    id: str
    check: str
    exit_code: int
    log_sha256: str


class EvidenceBundle(TypedDict):
    version: int
    base: str
    head: str
    contract_sha256: str
    checks: list[Observation]


class PlanItem(TypedDict):
    id: str
    check: str
    argv: list[str]
    timeout: int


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
