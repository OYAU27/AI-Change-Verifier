# Restricted Docker observer

Linux only; use a disposable VM, trusted local Docker daemon and trusted preloaded immutable image. No remote daemon, mutable tag or image download is accepted. Use an image ID from a separately reviewed image, or a locally available repository digest. The image must not declare volumes. The trusted harness must be installed in the reviewed image. The entrypoint rejects paths under /candidate, /tmp, /proc, /sys and /dev. This lexical restriction does not validate symlinks or the behavior of trusted image executables.

Prepare the approved runtime check contract and external JSON plan as described in [runtime evidence](RUNTIME-EVIDENCE.md). The command arguments refer to the image filesystem, not the host. Run:

    acv observe-container --repo TARGET --base BASE --head HEAD --plan PLAN.json --output-dir NEW_DIRECTORY --image sha256:REPLACE_WITH_ACTUAL_IMAGE_ID --disposable-host

The candidate is exported directly from Git regular blobs; symbolic links, submodules, empty tree objects, .git path components, and oversized snapshots are rejected. No candidate checkout filters run. The container receives only the read-only snapshot at /candidate, with a writable bounded /tmp, no network, UID 65534, dropped capabilities and process/CPU/memory limits. Output is bounded and hashed outside the container. Containers are removed on completion or failure. A missing or incomplete observation is never a passing runtime result.

Docker shares the host kernel. This is a defense-in-depth adapter, not a hardened VM or authenticated attestation. Use an isolated disposable Linux host with no secrets and external disk quotas. The harness must independently validate behavior; an exit code alone cannot prove tests were meaningful. Export the observation digest via a trusted channel before verifying.
