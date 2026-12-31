"""Verified identity for the Ryde example: who is calling, in which profile, with which groups.

The identity always comes from Ryde's sign-in service, never from text the AI
assistant writes. Experiments receive it as a short-lived, signed pass.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import hmac
import json
import time
from typing import Tuple


@dataclass(frozen=True)
class Caller:
    """A verified caller: one person, in one profile, for one session."""

    tenant_id: str  # "personal:alice" for a Personal profile, or a company such as "northwind"
    principal_id: str  # the person, e.g. "alice"
    groups: Tuple[str, ...]  # e.g. ("employee", "travel-admin")
    session_id: str

    @property
    def profile(self) -> str:
        return "personal" if self.tenant_id.startswith("personal:") else "business"

    def owner_key(self) -> str:
        """Key scope for data that belongs to this person in this profile only."""
        return f"owner:{self.tenant_id}:{self.principal_id}"

    def group_key(self, group: str) -> str:
        """Key scope for data shared by one group inside one company."""
        if group not in self.groups:
            raise PermissionError(f"{self.principal_id} is not in group {group!r}")
        return f"group:{self.tenant_id}:{group}"

    def without_group(self, group: str) -> "Caller":
        return replace(self, groups=tuple(g for g in self.groups if g != group))


@dataclass(frozen=True)
class Pass:
    """Short-lived signed pass issued by the sign-in service for one tool."""

    tenant_id: str
    principal_id: str
    groups: Tuple[str, ...]
    session_id: str
    tool: str
    issued_at: float
    expires_at: float
    signature: str = ""

    def payload(self) -> bytes:
        data = {
            "tenant_id": self.tenant_id,
            "principal_id": self.principal_id,
            "groups": sorted(set(self.groups)),
            "session_id": self.session_id,
            "tool": self.tool,
            "issued_at": round(self.issued_at, 6),
            "expires_at": round(self.expires_at, 6),
        }
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")


def issue_pass(signing_key: bytes, caller: Caller, tool: str, ttl_seconds: float = 300.0, now: float | None = None) -> Pass:
    issued = time.time() if now is None else now
    unsigned = Pass(
        tenant_id=caller.tenant_id,
        principal_id=caller.principal_id,
        groups=tuple(sorted(set(caller.groups))),
        session_id=caller.session_id,
        tool=tool,
        issued_at=issued,
        expires_at=issued + ttl_seconds,
    )
    sig = hmac.new(signing_key, unsigned.payload(), hashlib.sha256).hexdigest()
    return replace(unsigned, signature=sig)


def verify_pass(signing_key: bytes, p: Pass, tool: str, now: float | None = None) -> Caller:
    if p.tool != tool:
        raise PermissionError(f"Pass is for {p.tool!r}, not {tool!r}")
    if (time.time() if now is None else now) >= p.expires_at:
        raise PermissionError("Pass has expired")
    expected = hmac.new(signing_key, p.payload(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, p.signature):
        raise PermissionError("Pass signature is invalid")
    return Caller(p.tenant_id, p.principal_id, p.groups, p.session_id)
