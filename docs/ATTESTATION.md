# Detached evidence signatures

Optional OpenSSL 3 integration authenticates exact observation bytes using an independently trusted Ed25519 public key. It does not authenticate the quality or honesty of the test harness. Keep the private key only in the trusted supervisor outside the candidate environment. The CLI accepts PEM keys; encrypted private keys are not supported by this noninteractive prototype.

Create keys on the trusted supervisor (do not commit private keys):

    openssl genpkey -algorithm ED25519 -out supervisor-key.pem
    openssl pkey -in supervisor-key.pem -pubout -out supervisor-public.pem

After an independently supervised run:

    acv attest sign --evidence observation.json --private-key supervisor-key.pem --output observation.sig

On the verifier, obtain the public key through an independently authenticated channel, not from the candidate:

    acv attest verify --evidence observation.json --signature observation.sig --public-key supervisor-public.pem

The command prints the SHA-256 only on success. Supply that exact digest to the ordinary verifier with --evidence-sha256; the verifier checks the bytes again and binds them to the approved baseline, head and contract. Do not proceed after an unsuccessful signature check. Never sign unreviewed candidate-provided evidence. Reports remain unsigned and no signature implies behavior beyond the approved check.
