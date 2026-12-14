# AI Change Verifier (ACV)

[![CI](https://github.com/OYAU27/AI-Change-Verifier/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/OYAU27/AI-Change-Verifier/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/OYAU27/AI-Change-Verifier)](https://github.com/OYAU27/AI-Change-Verifier/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](pyproject.toml)

**Verify changes against an approved Git baseline, not an agent's completion message.**

ACV is an offline, open-source verification tool for AI-assisted and human-authored code changes. It checks committed snapshots against a contract that is controlled by the reviewer rather than the implementing agent. No AI model, API key, or runtime Python dependency is required.

[Download stable release](https://github.com/OYAU27/AI-Change-Verifier/releases/latest) · [Quickstart](docs/QUICKSTART.md) · [CI integration](docs/CI.md) · [Give feedback](https://github.com/OYAU27/AI-Change-Verifier/issues/16)

## Why this matters for open-source maintainers

AI-assisted development can accelerate implementation, but maintainers remain responsible for reviewing pull requests, preserving regression tests, checking scope and deciding whether changes are ready to release. An agent's completion message or its own passing tests alone cannot establish that the original review requirements were met.

ACV provides an independent, deterministic review gate: approve the contract before delegating implementation, compare immutable Git snapshots afterward, and require separately trusted evidence for behavioral requirements. Its purpose is to make AI-assisted contributions easier to review and audit without trusting the implementing agent to certify its own work. It works locally with [Codex and other coding agents](docs/CODEX.md), without an AI subscription or API key.

The project is intended for maintainers of software libraries, CI workflows and repositories accepting AI-assisted contributions. It complements existing tests, human review and security tools rather than replacing them.

## Engineering evidence and maintenance

| Verification | Recorded result |
| --- | --- |
| Published stable version | [v1.0.0](https://github.com/OYAU27/AI-Change-Verifier/releases/tag/v1.0.0) |
| v1.0.2 candidate regression matrix | [7/7 jobs passed](https://github.com/OYAU27/AI-Change-Verifier/actions/runs/49369429821), including Linux, Windows and macOS |
| v1.0.2 candidate quality | [100 tests passed, 95% combined line/branch coverage, strict typing of 19 source files](https://github.com/OYAU27/AI-Change-Verifier/actions/runs/49369429664) |
| Dedicated integration checks | [Package](https://github.com/OYAU27/AI-Change-Verifier/actions/runs/49369429632), [Docker](https://github.com/OYAU27/AI-Change-Verifier/actions/runs/49369429654), [desktop](https://github.com/OYAU27/AI-Change-Verifier/actions/runs/49369429711), [Ed25519](https://github.com/OYAU27/AI-Change-Verifier/actions/runs/49369429692) |

These are maintainer engineering results for [the exact tested v1.0.2 commit](https://github.com/OYAU27/AI-Change-Verifier/commit/00631583a8af9f5c6284b1a16406e56c5fa747e8), not independent adoption figures. The [release workflow](https://github.com/OYAU27/AI-Change-Verifier/actions/runs/49369430104) must pass separately before that version is published. See [published releases](https://github.com/OYAU27/AI-Change-Verifier/releases) for current availability.

Maintenance priorities are reliability, security fixes, compatible interfaces, reproducible defect reports, reviewable release artifacts and real user feedback. See [pull request history](https://github.com/OYAU27/AI-Change-Verifier/pulls?q=is%3Apr+is%3Aclosed), [maintenance policy](docs/MAINTENANCE.md) and [release criteria](docs/RELEASE.md). Independent [usability feedback](https://github.com/OYAU27/AI-Change-Verifier/issues/16) and [security review](https://github.com/OYAU27/AI-Change-Verifier/issues/15) are welcome. External adoption and independent security assurance have not yet been established.

## Try it without risking a repository

After installing, run `acv demo --output-dir acv-demo` and open `acv-demo/fail.html` in your browser. ACV creates an isolated temporary synthetic Git repository, checks three real committed snapshots or evidence states, and exports self-contained reports. It does not change your own Git repository or execute candidate code.

| Demonstration | Expected result |
| --- | --- |
| Implementation present, runtime proof missing | **UNVERIFIED** |
| Independent fixture check produces valid evidence | **PASS** |
| Candidate changes a protected test | **FAIL** |

The examples are synthetic, not customer results. See [the first-run guide](docs/QUICKSTART.md) for exact commands and how to interpret evidence.

## Why ACV?

- **Baseline-owned rules:** candidate commits cannot silently replace the approved contract.
- **Explicit outcomes:** pass, fail, or unverified; missing runtime evidence is never a pass.
- **Reviewable evidence:** commit IDs, contract digest, changed paths, protected-path findings and requirement outcomes.
- **Portable integrations:** CLI, read-only desktop UI, JSON, SARIF and self-contained HTML reports.
- **Optional execution evidence:** restricted Linux Docker adapter and detached Ed25519 signatures via OpenSSL 3.

ACV focuses on explicit change contracts. It is not a semantic code reviewer, a general security scanner or a replacement for meaningful tests.

## Quick start

Requires Python 3.10+ and Git. Clone a reviewed revision and install it:

```bash
git clone https://github.com/OYAU27/AI-Change-Verifier.git
cd AI-Change-Verifier
python -m pip install .
acv --help
acv demo --output-dir acv-demo
```

Alternatively, download the wheel and `SHA256SUMS` from [GitHub Releases](https://github.com/OYAU27/AI-Change-Verifier/releases/latest). Verify the wheel against the published checksum, then install it with `python -m pip install path/to/downloaded.whl` (replace the path with the actual wheel filename). PyPI publication is optional and not enabled.

In a target repository, create and review a starter contract before implementation:

```bash
acv init --require src/export.py --allow "src/*" --protect "tests/*"
git add .acv.json
git commit -m "Define approved change contract"
```

Save the approved commit ID outside the implementing agent's control. After implementation, verify the candidate using a trusted ACV installation:

```bash
acv verify --repo /path/to/target --base BASE_SHA --head HEAD_SHA --output report.json
```

Replace both placeholders with actual commit IDs. Only committed snapshots are inspected; output files must not already exist.

## Contract example

```json
{
  "version": 1,
  "allow": ["src/*"],
  "protect": ["tests/*"],
  "requirements": [
    {"id": "export-file", "kind": "exists", "path": "src/export.py"},
    {"id": "export-check", "kind": "runtime", "check": "export-integration-v1"}
  ]
}
```

| Rule | Evidence |
| --- | --- |
| exists | Regular Git file blob exists |
| absent | No Git tree entry at path |
| contains | Exact literal occurs in regular file, not semantic proof |
| changed | Leaf entry differs between snapshots |
| runtime | Trusted external observation, otherwise unverified |

Patterns follow Python fnmatchcase against full paths; asterisks may span slashes. Protection takes precedence over allowed scope. Candidate contract changes fail. Empty Git tree objects are treated as leaf changes; ordinary nonempty directories are represented by their children. Resource limits apply (see [security model](SECURITY.md)).

Exit codes: **0** all configured checks pass; **1** failed check; **2** unverified; **3** input or tool error.

## Interfaces and integrations

| Interface | Command or guide |
| --- | --- |
| Desktop | `acv desktop` (requires Tk and a graphical display) |
| Portable visual report | `--format html --output report.html` |
| GitHub Action | SHA-pinned composite Action; [integration guide](docs/CI.md) |
| Coding agents | [Codex and other agents](docs/CODEX.md) |
| CI / SARIF | `--format sarif`; [CI guide](docs/CI.md) |
| JSON Schemas | `acv schema contract`, `acv schema evidence`, `acv schema report` |
| Runtime observations | [Observer guide](docs/RUNTIME-EVIDENCE.md) |
| Restricted Docker checks | [Container guide](docs/CONTAINER.md) |
| Evidence signatures | [Ed25519 guide](docs/ATTESTATION.md) |

## Reproducible quality checks

```bash
python -m pip install ".[test]"
python -m unittest discover -s tests -v
python examples/evaluate.py
python examples/benchmark.py --files 1000 --iterations 5
```

The CI matrix covers Linux, macOS and Windows, with separate Docker, graphical Tk and Ed25519 integration jobs. The package pipeline builds a wheel and source distribution, installs the wheel, runs an end-to-end smoke test from a temporary repository and exports synthetic evaluation results. See [release criteria](docs/RELEASE.md) and [related tools](docs/COMPARISON.md). Benchmark data is synthetic and is not a head-to-head comparison with named competing projects.

## Security and scope

Use a trusted ACV installation, Git executable, object database and approved baseline. The default verifier does not execute candidate code. Optional observers require a caller-provisioned disposable environment; the Docker adapter shares the host kernel and is not a hardened sandbox. Signatures authenticate evidence bytes against a trusted key, not test quality. Reports are unsigned. No independent security audit or verified external adoption is claimed.

Read [SECURITY.md](SECURITY.md) before running candidate code. Contributions and reproducible bug reports are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md), [changelog](CHANGELOG.md) and [roadmap](docs/ROADMAP.md).

MIT licensed. Independent project, not affiliated with OpenAI.

## Quality and maintenance

See [quality gates](docs/QUALITY.md), [compatibility and maintenance](docs/MAINTENANCE.md), and [external usability evaluation protocol](docs/USABILITY-REVIEW.md). The typed Python API is available as `acv.typed_api.verify_report`. External user evaluation and named competitor measurements are not yet completed.
