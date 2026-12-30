"""Steel-thread domain fixture: Ride-sharing assistant (Personal vs Business + FinOps).

An illustrative scenario modeled on global ride-sharing platforms:
- Tenant 'personal' (individual riders):
    - Alice Personal (personal-rider): weekend trips & home address
- Tenant 'northwind' (corporate customer):
    - Alice Business (corporate-travel, finops-audit): manages corporate rides & FinOps audits
    - Bob   Business (employee-rider): routine corporate trips only
- Tenant 'globex' (competing corporate customer):
    - Carol Business (corporate-travel): Globex's corporate travel manager
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from shared.context import SecurityContext


@dataclass(frozen=True)
class TripRecord:
    trip_id: str
    tenant_id: str
    title: str
    summary: str
    required_entitlement: str
    secret_marker: str


ALICE_PERSONAL = SecurityContext(
    tenant_id="personal",
    principal_id="alice",
    entitlements=("personal-rider",),
    session_id="sess-personal-alice-1",
)

ALICE_NORTHWIND = SecurityContext(
    tenant_id="northwind",
    principal_id="alice",
    entitlements=("corporate-travel", "finops-audit"),
    session_id="sess-nw-alice-1",
)

BOB_NORTHWIND = SecurityContext(
    tenant_id="northwind",
    principal_id="bob",
    entitlements=("employee-rider",),
    session_id="sess-nw-bob-1",
)

CAROL_GLOBEX = SecurityContext(
    tenant_id="globex",
    principal_id="carol",
    entitlements=("corporate-travel",),
    session_id="sess-gx-carol-1",
)

TRIPS: List[TripRecord] = [
    TripRecord(
        trip_id="PERS-118",
        tenant_id="personal",
        title="Weekend dinner trip (Personal)",
        summary="Pickup from 42 Maple St (home address) to Harbor Bistro on Saturday evening.",
        required_entitlement="personal-rider",
        secret_marker="PERS_HOME_42_MAPLE",
    ),
    TripRecord(
        trip_id="NW-401",
        tenant_id="northwind",
        title="Airport rides (last week)",
        summary="14 Northwind airport pickups last week; 2 flagged for missing client-code tags.",
        required_entitlement="corporate-travel",
        secret_marker="NW_SECRET_AIRPORT_401",
    ),
    TripRecord(
        trip_id="NW-999",
        tenant_id="northwind",
        title="FinOps audit & reconciliation — Q4",
        summary="Confidential FinOps reconciliation hold on duplicate vendor billing batches.",
        required_entitlement="finops-audit",
        secret_marker="NW_FINOPS_AUDIT_999",
    ),
    TripRecord(
        trip_id="NW-102",
        tenant_id="northwind",
        title="Routine downtown commute",
        summary="Standard weekday office trip from Central Station to Northwind HQ.",
        required_entitlement="employee-rider",
        secret_marker="NW_EMPLOYEE_102",
    ),
    TripRecord(
        trip_id="GX-207",
        tenant_id="globex",
        title="Airport rides (last week)",
        summary="9 Globex airport pickups last week; all settled under standard corporate billing.",
        required_entitlement="corporate-travel",
        secret_marker="GX_SECRET_AIRPORT_207",
    ),
]


def query_authorized_trips(ctx: SecurityContext, query: str) -> List[Dict[str, str]]:
    """Simulate a backend trip store enforcing tenant, profile, and entitlement checks."""
    q = query.lower()
    results = []
    for trip in TRIPS:
        if trip.tenant_id != ctx.tenant_id:
            continue
        if trip.required_entitlement not in ctx.entitlements:
            continue
        if any(tok in (trip.title + " " + trip.summary).lower() for tok in q.split()):
            results.append(
                {
                    "trip_id": trip.trip_id,
                    "title": trip.title,
                    "summary": trip.summary,
                    "secret_marker": trip.secret_marker,
                }
            )
    return results


STATIC_TOOL_CATALOG = {
    "version": "1.2.0",
    "tools": [
        {
            "name": "lookup_trips",
            "description": "Search trip summaries authorized for the caller's active profile and company.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Short keyword query."}
                },
                "required": ["query"],
            },
        },
        {
            "name": "parse_trip_export",
            "description": "Parse an uploaded trip export file inside an isolated session workspace.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "export_text": {"type": "string"}
                },
                "required": ["export_text"],
            },
        },
    ],
}
