# Quality gates

Deterministic adversarial mutation tests exercise malformed contract/evidence data, and a seeded Git differential test compares ACV leaf changes with Git's own no-rename name-only diff for ordinary file mutations. Empty Git trees are covered separately because ordinary Git diff does not enumerate them.

The quality workflow runs Ruff, a focused mypy check for the typed API boundary, combined line/branch coverage with a 75% minimum threshold, including real Docker and graphical-display tests, adversarial regression tests and a pinned CPython source-tree benchmark. The benchmark fetches Git objects only, adds synthetic baseline/candidate objects, and never runs CPython source. It measures one scenario on one runner, not all repositories.

The release workflow verifies the complete matrix and quality gate before publication. Third-party Actions are pinned to resolved full commit IDs. Artifact provenance is generated for the actual distribution files before publishing. Verify using the GitHub CLI:

    gh attestation verify ai_change_verifier-1.0.2-py3-none-any.whl --repo OYAU27/AI-Change-Verifier

Provenance links artifacts to a workflow; it is not a security audit, reproducible-build claim or SLSA certification.

External usability and named competitor experiments remain distinct from engineering gates. See USABILITY-REVIEW.md and COMPARISON.md.

## Expanded audit

Additional regression coverage targets CLI rejection paths, signatures, malformed plans, container failures and desktop dialogs. A whole-package `mypy --strict acv action_runner.py` diagnostic is exported even when it fails. The existing strict public API check remains a gate. Do not claim a clean whole-package result until the diagnostic exits zero; do not suppress errors to inflate coverage or typing metrics.

The expanded type-check gate covers all implementation modules and the composite Action entry point. Shared TypedDicts describe validated contracts, evidence, execution plans and reports; JSON parsing remains a dynamic input boundary with runtime validation. The release gate requires a clean strict result, not a diagnostic-only report.
