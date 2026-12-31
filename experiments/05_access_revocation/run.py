"""Layer 5: Access revocation (an arithmetic simulation, plus one small concrete check).

Story: in March Alice moves from travel admin to the sales team and Priya takes
over. At 10:00 Northwind removes Alice's admin role. How long can Alice still
read the team spend across everyone's company cards, and what does cutting her
off cost the rest of the team?

Concrete check: changing the group's cache key on its own is not enough. Alice's
pass is still valid, so a cache miss just fetches fresh data for her. Passes
therefore carry the version of each group's key they were issued under, and
Ryde's servers reject passes with an older version.

Simulation: 100 people share 50 cached admin-group answers for 120 seconds after
the removal, each making one request per second. Assumptions you can change:
- Servers learn a new key version after PUBLISH_DELAY_S seconds.
- Refills after a key change assume duplicate requests for the same entry are
  merged (one refill per entry).
- Normal pass renewals happen for everyone (Alice's renewals are refused but
  still count as calls); a key change adds one early renewal for each of the
  other 99 members on top.
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.story import heading, outcome, parse_mode, save

GROUP_SIZE = 100
CACHED_ENTRIES = 50
HORIZON_S = 120
PUBLISH_DELAY_S = 2


class TeamSpendServer:
    """Ryde's server answering 'team spend' for travel admins."""

    def __init__(self, check_pass_version: bool) -> None:
        self.check_pass_version = check_pass_version
        self.group_version = 1
        self.cache_version = 1

    def change_group_key(self) -> None:
        self.group_version += 1  # cached entries under version 1 can no longer be opened

    def team_spend(self, pass_groups: List[str], pass_version: int) -> str:
        if self.check_pass_version and pass_version < self.group_version:
            return "refused: pass is from an older key version, ask for a new one"
        if "travel-admin" not in pass_groups:
            return "refused: not a travel admin"
        if self.cache_version != self.group_version:
            self.cache_version = self.group_version  # cache miss: fetch fresh data
        return "team spend across cards •••• 8811, •••• 5519, •••• 3307"


def concrete_check() -> Dict[str, str]:
    """Alice still holds a valid admin pass issued under key version 1."""
    alice_pass = {"pass_groups": ["employee", "travel-admin"], "pass_version": 1}
    key_only = TeamSpendServer(check_pass_version=False)
    key_only.change_group_key()
    versioned = TeamSpendServer(check_pass_version=True)
    versioned.change_group_key()
    return {
        "key_change_only": key_only.team_spend(**alice_pass),
        "key_change_with_versioned_passes": versioned.team_spend(**alice_pass),
    }


def simulate(name: str, pass_ttl_s: int, key_change: bool, check_every_request: bool) -> Dict[str, Any]:
    if check_every_request:
        stale_s = 0
    elif key_change:
        stale_s = min(PUBLISH_DELAY_S, pass_ttl_s)  # passes with the old version are refused once published
    else:
        stale_s = pass_ttl_s  # worst case: her pass was issued just before removal

    permission_checks = GROUP_SIZE * HORIZON_S if check_every_request else 0
    pass_renewals = 0 if check_every_request else GROUP_SIZE * (HORIZON_S // pass_ttl_s)  # all 100 members
    early_renewals = (GROUP_SIZE - 1) if key_change else 0  # the other 99 renew once under the new version
    refills = CACHED_ENTRIES if key_change else 0

    return {
        "strategy": name,
        "alice_keeps_access_s": stale_s,
        "cache_refills": refills,
        "permission_checks": permission_checks,
        "pass_renewals": pass_renewals,
        "early_renewals": early_renewals,
        "total_extra_calls": permission_checks + pass_renewals + early_renewals,
    }


def run_experiment() -> Dict[str, Any]:
    strategies: List[Dict[str, Any]] = [
        simulate("passes last 60s", pass_ttl_s=60, key_change=False, check_every_request=False),
        simulate("passes last 10s", pass_ttl_s=10, key_change=False, check_every_request=False),
        simulate("passes last 10s + change the group key on removal", pass_ttl_s=10, key_change=True, check_every_request=False),
        simulate("check permissions on every request", pass_ttl_s=10, key_change=False, check_every_request=True),
    ]
    groups = 12
    return {
        "experiment": "05_access_revocation",
        "concrete_check": concrete_check(),
        "assumptions": {
            "group_size": GROUP_SIZE,
            "cached_entries": CACHED_ENTRIES,
            "horizon_s": HORIZON_S,
            "requests_per_person_per_s": 1,
            "publish_delay_s": PUBLISH_DELAY_S,
            "duplicate_refills_merged": True,
        },
        "strategies": strategies,
        "keys_needed": {"groups": groups, "one_key_per_group": groups, "one_key_per_combination": 2 ** groups},
    }


def main() -> None:
    mode = parse_mode(__doc__.splitlines()[0])
    res = run_experiment()
    save("05_access_revocation", res)
    a = res["assumptions"]
    c = res["concrete_check"]
    rows = res["strategies"]
    print("Layer 5: Taking back access that was already granted")
    if mode in ("naive", "both"):
        heading("Changing the group key on its own")
        outcome(not c["key_change_only"].startswith("refused"),
                f"Alice's still-valid pass after the key change: {c['key_change_only']}")
        print("  The old cache entry can't be opened, so Ryde fetches fresh data for her instead.")
        heading(f"Relying on pass expiry alone (simulated: {a['group_size']} people, {a['horizon_s']}s)")
        for s in rows[:2]:
            outcome(s["alice_keeps_access_s"] > 0,
                    f"{s['strategy']}: Alice keeps reading team spend for up to {s['alice_keeps_access_s']}s; "
                    f"{s['pass_renewals']} pass renewals")
    if mode in ("fixed", "both"):
        heading("Passes carry the group's key version")
        outcome(not c["key_change_with_versioned_passes"].startswith("refused"),
                f"Alice's old pass after the key change: {c['key_change_with_versioned_passes']}")
        heading(f"Cutting access off faster (simulated: {a['group_size']} people, {a['horizon_s']}s)")
        for s in rows[2:]:
            outcome(s["alice_keeps_access_s"] > PUBLISH_DELAY_S,
                    f"{s['strategy']}: Alice keeps access for {s['alice_keeps_access_s']}s; "
                    f"{s['cache_refills']} refills, {s['permission_checks']} permission checks, "
                    f"{s['pass_renewals']} pass renewals, {s['early_renewals']} early renewals")
        k = res["keys_needed"]
        print(f"\n  Keys for {k['groups']} groups: {k['one_key_per_group']} with one key per group, "
              f"up to {k['one_key_per_combination']} with one key per combination of groups.")


if __name__ == "__main__":
    main()
