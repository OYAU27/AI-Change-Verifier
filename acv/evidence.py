"""Import runtime observations pinned by an independently obtained digest.

The digest is a trust anchor, not a signature. ACV never executes candidate code.
"""
import hashlib
import hmac
import json
import re
from pathlib import Path
from typing import cast
from .models import EvidenceBundle, Observation, PathValue, Rule

from .contract import reject_constant, unique_object
from .git import VerificationError

MAX_EVIDENCE_BYTES = 2_000_000
HEX_DIGEST = re.compile(r"[0-9a-f]{64}")
OBJECT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


def read_evidence(path: PathValue, expected_sha256: str) -> tuple[EvidenceBundle, dict[str, Observation], str]:
    if not isinstance(expected_sha256, str) or not HEX_DIGEST.fullmatch(expected_sha256):
        raise VerificationError("evidence digest must be a lowercase SHA-256")
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_EVIDENCE_BYTES + 1)
    if len(raw) > MAX_EVIDENCE_BYTES:
        raise VerificationError("runtime evidence exceeds size limit")
    actual = hashlib.sha256(raw).hexdigest()
    if not hmac.compare_digest(actual, expected_sha256):
        raise VerificationError("runtime evidence digest mismatch")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise VerificationError("invalid runtime evidence JSON") from exc
    if not isinstance(data, dict) or set(data) != {
        "version", "base", "head", "contract_sha256", "checks"
    } or type(data["version"]) is not int or data["version"] != 1:
        raise VerificationError("invalid runtime evidence envelope")
    for key, pattern in (("base", OBJECT_ID), ("head", OBJECT_ID), ("contract_sha256", HEX_DIGEST)):
        if not isinstance(data[key], str) or not pattern.fullmatch(data[key]):
            raise VerificationError(f"invalid runtime evidence {key}")
    if not isinstance(data["checks"], list):
        raise VerificationError("runtime checks must be an array")
    records: dict[str, Observation] = {}
    for item in data["checks"]:
        if not isinstance(item, dict) or set(item) != {"id", "check", "exit_code", "log_sha256"}:
            raise VerificationError("invalid runtime check record")
        if not all(isinstance(item[key], str) and item[key] for key in ("id", "check", "log_sha256")):
            raise VerificationError("invalid runtime check identifier")
        if item["id"] in records or type(item["exit_code"]) is not int or not HEX_DIGEST.fullmatch(item["log_sha256"]):
            raise VerificationError("duplicate or malformed runtime check record")
        records[item["id"]] = cast(Observation, item)
    return cast(EvidenceBundle, data), records, actual


def bind_evidence(path: PathValue, expected_sha256: str, base: str, head: str,
                  contract_sha256: str, requirements: list[Rule]) -> tuple[dict[str, Observation], str]:
    data, records, actual = read_evidence(path, expected_sha256)
    if (data["base"], data["head"], data["contract_sha256"]) != (base, head, contract_sha256):
        raise VerificationError("runtime evidence does not bind to this verification")
    expected = {rule["id"]: rule["check"] for rule in requirements
                if rule["kind"] == "runtime" and "check" in rule}
    for identifier, item in records.items():
        if identifier not in expected or item["check"] != expected[identifier]:
            raise VerificationError("runtime evidence check is not in the approved contract")
    return records, actual
