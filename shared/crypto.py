"""Cryptographic helpers used by the experiments.

- HKDF-SHA256 derives one key per scope (a person's profile, or a group) and key version.
- AES-256-GCM locks each cache entry; the entry's owner "stamp" is sealed in as
  associated data, so changing the stamp or using the wrong key fails to open it.
- HMAC-SHA256 builds blind cache keys, so the cache never stores readable questions.
- Ed25519 signs tool catalogs.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from typing import Any, Dict, Iterable

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def derive_key(master_key: bytes, scope: str, version: int) -> bytes:
    """One 256-bit key per scope and key version."""
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"ryde-mcp-cache-v1",
        info=f"{scope}|v{version}".encode("utf-8"),
    ).derive(master_key)


def blind_key(hmac_key: bytes, parts: Iterable[str]) -> str:
    """Cache key built from verified identity parts and hashed."""
    return hmac.new(hmac_key, "|".join(parts).encode("utf-8"), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class LockedEntry:
    nonce: bytes
    ciphertext: bytes
    stamp: Dict[str, Any]  # stored next to the entry; an attacker can change it, but then it won't open


def lock(master_key: bytes, scope: str, version: int, stamp: Dict[str, Any], plaintext: bytes) -> LockedEntry:
    nonce = os.urandom(12)
    sealed = dict(stamp, scope=scope, key_version=version)
    ct = AESGCM(derive_key(master_key, scope, version)).encrypt(nonce, plaintext, canonical_json(sealed))
    return LockedEntry(nonce=nonce, ciphertext=ct, stamp=sealed)


def unlock(master_key: bytes, scope: str, version: int, expected_stamp: Dict[str, Any], entry: LockedEntry) -> bytes:
    """Open an entry using the CALLER's scope, key version and expected stamp.

    Never trusts the stamp or key version the cache returns. Raises
    cryptography.exceptions.InvalidTag on any mismatch.
    """
    sealed = dict(expected_stamp, scope=scope, key_version=version)
    return AESGCM(derive_key(master_key, scope, version)).decrypt(entry.nonce, entry.ciphertext, canonical_json(sealed))


def new_signing_key() -> tuple[Ed25519PrivateKey, Ed25519PublicKey]:
    private = Ed25519PrivateKey.generate()
    return private, private.public_key()


def sign_catalog(private_key: Ed25519PrivateKey, catalog: Dict[str, Any]) -> Dict[str, Any]:
    body = canonical_json(catalog)
    return {"catalog": catalog, "sha256": hashlib.sha256(body).hexdigest(), "signature": private_key.sign(body).hex()}


def signature_valid(public_key: Ed25519PublicKey, bundle: Dict[str, Any]) -> bool:
    catalog, digest, sig = bundle.get("catalog"), bundle.get("sha256"), bundle.get("signature")
    if not isinstance(catalog, dict) or not isinstance(digest, str) or not isinstance(sig, str):
        return False
    body = canonical_json(catalog)
    if hashlib.sha256(body).hexdigest() != digest:
        return False
    try:
        public_key.verify(bytes.fromhex(sig), body)
        return True
    except Exception:
        return False
