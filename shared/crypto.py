"""Production-grade cryptographic primitives used across the experiments.

Uses HKDF-SHA256 for scope-derived DEKs, AES-256-GCM with AAD for untrusted
cache isolation, HMAC-SHA256 for blind cache keys, and Ed25519 for signed
MCP control-plane manifests.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from typing import Any, Dict

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from shared.context import Scope, SecurityContext, TaintLevel


def derive_scope_key(master_key: bytes, scope_key: str, epoch: int = 1) -> bytes:
    """Derive a 256-bit data encryption key (DEK) bound to a scope and epoch."""
    info = f"mt-mcp:dek:v1:{scope_key}:epoch:{epoch}".encode("utf-8")
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"multi-tenant-mcp-salt-v1",
        info=info,
    )
    return hkdf.derive(master_key)


def blind_cache_key(
    hmac_key: bytes,
    ctx: SecurityContext,
    scope: Scope,
    tool_version: str,
    args: Dict[str, Any],
) -> str:
    """Compute a blind, composite cache key that never embeds raw user queries."""
    canonical_args = json.dumps(args, sort_keys=True, separators=(",", ":"))
    parts = [ctx.scope_key(scope)]
    if scope in (Scope.ENTITLEMENT_SET, Scope.PRINCIPAL, Scope.SESSION):
        parts.append(ctx.entitlement_hash)
    parts.extend(
        [
            tool_version,
            hashlib.sha256(canonical_args.encode("utf-8")).hexdigest(),
        ]
    )
    material = "|".join(parts)
    return hmac.new(hmac_key, material.encode("utf-8"), hashlib.sha256).hexdigest()


def build_aad(
    ctx: SecurityContext,
    scope: Scope,
    tool_version: str,
    taint: TaintLevel,
    epoch: int = 1,
) -> bytes:
    """Associated Authenticated Data bound into AES-GCM ciphertext."""
    payload: Dict[str, Any] = {
        "scope": scope.value,
        "scope_key": ctx.scope_key(scope),
        "tool_version": tool_version,
        "taint": taint.value,
        "epoch": epoch,
    }
    if scope is not Scope.GLOBAL_IMMUTABLE:
        payload["tenant_id"] = ctx.tenant_id
    if scope in (Scope.ENTITLEMENT_SET, Scope.PRINCIPAL, Scope.SESSION):
        payload["entitlement_hash"] = ctx.entitlement_hash
    if scope in (Scope.PRINCIPAL, Scope.SESSION):
        payload["principal_id"] = ctx.principal_id
    if scope is Scope.SESSION:
        payload["session_id"] = ctx.session_id
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class EncryptedEnvelope:
    nonce: bytes
    ciphertext: bytes
    epoch: int = 1


def encrypt_for_scope(
    master_key: bytes,
    ctx: SecurityContext,
    scope: Scope,
    tool_version: str,
    taint: TaintLevel,
    plaintext: bytes,
    epoch: int = 1,
) -> EncryptedEnvelope:
    dek = derive_scope_key(master_key, ctx.scope_key(scope), epoch=epoch)
    aad = build_aad(ctx, scope, tool_version, taint, epoch=epoch)
    nonce = os.urandom(12)
    ciphertext = AESGCM(dek).encrypt(nonce, plaintext, aad)
    return EncryptedEnvelope(nonce=nonce, ciphertext=ciphertext, epoch=epoch)


def decrypt_for_scope(
    master_key: bytes,
    ctx: SecurityContext,
    scope: Scope,
    tool_version: str,
    taint: TaintLevel,
    envelope: EncryptedEnvelope,
    expected_epoch: int = 1,
) -> bytes:
    # Always derive the DEK and AAD from caller-verified expected_epoch,
    # never from the untrusted cache envelope's epoch field.
    dek = derive_scope_key(master_key, ctx.scope_key(scope), epoch=expected_epoch)
    aad = build_aad(ctx, scope, tool_version, taint, epoch=expected_epoch)
    return AESGCM(dek).decrypt(envelope.nonce, envelope.ciphertext, aad)


def generate_ed25519_keypair() -> tuple[Ed25519PrivateKey, Ed25519PublicKey]:
    private = Ed25519PrivateKey.generate()
    return private, private.public_key()


def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_manifest(private_key: Ed25519PrivateKey, manifest: Dict[str, Any]) -> Dict[str, Any]:
    body = canonical_json_bytes(manifest)
    digest = hashlib.sha256(body).hexdigest()
    signature = private_key.sign(body)
    return {
        "manifest": manifest,
        "sha256": digest,
        "signature_hex": signature.hex(),
    }


def verify_manifest(public_key: Ed25519PublicKey, signed_bundle: Dict[str, Any]) -> bool:
    manifest = signed_bundle.get("manifest")
    digest = signed_bundle.get("sha256")
    sig_hex = signed_bundle.get("signature_hex")
    if not isinstance(manifest, dict) or not isinstance(digest, str) or not isinstance(sig_hex, str):
        return False
    body = canonical_json_bytes(manifest)
    if hashlib.sha256(body).hexdigest() != digest:
        return False
    try:
        public_key.verify(bytes.fromhex(sig_hex), body)
        return True
    except Exception:
        return False


def public_key_pem(public_key: Ed25519PublicKey) -> bytes:
    return public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
