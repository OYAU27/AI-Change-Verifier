# AI Change Verifier (ACV)

**Verify Git changes against an approved baseline, not an agent's completion message.**

ACV is an independent, offline Python CLI for deterministic change-contract verification of AI-assisted or human-authored commits. No model, API key, or runtime Python dependency is required. An approved contract lives in the baseline commit, so changing the candidate's contract cannot rewrite the rules.

## Quick start

Requires Python 3.10+ and Git.

    git clone https://github.com/OYAU27/AI-Change-Verifier.git
    cd AI-Change-Verifier
    python -m acv --help
    python -m unittest discover -s tests -v
    python examples/demo.py

Optional: install with `python -m pip install .` (build tools may require network access).

Create a starter contract with `python -m acv init --require src/export.py --allow "src/*" --protect "tests/*"` or use the example. Review the generated rules.

In a target repository, review and commit an approved `.acv.json` before starting implementation. Keep its commit SHA outside the implementing agent's control. From a trusted copy of ACV, run:

    python -m acv --repo /path/to/target --base BASE_SHA --head HEAD_SHA --output report.json

Substitute actual Git commit IDs. Uncommitted edits are not inspected. The output path must not already exist.

## Contract

See [example](examples/contract.json). `allow` limits changed paths; omitted means unrestricted, empty means none. `protect` always wins. Patterns follow Python fnmatchcase against full paths (asterisks may span slashes). Candidate contract changes always fail.

| Rule | Evidence |
| --- | --- |
| exists | Regular Git file blob exists |
| absent | No Git tree entry at path |
| contains | Exact UTF-8 literal occurs in regular file; not semantic proof |
| changed | File mode or object ID differs between snapshots |
| runtime | Unverified by default; optional caller-pinned external observation |

For a portable, offline visual report use `--format html --output report.html` and open the file locally. For CI, `--format sarif` produces SARIF 2.1.0 findings; see [CI integration](docs/CI.md). Reports include baseline and head commit IDs, contract SHA-256, findings, requirement evidence, and verdict. Exit codes: 0 all configured checks pass, 1 failed check, 2 unverified, 3 input/tool error.

## Status and trust

Release candidate 1.0.0rc1. Static checks do not prove functionality, detect all test tampering, or certify release readiness. The default verifier does not execute candidate code or verify signed runtime attestations. The optional observer executes a trusted external plan only in a caller-provisioned isolated environment. A trusted external observer may supply a commit-bound observation file and an independently obtained digest; see [runtime evidence](docs/RUNTIME-EVIDENCE.md). Use an independently trusted verifier, Git installation, repository object store, and baseline SHA. See [SECURITY](SECURITY.md) and [roadmap](docs/ROADMAP.md).

External adoption has not yet been verified. Contributions and reproducible bug reports are welcome. MIT license; unaffiliated with OpenAI.

### Versioned schemas

Export Draft 2020-12 schemas with `acv schema contract`, `acv schema evidence`, or `acv schema report`. The installed schemas describe the wire format; the verifier additionally enforces semantic checks (unique IDs, Git identity and trusted digests). See [schema documentation](docs/SCHEMAS.md).

## Desktop and restricted execution

Run `acv desktop` for read-only verification and JSON/HTML export (requires Tk and a graphical desktop). For approved runtime checks, `acv observe-container` can execute exact committed regular-file snapshots using a trusted immutable Docker image on a disposable Linux host. See [container observer](docs/CONTAINER.md). Docker is not a complete security boundary against hostile code; use a separately isolated disposable VM.

Trusted supervisors may create and verify detached Ed25519 evidence signatures using `acv attest` and OpenSSL 3; see [attestation](docs/ATTESTATION.md). No signature or report replaces independently reviewed test design.

## Reproducible evaluation and release checks

Run `python examples/evaluate.py` for synthetic correctness against a deliberately limited file-existence reference, or `python examples/benchmark.py --files 1000 --iterations 5` for timing. The package workflow builds wheel/sdist, installs the wheel, validates schemas and exercises the installed CLI from a separate temporary repository, including real fixture observation, detached signing, tampering and protected-file deletion. See [release criteria](docs/RELEASE.md). These tests are not a benchmark of competing products.
