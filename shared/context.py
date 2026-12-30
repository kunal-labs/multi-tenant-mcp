"""Security context, scopes, taint levels, and short-lease capability tokens."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
import hmac
import json
import time
from typing import Tuple


class Scope(str, Enum):
    GLOBAL_IMMUTABLE = "global_immutable"
    TENANT = "tenant"
    ENTITLEMENT_SET = "entitlement_set"
    PRINCIPAL = "principal"
    SESSION = "session"


class TaintLevel(str, Enum):
    TRUSTED_STATIC = "trusted_static"
    VERIFIED_SNAPSHOT = "verified_snapshot"
    TAINTED_USER = "tainted_user"
    TAINTED_TOOL_OUTPUT = "tainted_tool_output"


@dataclass(frozen=True)
class SecurityContext:
    """Immutable, out-of-band identity injected by the auth layer (never the LLM)."""

    tenant_id: str
    principal_id: str
    entitlements: Tuple[str, ...]
    session_id: str

    @property
    def entitlement_hash(self) -> str:
        canonical = ",".join(sorted(set(self.entitlements)))
        return hashlib.sha256(f"{self.tenant_id}:{canonical}".encode("utf-8")).hexdigest()[:16]

    def scope_key(self, scope: Scope) -> str:
        if scope is Scope.GLOBAL_IMMUTABLE:
            return "global_immutable"
        if scope is Scope.TENANT:
            return f"tenant:{self.tenant_id}"
        if scope is Scope.ENTITLEMENT_SET:
            return f"ent:{self.tenant_id}:{self.entitlement_hash}"
        if scope is Scope.PRINCIPAL:
            return f"principal:{self.tenant_id}:{self.principal_id}"
        if scope is Scope.SESSION:
            return f"session:{self.tenant_id}:{self.principal_id}:{self.session_id}"
        raise ValueError(f"Unsupported scope: {scope}")


@dataclass(frozen=True)
class CapabilityToken:
    """Sender-constrained, short-lease capability token scoped to one tool audience."""

    tenant_id: str
    principal_id: str
    entitlements: Tuple[str, ...]
    session_id: str
    audience: str
    issued_at: float
    expires_at: float
    signature: str

    def is_expired(self, now: float | None = None) -> bool:
        return (time.time() if now is None else now) >= self.expires_at

    def canonical_payload(self) -> bytes:
        data = {
            "tenant_id": self.tenant_id,
            "principal_id": self.principal_id,
            "entitlements": sorted(set(self.entitlements)),
            "session_id": self.session_id,
            "audience": self.audience,
            "issued_at": round(self.issued_at, 6),
            "expires_at": round(self.expires_at, 6),
        }
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")


def mint_capability(
    signing_key: bytes,
    ctx: SecurityContext,
    audience: str,
    ttl_seconds: float = 30.0,
    now: float | None = None,
) -> CapabilityToken:
    issued = time.time() if now is None else now
    token = CapabilityToken(
        tenant_id=ctx.tenant_id,
        principal_id=ctx.principal_id,
        entitlements=tuple(sorted(set(ctx.entitlements))),
        session_id=ctx.session_id,
        audience=audience,
        issued_at=issued,
        expires_at=issued + ttl_seconds,
        signature="",
    )
    sig = hmac.new(signing_key, token.canonical_payload(), hashlib.sha256).hexdigest()
    return CapabilityToken(
        tenant_id=token.tenant_id,
        principal_id=token.principal_id,
        entitlements=token.entitlements,
        session_id=token.session_id,
        audience=token.audience,
        issued_at=token.issued_at,
        expires_at=token.expires_at,
        signature=sig,
    )


def verify_capability(
    signing_key: bytes,
    token: CapabilityToken,
    expected_audience: str,
    now: float | None = None,
) -> SecurityContext:
    if token.audience != expected_audience:
        raise PermissionError(f"Audience mismatch: {token.audience!r} != {expected_audience!r}")
    if token.is_expired(now=now):
        raise PermissionError("Capability token expired")
    expected_sig = hmac.new(signing_key, token.canonical_payload(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, token.signature):
        raise PermissionError("Invalid capability token signature")
    return SecurityContext(
        tenant_id=token.tenant_id,
        principal_id=token.principal_id,
        entitlements=token.entitlements,
        session_id=token.session_id,
    )
