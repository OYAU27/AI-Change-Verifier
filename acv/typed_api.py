"""Typed public verification API."""
from .models import Finding as Finding, PathValue as PathValue, Report as Report
from .models import Requirement as Requirement, Verdict as Verdict
from .verifier import verify


def verify_report(root: PathValue, base: str, head: str,
                  contract_path: str = ".acv.json", *,
                  evidence_path: PathValue | None = None,
                  evidence_sha256: str | None = None) -> Report:
    """Verify a committed change and expose the documented report shape."""
    return verify(root, base, head, contract_path,
                  evidence_path=evidence_path, evidence_sha256=evidence_sha256)
