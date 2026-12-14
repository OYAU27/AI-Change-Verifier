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

## Automated v1.0.0 release

The Release workflow runs on a version-file change on main (or a maintainer's manual dispatch on main). It reuses all five verification workflows for the exact event commit. Only the final publish job has repository write permission. It downloads the verified distributions, adds SHA-256 checksums and publishes a GitHub Release targeting that commit. A failed check prevents publication. If a release or tag already exists, the workflow stops rather than replacing it. PyPI publication is separate and requires an authorized account owner to configure a Trusted Publisher and manually dispatch the dedicated workflow.

## Publish the verified v1.0.0 distribution to PyPI

The dedicated workflow, `publish-pypi.yml`, is manually dispatched from main after the public v1.0.0 release exists. It checks the exact release tag commit, verifies the distribution checksums, checks package metadata and passes only the verified wheel and sdist to the OIDC publishing job. No API token is stored in the repository.

Configure a pending publisher at https://pypi.org/manage/account/publishing/ if the project name is available, or an existing trusted publisher if you already own the project:

| Field | Value |
| --- | --- |
| PyPI project name | ai-change-verifier |
| GitHub owner | OYAU27 |
| Repository | AI-Change-Verifier |
| Workflow filename | publish-pypi.yml |
| Environment | pypi |

Review the GitHub environment protection settings and restrict publication to authorized maintainers. Then dispatch the workflow from the Actions UI on main. Verify the public PyPI project and a clean installation after it succeeds. Do not rerun a successful upload or attempt to claim a name owned by another publisher.

## GitHub Marketplace

The root action.yml and composite entry point are included in v1.0.0. From the GitHub release editor, enable publication to Marketplace, choose relevant categories, review the Marketplace Developer Agreement and publish the action. Two-factor authentication is required. This account-owner step is separate from creating the release and cannot be inferred from a successful action smoke test. See https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace.
