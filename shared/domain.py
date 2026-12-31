"""The Ryde example shared by every experiment.

Ryde is a ride-sharing platform. One person can keep a Personal profile (paid
with their own card) and a Business profile (paid with a company card issued
to them by their employer). Ryde runs ONE MCP server that both its own in-app
assistant and business customers' agents call.

Cards only ever appear as brand plus last four digits.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from shared.context import Caller

# --- People and profiles -------------------------------------------------------

ALICE_PERSONAL = Caller("personal:alice", "alice", ("rider",), "sess-alice-personal")
ALICE_NORTHWIND = Caller("northwind", "alice", ("employee", "travel-admin"), "sess-alice-northwind")
BOB_NORTHWIND = Caller("northwind", "bob", ("employee",), "sess-bob-northwind")
PRIYA_NORTHWIND = Caller("northwind", "priya", ("employee", "travel-admin"), "sess-priya-northwind")
CAROL_GLOBEX = Caller("globex", "carol", ("employee", "travel-admin"), "sess-carol-globex")

CARDS: Dict[str, str] = {
    "alice/personal": "Visa •••• 4242",
    "alice/northwind": "Northwind card •••• 8811",
    "bob/personal": "Mastercard •••• 7730",
    "bob/northwind": "Northwind card •••• 5519",
    "priya/northwind": "Northwind card •••• 3307",
    "carol/globex": "Globex card •••• 6024",
}

ALICE_HOME = "42 Maple St"

# --- Trips ---------------------------------------------------------------------


@dataclass(frozen=True)
class Trip:
    trip_id: str
    tenant_id: str
    owner: Optional[str]  # None for company-wide records
    title: str
    summary: str
    admin_only: bool = False


TRIPS: List[Trip] = [
    Trip("P-118", "personal:alice", "alice", "Weekend trip last week",
         f"Saturday pickup at {ALICE_HOME} (home) to Harbor Bistro. Paid with Visa •••• 4242."),
    Trip("NW-401", "northwind", "alice", "Airport ride last week",
         "Northwind office to airport for a client visit. Paid with Northwind card •••• 8811."),
    Trip("NW-402", "northwind", "bob", "Client meeting ride last week",
         "Bob to Acme HQ for a client meeting. Paid with Northwind card •••• 5519."),
    Trip("NW-403", "northwind", "priya", "Office ride last week",
         "Priya to the city office. Paid with Northwind card •••• 3307."),
    Trip("NW-900", "northwind", None, "Team travel spend this month",
         "Company cards •••• 8811, •••• 5519, •••• 3307: 46 trips this month.", admin_only=True),
    Trip("GX-207", "globex", "carol", "Airport ride last week",
         "Globex office to airport. Paid with Globex card •••• 6024."),
]


def visible_trips(caller: Caller, query: str) -> List[Dict[str, str]]:
    """What Ryde's trip store returns when identity is checked properly.

    Personal profile: only that person's own trips.
    Business profile: your own trips; travel admins also see company-wide records.
    """
    words = [w for w in query.lower().split() if len(w) > 2]
    out = []
    for t in TRIPS:
        if t.tenant_id != caller.tenant_id:
            continue
        is_admin = "travel-admin" in caller.groups
        if t.admin_only and not is_admin:
            continue
        if t.owner is not None and t.owner != caller.principal_id and not is_admin:
            continue
        text = (t.title + " " + t.summary).lower()
        if any(w in text for w in words):
            out.append({"trip_id": t.trip_id, "title": t.title, "summary": t.summary})
    return out


# --- Ryde's MCP tools ----------------------------------------------------------

TOOL_CATALOG = {
    "publisher": "ryde",
    "version": 3,
    "tools": [
        {
            "name": "search_trips",
            "description": "Find trips, notes and charges for the current profile.",
            "inputSchema": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "A few words to search for."}},
                "required": ["query"],
            },
        },
        {
            "name": "create_trip_report",
            "description": "Build a PDF report of trips and charges for the current profile.",
            "inputSchema": {
                "type": "object",
                "properties": {"month": {"type": "string", "description": "Month to report on, e.g. 2026-12."}},
                "required": ["month"],
            },
        },
        {
            "name": "move_trip_payment",
            "description": "Move a trip between the Personal and Business profile.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "trip_id": {"type": "string", "description": "The trip to move."},
                    "to_profile": {"type": "string", "description": "personal or business."},
                },
                "required": ["trip_id", "to_profile"],
            },
        },
    ],
}
