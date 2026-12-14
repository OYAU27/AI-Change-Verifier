"""Machine-readable reports for local use and code-scanning systems."""
from urllib.parse import quote_from_bytes
from .models import Report

RULES = {
    "protected-change": "Protected path changed",
    "outside-scope": "Change outside approved scope",
    "requirement-failed": "Approved requirement failed",
    "requirement-unverified": "Approved requirement lacks evidence",
}


def sarif(report: Report) -> dict[str, object]:
    results: list[dict[str, object]] = []

    def add(rule: str, message: str, path: str | None = None, level: str = "error") -> None:
        result: dict[str, object] = {"ruleId": rule, "level": level, "message": {"text": message}}
        if path is not None:
            uri = quote_from_bytes(path.encode("utf-8", "surrogateescape"), safe="/")
            result["locations"] = [{"physicalLocation": {"artifactLocation": {
                "uri": uri, "uriBaseId": "%SRCROOT%"
            }}}]
        results.append(result)

    for finding in report["findings"]:
        add(finding["code"], RULES[finding["code"]], finding["path"])
    for item in report["requirements"]:
        if item["status"] == "pass":
            continue
        evidence = item["evidence"]
        path = evidence.get("path") if isinstance(evidence, dict) else None
        unverified = item["status"] == "unverified"
        rule = "requirement-unverified" if unverified else "requirement-failed"
        add(rule, f'{RULES[rule]}: {item["id"]}', path if isinstance(path, str) else None,
            level="warning" if unverified else "error")
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "AI Change Verifier",
                               "informationUri": "https://github.com/OYAU27/AI-Change-Verifier",
                               "rules": [{"id": key, "shortDescription": {"text": description}}
                                         for key, description in RULES.items()]}},
            "properties": {"verdict": report["verdict"], "base": report["base"],
                           "head": report["head"], "contract_sha256": report["contract_sha256"]},
            "results": results,
        }]
    }
