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

## Automated GitHub release

The workflow runs on a version-file change on main or a maintainer's manual dispatch on main. It verifies the exact event commit with all six workflows. Read-only release preparation derives the stable version from the source, checks both distribution metadata records and demo verdicts, and requires the coverage, strict typing and real-repository benchmark artifacts, and produces nine release assets. Only the final job has repository write permission; it attests wheel and source distribution provenance. It verifies checksums before creating a tag or release.

A preexisting tag can be reused only when it points directly to the verified commit and no release exists. An existing release is never overwritten. If a partial draft exists, inspect it in GitHub before any manual recovery; never retarget a release tag. A manual dispatch uses the current selected main commit, not an older commit.

GitHub Releases is the primary distribution channel. PyPI and Marketplace publication are optional and not enabled.
