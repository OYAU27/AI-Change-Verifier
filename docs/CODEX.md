# Using ACV with Codex and other coding agents

ACV does not call Codex or require an OpenAI account. The same review procedure works with any coding agent or human contributor.

1. Before delegating a task, define and review the baseline contract (see the README). Commit the contract and record the full baseline SHA outside the agent's control.
2. Give the agent the implementation task and allowed paths. Explain which tests and contract files are protected. The agent may run ordinary tests in an appropriate isolated environment, but its completion report is not verification evidence.
3. Review the candidate commit independently. Run ACV from an independently trusted checkout, installed wheel or SHA-pinned GitHub Action. Missing runtime observations must not be treated as success.
4. For behavioral requirements, run independently reviewed tests in a disposable environment and export evidence through a trusted channel. See RUNTIME-EVIDENCE.md and ATTESTATION.md.
5. Review all findings and the test design before merging. A passing contract does not prove the absence of all bugs.

Example agent task:

    Implement the CSV export described in the task.
    Only modify the approved source paths. Preserve the reviewed contract and
    existing regression tests. Commit the implementation and report the commit
    SHA, actual tests run, their outcomes, and known limitations.

Example independent command (use actual immutable IDs):

    acv verify --repo target --base APPROVED_SHA --head CANDIDATE_SHA --format html --output report.html

See CI.md for reusable GitHub Action integration. This is a documented workflow, not a Codex-specific API integration or an endorsement by OpenAI.
