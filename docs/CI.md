# CI integration

Install ACV from a reviewed, immutable revision outside the candidate branch. Keep the baseline SHA in protected CI configuration, not in candidate-controlled files.

    acv init --require src/export.py --allow "src/*" --protect "tests/*"

Review the generated contract and commit it to the approved baseline. ACV does not infer which tests or files are critical.

    acv --repo TARGET --base BASE_SHA --head HEAD_SHA --format sarif --output acv.sarif

The default output remains JSON. SARIF 2.1.0 represents failed checks as errors and missing evidence as warnings; the process exit code still indicates failure or unverified status. SARIF support does not automatically enable a hosting platform's code-scanning product.

Use a full checkout or fetch the approved baseline before verification. An untrusted candidate must not control the verifier installation, baseline selection, workflow, or evidence source. Do not execute untrusted pull request code with repository secrets or write permissions.

For runtime checks, see [runtime evidence](RUNTIME-EVIDENCE.md).

## Composite GitHub Action

Use the ACV action at an independently reviewed immutable full commit SHA. The caller must provide Python 3.10+ and a trusted Git installation. Check out the target with full history and without persisted credentials. The action only performs committed-snapshot verification; missing runtime evidence fails closed with exit code 2. The action is not a runtime test runner.

Example step (replace all placeholders):

    - id: acv
      uses: OYAU27/AI-Change-Verifier@REVIEWED_FULL_COMMIT_SHA
      with:
        repository: target
        base: APPROVED_BASELINE_FULL_SHA
        head: CANDIDATE_FULL_SHA
    - uses: actions/upload-artifact@v4
      if: always() && steps.acv.outputs.report != ''
      with:
        name: acv-report
        path: ${{ steps.acv.outputs.report }}

Keep the baseline ID and gate workflow under reviewer control. A candidate-controlled workflow or a local action checked out from a candidate is not an independent gate. Do not execute untrusted candidate code or use privileged pull_request_target workflows. Configure required checks using your own trusted workflow policy. The bundled Action is reusable via GitHub; Marketplace publication is separate.

A complete reviewer-triggered workflow template is available in [examples/github-review-gate.yml](../examples/github-review-gate.yml). Replace the ACV pin with a reviewed full commit SHA before installing it. Restrict execution and edits to trusted maintainers; it is not an automatic PR approval mechanism.
