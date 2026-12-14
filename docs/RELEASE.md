# Release criteria

A release candidate is not a published stable release. Before tagging a stable version, require successful checks for the exact release commit:

- Windows, Linux and macOS CI on the supported test matrix.
- Dedicated Linux Docker tests for successful and failing commands, timeout, log bounds and cleanup.
- Real Tk display smoke test under Xvfb (native desktop acceptance remains separate).
- OpenSSL 3 Ed25519 signature, tampering and wrong-key tests.
- Wheel and source distribution builds, twine check, installation and end-to-end CLI smoke outside the checkout.
- Schema validation, deterministic reports, synthetic correctness evaluation and benchmark artifacts.

Review [SECURITY](../SECURITY.md), [comparison scope](COMPARISON.md) and open issues. Do not claim hostile-code sandboxing, real-world adoption, or peer performance superiority. Release artifacts from GitHub Actions are not the same as a published GitHub Release or a PyPI package.

For an authorized maintainer: verify the final main commit, update the version and changelog to the approved stable version, rerun all checks, create a version tag and GitHub Release, and attach the verified artifacts. Publish to PyPI only after project ownership/name availability, trusted publishing and account configuration are confirmed. Never commit credentials. Preserve real development history.

## Automated v1.0.2 release

The Release workflow runs on a version-file change on main (or a maintainer's manual dispatch on main). It reuses all six verification workflows for the exact event commit. Only the final publish job has repository write permission. It downloads the verified distributions, adds SHA-256 checksums and publishes a GitHub Release targeting that commit. A failed check prevents publication. If a release or tag already exists, the workflow stops rather than replacing it. PyPI publishing is not enabled.

The quality gate and artifact provenance are required for v1.0.2. See QUALITY.md.
