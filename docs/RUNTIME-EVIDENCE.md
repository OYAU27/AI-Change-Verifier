# Runtime observation protocol

ACV is deliberately not a test runner. Run tests using your own trusted, isolated CI or execution service. The approved baseline contract may define a runtime requirement such as:

    {"id":"export-behavior","kind":"runtime","check":"export-integration-v1"}

The external observer must independently check out the exact head, run the approved check (not a candidate-controlled substitute), record its exit code and hash the captured log. Produce JSON with the following fields:

    {
      "version": 1,
      "base": "<approved baseline commit>",
      "head": "<tested candidate commit>",
      "contract_sha256": "<digest from baseline contract>",
      "checks": [
        {"id":"export-behavior","check":"export-integration-v1",
         "exit_code":0,"log_sha256":"<SHA-256 of captured log>"}
      ]
    }

Obtain the SHA-256 digest of this exact JSON file through a separately trusted channel. Then use the verifier from a trusted installation:

    acv --repo TARGET --base BASE --head HEAD --evidence observation.json --evidence-sha256 TRUSTED_DIGEST

A matching digest establishes integrity relative to the trusted digest only. ACV does not authenticate the observer, retrieve or validate log content, or prove that the observer ran the check. A check without a record remains unverified; mismatched envelope or check identifiers are input errors. Nonzero exit codes fail. Do not use an agent's own self-reported digest as a trust anchor.

Signed attestations and a hardened observer are future work.

## Optional observer

Run only in an independently isolated, disposable environment. The verifier remains read-only. Prepare a trusted JSON plan outside the candidate checkout, with one or more objects like:

    [{"id":"export-behavior","check":"export-integration-v1","argv":["/absolute/path/to/trusted/python","-I","/trusted/tests/export_test.py"],"timeout":60}]

The trusted test harness, plan, executable and observation output must be outside the candidate checkout. Ensure HEAD matches the candidate and the checkout has no modified, untracked or ignored files. Use operating-system-level isolation, a restricted network, no secrets and resource quotas. The command does not create that isolation itself.

    acv observe --repo TARGET --base BASE --head HEAD --plan PLAN.json --output-dir NEW_DIRECTORY --isolated-environment

The observer runs each command without a shell, captures combined output, records exit codes and hashes, and prints the resulting bundle digest. A failed test is recorded as a nonzero exit code; observer exit 0 only means evidence was produced, not that tests passed. Failed collection may leave logs but no complete bundle. Export the digest separately through a trusted channel before using the verifier. This is still not a signed attestation or a guarantee against a malicious process sharing the same sandbox identity.
