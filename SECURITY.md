# Security model

ACV is not a sandbox. Use a trusted Git installation and a trusted, complete local repository object database (not an attacker-controlled .git directory). Do not use arbitrary repository configurations. Keep the approved baseline SHA and the verifier installation outside the candidate's control. Never run a modified verifier from the candidate branch as a trusted gate.

The tool reads committed trees and regular blobs, never executes candidate code, and does not evaluate commands embedded in contracts. Symbolic links are not followed. Runtime requirements remain unverified. Reports are unsigned; they are not attestations. Large repository trees, large numbers of checks, malicious object databases, and local resource exhaustion are outside this prototype's security guarantees.

Report vulnerabilities privately to the maintainer if possible; do not publish secrets or exploit payloads in issues.
