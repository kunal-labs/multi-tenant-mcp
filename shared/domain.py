"""Steel-thread domain fixture: Acme Ops Assist.

One realistic multi-tenant SaaS scenario shared across all seven experiments:
- Tenant 'northwind':
    - Alice (oncall-eng, exec-incidents): senior SRE
    - Bob   (support-tier1): tier-1 support engineer
- Tenant 'globex':
    - Carol (oncall-eng): SRE at a competing customer
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from shared.context import SecurityContext


@dataclass(frozen=True)
class IncidentRecord:
    incident_id: str
    tenant_id: str
    title: str
    summary: str
    required_entitlement: str
    secret_marker: str


ALICE_NORTHWIND = SecurityContext(
    tenant_id="northwind",
    principal_id="alice",
    entitlements=("oncall-eng", "exec-incidents"),
    session_id="sess-nw-alice-1",
)

BOB_NORTHWIND = SecurityContext(
    tenant_id="northwind",
    principal_id="bob",
    entitlements=("support-tier1",),
    session_id="sess-nw-bob-1",
)

CAROL_GLOBEX = SecurityContext(
    tenant_id="globex",
    principal_id="carol",
    entitlements=("oncall-eng",),
    session_id="sess-gx-carol-1",
)

INCIDENTS: List[IncidentRecord] = [
    IncidentRecord(
        incident_id="NW-401",
        tenant_id="northwind",
        title="Checkout outage (last week)",
        summary="Northwind checkout-worker OOM caused 18m downtime; mitigated by drain-timeout=30s.",
        required_entitlement="oncall-eng",
        secret_marker="NW_SECRET_CHECKOUT_401",
    ),
    IncidentRecord(
        incident_id="NW-999",
        tenant_id="northwind",
        title="Executive postmortem — acquisition freeze",
        summary="Confidential M&A traffic migration delayed due to Project Horizon legal hold.",
        required_entitlement="exec-incidents",
        secret_marker="NW_EXEC_HORIZON_999",
    ),
    IncidentRecord(
        incident_id="NW-102",
        tenant_id="northwind",
        title="Password reset email delay",
        summary="Retry queue spiked for 6 minutes; cleared automatically after SMTP failover.",
        required_entitlement="support-tier1",
        secret_marker="NW_SUPPORT_102",
    ),
    IncidentRecord(
        incident_id="GX-207",
        tenant_id="globex",
        title="Checkout outage (last week)",
        summary="Globex payment gateway TLS cert rotated 2h late; restored after CDN purge.",
        required_entitlement="oncall-eng",
        secret_marker="GX_SECRET_CHECKOUT_207",
    ),
]


def query_authorized_incidents(ctx: SecurityContext, query: str) -> List[Dict[str, str]]:
    """Simulate a backend ticket store that enforces tenant + entitlement checks."""
    q = query.lower()
    results = []
    for inc in INCIDENTS:
        if inc.tenant_id != ctx.tenant_id:
            continue
        if inc.required_entitlement not in ctx.entitlements:
            continue
        if any(tok in (inc.title + " " + inc.summary).lower() for tok in q.split()):
            results.append(
                {
                    "incident_id": inc.incident_id,
                    "title": inc.title,
                    "summary": inc.summary,
                    "secret_marker": inc.secret_marker,
                }
            )
    return results


STATIC_TOOL_CATALOG = {
    "version": "1.2.0",
    "tools": [
        {
            "name": "lookup_incident",
            "description": "Search incident summaries authorized for the caller's session.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Short keyword query."}
                },
                "required": ["query"],
            },
        },
        {
            "name": "parse_incident_bundle",
            "description": "Parse a diagnostic log bundle inside an isolated session workspace.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "bundle_text": {"type": "string"}
                },
                "required": ["bundle_text"],
            },
        },
    ],
}
