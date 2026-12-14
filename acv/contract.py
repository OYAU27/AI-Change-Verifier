"""Strict parsing for the baseline-owned change contract."""
import json
from typing import cast, NoReturn
from .models import Contract
from pathlib import PurePosixPath

from .git import VerificationError

MAX_PATTERNS = 256
MAX_PATTERN_LENGTH = 512
MAX_REQUIREMENTS = 1000


def validate_path(value: object) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise VerificationError("invalid repository-relative path")
    if any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise VerificationError("path contains non-portable control or surrogate characters")
    if PurePosixPath(value).is_absolute() or any(
        part in ("", ".", "..") for part in value.split("/")
    ) or ":" in value:
        raise VerificationError("unsafe repository-relative path")
    return value


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise VerificationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value: str) -> NoReturn:
    raise VerificationError(f"invalid JSON constant: {value}")


def load(raw: bytes) -> Contract:
    try:
        contract = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                              parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise VerificationError(f"invalid contract: {exc}") from exc
    if not isinstance(contract, dict) or type(contract.get("version")) is not int or contract["version"] != 1:
        raise VerificationError("contract version must be 1")
    if set(contract) - {"version", "allow", "protect", "requirements"}:
        raise VerificationError("unknown contract fields")
    for key in ("allow", "protect"):
        values = contract.get(key, [])
        if (not isinstance(values, list) or len(values) > MAX_PATTERNS
                or not all(isinstance(v, str) and 0 < len(v) <= MAX_PATTERN_LENGTH for v in values)):
            raise VerificationError(f"{key} must contain at most {MAX_PATTERNS} non-empty patterns "
                                    f"of at most {MAX_PATTERN_LENGTH} characters")
    rules = contract.get("requirements")
    if not isinstance(rules, list) or not 1 <= len(rules) <= MAX_REQUIREMENTS:
        raise VerificationError(f"requirements must contain 1–{MAX_REQUIREMENTS} entries")
    seen = set()
    for rule in rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str) or not rule["id"] or rule["id"] in seen:
            raise VerificationError("requirement IDs must be unique non-empty strings")
        seen.add(rule["id"])
        kind = rule.get("kind")
        if kind not in ("exists", "absent", "contains", "changed", "runtime"):
            raise VerificationError(f"unsupported requirement kind: {kind}")
        fields = {"id", "kind", "description"}
        if kind == "runtime" and "check" in rule:
            fields.add("check")
            if not isinstance(rule["check"], str) or not rule["check"].strip():
                raise VerificationError("runtime check must be a non-empty identifier")
        if kind != "runtime":
            fields.add("path")
            validate_path(rule.get("path"))
        if kind == "contains":
            fields.add("text")
            if not isinstance(rule.get("text"), str) or not rule["text"]:
                raise VerificationError("contains requires non-empty text")
            try:
                rule["text"].encode("utf-8")
            except UnicodeError as exc:
                raise VerificationError("contains text must be valid UTF-8") from exc
        if set(rule) - fields or ("description" in rule and not isinstance(rule["description"], str)):
            raise VerificationError("invalid requirement fields")
    return cast(Contract, contract)
