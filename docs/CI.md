# CI integration

Install ACV from a reviewed, immutable revision outside the candidate branch. Keep the baseline SHA in protected CI configuration, not in candidate-controlled files.

    acv init --require src/export.py --allow "src/*" --protect "tests/*"

Review the generated contract and commit it to the approved baseline. ACV does not infer which tests or files are critical.

    acv --repo TARGET --base BASE_SHA --head HEAD_SHA --format sarif --output acv.sarif

The default output remains JSON. SARIF 2.1.0 represents failed checks as errors and missing evidence as warnings; the process exit code still indicates failure or unverified status. SARIF support does not automatically enable a hosting platform's code-scanning product.

Use a full checkout or fetch the approved baseline before verification. An untrusted candidate must not control the verifier installation, baseline selection, workflow, or evidence source. Do not execute untrusted pull request code with repository secrets or write permissions.

For runtime checks, see [runtime evidence](RUNTIME-EVIDENCE.md).
