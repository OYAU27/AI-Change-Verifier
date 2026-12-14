"""Detached Ed25519 signatures for exact runtime evidence bytes.

The public key is an independently trusted identity, not proof of test quality.
Requires a trusted OpenSSL 3 executable; the core verifier remains dependency-free.
"""
import argparse
import hashlib
from functools import lru_cache
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

from .evidence import MAX_EVIDENCE_BYTES, read_evidence
from .git import VerificationError
from .models import PathValue

MAX_KEY_BYTES = 65536
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


def bounded_read(path: PathValue, limit: int) -> bytes:
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if not raw or len(raw) > limit:
        raise VerificationError("empty or oversized attestation input")
    return raw


@lru_cache(maxsize=1)
def openssl_executable() -> str:
    executable = shutil.which("openssl")
    if not executable:
        raise VerificationError("trusted OpenSSL 3 executable is required")
    try:
        version = subprocess.run([executable, "version"], stdin=subprocess.DEVNULL,
                                 capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VerificationError("OpenSSL version check failed") from exc
    if version.returncode or not version.stdout.startswith(b"OpenSSL 3."):
        raise VerificationError("OpenSSL 3 is required for Ed25519 attestation")
    return executable


def supported() -> bool:
    try:
        openssl_executable()
        return True
    except VerificationError:
        return False


def openssl(*args: PathValue) -> bytes:
    executable = openssl_executable()
    try:
        result = subprocess.run([executable, *map(str, args)],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VerificationError("OpenSSL execution failed") from exc
    if result.returncode:
        raise VerificationError("OpenSSL rejected key or signature")
    return result.stdout


def check_key(path: PathValue, public: bool) -> None:
    flags = ["-pubin"] if public else []
    der = openssl("pkey", *flags, "-in", path, "-pubout", "-outform", "DER")
    if len(der) != 44 or not der.startswith(ED25519_SPKI_PREFIX):
        raise VerificationError("attestation requires an Ed25519 key")


def evidence_bytes(path: PathValue) -> tuple[bytes, str]:
    raw = bounded_read(path, MAX_EVIDENCE_BYTES)
    digest = hashlib.sha256(raw).hexdigest()
    # Re-reading is safe: the exact digest must match before structural validation.
    read_evidence(path, digest)
    return raw, digest


def sign(evidence: PathValue, private_key: PathValue, output: PathValue) -> str:
    raw, digest = evidence_bytes(evidence)
    key_bytes = bounded_read(private_key, MAX_KEY_BYTES)
    with tempfile.TemporaryDirectory(prefix="acv-sign-") as directory:
        folder = Path(directory)
        key, data = folder / "key.pem", folder / "evidence.json"
        with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(key_bytes)
        data.write_bytes(raw)
        check_key(key, public=False)
        signature = openssl("pkeyutl", "-sign", "-rawin", "-inkey", key, "-in", data)
    if len(signature) != 64:
        raise VerificationError("invalid Ed25519 signature length")
    with Path(output).open("xb") as stream:
        stream.write(signature)
    return digest


def verify_signature(evidence: PathValue, signature: PathValue, public_key: PathValue) -> str:
    raw, digest = evidence_bytes(evidence)
    key_bytes = bounded_read(public_key, MAX_KEY_BYTES)
    signature_bytes = bounded_read(signature, 64)
    if len(signature_bytes) != 64:
        raise VerificationError("invalid Ed25519 signature length")
    with tempfile.TemporaryDirectory(prefix="acv-verify-") as directory:
        folder = Path(directory)
        key, data, sig = folder / "key.pem", folder / "evidence.json", folder / "signature"
        key.write_bytes(key_bytes)
        data.write_bytes(raw)
        sig.write_bytes(signature_bytes)
        check_key(key, public=True)
        openssl("pkeyutl", "-verify", "-pubin", "-rawin", "-inkey", key,
                "-in", data, "-sigfile", sig)
    return digest


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="acv attest", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    signer = sub.add_parser("sign")
    signer.add_argument("--evidence", required=True)
    signer.add_argument("--private-key", required=True)
    signer.add_argument("--output", required=True)
    verifier = sub.add_parser("verify")
    verifier.add_argument("--evidence", required=True)
    verifier.add_argument("--signature", required=True)
    verifier.add_argument("--public-key", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "sign":
            digest = sign(args.evidence, args.private_key, args.output)
        else:
            digest = verify_signature(args.evidence, args.signature, args.public_key)
        print(digest)
        return 0
    except (VerificationError, OSError, ValueError) as exc:
        print(f"acv attest: {exc}", file=sys.stderr)
        return 3
