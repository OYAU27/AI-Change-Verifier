# Your first verification

## Try ACV without a project

Install from a reviewed Git revision or verified wheel. Run:

    acv demo --output-dir acv-demo

Open fail.html, unverified.html and pass.html in the new folder. Compare the requirement rows, protected path findings and commit IDs. The demonstration uses actual Git commits and a trusted synthetic CSV check. The exported observation and log describe only that disposable fixture, not your project. No customer or adoption data is implied.

If you only want a console summary, use acv demo without an output directory.

## Verify your own change

Choose a Git repository you control and a clean, reviewed baseline. In it:

    acv init --require src/export.py --allow "src/*" --protect "tests/*"

Review the generated contract. Add literal, changed, absent or runtime rules where they make sense. Commit the contract and record its full commit SHA outside the implementation agent's control. Implement the feature, commit the change, then run a trusted ACV installation:

    acv verify --repo TARGET --base APPROVED_SHA --head CANDIDATE_SHA --format html --output verification.html

Use actual full commit IDs, not placeholder strings. If a protected file is intentionally changed, obtain reviewer approval and establish a new baseline rather than silently changing the candidate contract.

- PASS means every configured rule has passing evidence.
- FAIL means a configured requirement or change-scope rule was violated.
- UNVERIFIED means at least one required runtime observation is missing, without a higher-priority failure.
- An input error means verification did not complete.

Read SECURITY.md before any runtime execution. Neither static inspection nor a signed exit code can prove general correctness.
