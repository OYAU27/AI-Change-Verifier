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
