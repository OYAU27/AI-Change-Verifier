# Compatibility and maintenance policy

- Supported runtime: Python 3.10–3.13 (CI tests the endpoints on Linux, Windows and macOS), Git with the commands documented in SECURITY.md. New Python releases are not automatically declared supported.
- Versioning: SemVer for the CLI, documented contract/evidence/report schema and Action inputs/outputs. Patch releases fix defects; security fixes may reject inputs previously accepted unsafely. Minor releases add compatible capabilities; major releases may break documented interfaces.
- Schema versions: v1 remains readable while supported. Changes in accepted resource limits are documented in the changelog. A future incompatible wire format requires a new schema version and migration guide.
- Releases: immutable version tags and GitHub Release assets; do not replace released bytes. Verify checksums and available provenance before installing.
- Updates: review release notes, verify a new wheel, test against a representative repository, then change a CI Action's immutable pin. Rollback uses the prior reviewed version unless affected by a security defect.
- Support: best effort, no guaranteed SLA. Security reports use SECURITY.md. Reproduce bugs using minimal non-confidential fixtures. Avoid publishing unreviewed exploit details.
- Scope: GitHub-first distribution. PyPI and Marketplace publication are intentionally deferred.
