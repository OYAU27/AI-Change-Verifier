# External usability evaluation protocol

This is a recruitment and measurement protocol, not completed external user research.

Recruit at least five consenting developers who did not build ACV, across two operating systems and differing Git/CI experience. Give them only the public repository URL. Ask them to install the released wheel, run the demo, identify the reason for a failed check, create a contract in a disposable repository, and interpret a missing runtime observation. Allow normal documentation lookup; do not coach unless necessary.

Record anonymously: OS, task completion, elapsed time, blocking error, assistance, and a 1–5 ease-of-use rating. Ask for one confusing step and one reason to adopt or not adopt the tool. Do not collect source code, tokens, personal identifiers or proprietary project data. Publish aggregate results and limitations with consent.

Proposed initial acceptance: at least four of five complete each core task without assistance; all understand that UNVERIFIED is not PASS. Resolve recurring blockers before claiming external usability. The existing installed-wheel and browser smoke tests are internal engineering evidence only.
