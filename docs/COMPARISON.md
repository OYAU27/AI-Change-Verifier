# Related tools and comparison (2026-12-14)

Documentation review, not a head-to-head runtime benchmark. No superiority or external adoption is claimed.

| Tool | Documented focus | How it relates to ACV |
| --- | --- | --- |
| [Backcheck](https://github.com/VectorInstitute/backcheck) | Examines Claude Code session records and supports claims with observed events | ACV does not parse natural-language claims or require agent transcripts; it checks an approved Git contract |
| [claim-check](https://github.com/MuhammadMoeezKhan/claim-check) | Test tampering heuristics, clean reruns, held-out checks and receipts | ACV protects explicitly selected paths and imports commit-bound observations; it does not provide equivalent test-tamper heuristics or held-out test generation |
| [MaruCheck](https://github.com/Kidus-M/MaruCheck) | Quality contracts, regression memory and test adapters | ACV is narrower: committed snapshots, no runtime Python dependencies, explicit evidence and local reports |

## Measurement protocol

Run `python examples/benchmark.py --files 1000 --iterations 5` for ACV's synthetic correctness and latency measurements. Compare tools only on a common declared task, pinned revisions, identical inputs and machine configuration; report unsupported scenarios separately. The tools consume different evidence types, so their published timing numbers are not directly comparable. No third-party executables were run for this review. Do not treat a protected-file mutation check as proof that all behavioral regressions are detected.

## Reference evaluation

`python examples/evaluate.py` exercises nine synthetic static contract scenarios on real Git commits and compares ACV against a minimal file-existence reference. It reports both expected and observed decisions and per-scenario latency. The reference is deliberately weaker; it is not a named competing project. The package workflow also runs a 1,000-file synthetic latency benchmark. A fair cross-tool performance experiment remains unperformed because the tools have different inputs and verification semantics.
