# Quality gates

Every release must pass the cross-platform regression matrix, installed-wheel smoke test, real Linux Docker and Tk integration, Ed25519 integration, and the quality workflow.

- Ruff checks implementation syntax, undefined names and related correctness rules.
- `mypy --strict acv action_runner.py` checks all implementation modules and the Action entry point. Shared TypedDicts define validated contracts, plans, evidence and reports. JSON is dynamically parsed and validated before use.
- Combined line/branch coverage must reach at least 90%, with real Docker and graphical tests included. Do not lower the gate or exclude code to manufacture a passing result.
- Seeded malformed-input tests and Git differential regressions exercise fail-closed behavior; empty tree objects are tested separately.
- A pinned CPython source-tree benchmark imports Git objects only and verifies a synthetic one-file change without executing CPython source. This is not a general performance guarantee.

Quality artifacts include coverage JSON, strict type-check output and benchmark measurements. Release Actions are pinned to full commit IDs. Artifact provenance is generated before publication for the actual wheel and source distribution:

    gh attestation verify ai_change_verifier-1.0.2-py3-none-any.whl --repo OYAU27/AI-Change-Verifier

Provenance links artifact bytes to a workflow; it is not a security audit, reproducible-build claim or SLSA certification.

External usability and competitor experiments are evaluated separately. See USABILITY-REVIEW.md and COMPARISON.md.
