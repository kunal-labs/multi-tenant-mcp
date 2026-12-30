"""Experiment 03: Revocation and entitlement churn simulator.

Scenario (Acme Ops Assist):
Northwind has a 100-engineer `oncall-eng` group sharing 50 cached incident
summaries. At t=0s, one engineer (Alice) rotates off `oncall-eng`.

Compares four revocation strategies over a 120-second timeline:
  A. ttl_only_60s              — cached entries live until 60s expiry.
  B. short_lease_cap_10s       — short-lived capability tokens renewed every 10s.
  C. epoch_key_rotation        — group key epoch increments immediately at t=0s.
  D. live_authz_check_on_read  — live AuthZ check on every read.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _simulate_strategy(
    name: str,
    group_size: int,
    cached_items: int,
    revoke_at_s: int,
    horizon_s: int,
    ttl_s: int,
    epoch_rotate: bool,
    live_authz_on_read: bool,
    cap_ttl_s: int,
) -> Dict[str, Any]:
    # Alice checks every 1 second; remaining 99 engineers read one item per second each.
    stale_reads_by_alice = 0
    last_stale_second = -1
    cold_misses_after_revoke = 0
    per_read_authz_rpcs = 0
    refresh_rpcs = 0
    active_keys = 1

    # State per cached item: (written_at, epoch)
    item_epoch = 1
    current_epoch = 1
    # Token issued just before revocation
    token_expires_at = revoke_at_s + cap_ttl_s

    if not live_authz_on_read and not epoch_rotate:
        # Periodic token/lease renewals for active members across the horizon.
        refresh_rpcs = group_size * (horizon_s // cap_ttl_s)
    elif epoch_rotate:
        # Remaining valid members fetch the rotated epoch DEK once from KMS/AuthZ.
        refresh_rpcs = group_size - 1

    for t in range(revoke_at_s, horizon_s):
        alice_is_member = False
        if epoch_rotate and t == revoke_at_s:
            current_epoch += 1
            active_keys += 1

        # Alice attempts to read a cached item.
        if live_authz_on_read:
            per_read_authz_rpcs += 1
            alice_allowed = alice_is_member
        elif epoch_rotate:
            # Alice cannot fetch the rotated epoch DEK from KMS after revocation,
            # so even after other engineers re-populate items under the new epoch,
            # Alice fails decryption immediately (0s stale window).
            alice_allowed = alice_is_member and (item_epoch == current_epoch)
        else:
            # Pure TTL cache trusts whatever token/entry hasn't expired.
            alice_allowed = (t < revoke_at_s + ttl_s) and (t < token_expires_at)

        if alice_allowed:
            stale_reads_by_alice += 1
            last_stale_second = t - revoke_at_s

        # Other 99 valid engineers read cached entries.
        if t == revoke_at_s and epoch_rotate:
            # Every cached item under the old epoch becomes a cold miss at once.
            cold_misses_after_revoke += cached_items
            item_epoch = current_epoch
        if live_authz_on_read:
            # 1 AuthZ check per active user read in this simplified 1 req/s/user step.
            per_read_authz_rpcs += (group_size - 1)

    return {
        "strategy": name,
        "stale_read_window_s": 0 if last_stale_second < 0 else last_stale_second + 1,
        "stale_reads_by_revoked_user": stale_reads_by_alice,
        "cold_miss_storm_items": cold_misses_after_revoke,
        "per_read_authz_rpcs": per_read_authz_rpcs,
        "token_or_key_refresh_rpcs": refresh_rpcs,
        "total_authz_rpcs": per_read_authz_rpcs + refresh_rpcs,
        "group_key_versions_created": active_keys,
    }


def run_experiment() -> Dict[str, Any]:
    group_size = 100
    cached_items = 50
    revoke_at = 0
    horizon = 120

    strategies: List[Dict[str, Any]] = [
        _simulate_strategy(
            name="ttl_only_60s",
            group_size=group_size,
            cached_items=cached_items,
            revoke_at_s=revoke_at,
            horizon_s=horizon,
            ttl_s=60,
            epoch_rotate=False,
            live_authz_on_read=False,
            cap_ttl_s=60,
        ),
        _simulate_strategy(
            name="short_lease_cap_10s",
            group_size=group_size,
            cached_items=cached_items,
            revoke_at_s=revoke_at,
            horizon_s=horizon,
            ttl_s=60,
            epoch_rotate=False,
            live_authz_on_read=False,
            cap_ttl_s=10,
        ),
        _simulate_strategy(
            name="epoch_key_rotation",
            group_size=group_size,
            cached_items=cached_items,
            revoke_at_s=revoke_at,
            horizon_s=horizon,
            ttl_s=60,
            epoch_rotate=True,
            live_authz_on_read=False,
            cap_ttl_s=10,
        ),
        _simulate_strategy(
            name="live_authz_check_on_read",
            group_size=group_size,
            cached_items=cached_items,
            revoke_at_s=revoke_at,
            horizon_s=horizon,
            ttl_s=60,
            epoch_rotate=False,
            live_authz_on_read=True,
            cap_ttl_s=10,
        ),
    ]

    # Key-space comparison for 12 independent org groups.
    num_groups = 12
    key_space = {
        "groups": num_groups,
        "exact_entitlement_set_worst_case": 2 ** num_groups,
        "per_group_epoch_keys": num_groups,
    }

    return {
        "experiment": "03_revocation_churn",
        "scenario": {
            "group_size": group_size,
            "cached_items": cached_items,
            "horizon_s": horizon,
        },
        "strategies": strategies,
        "key_space_growth": key_space,
    }


def main() -> None:
    res = run_experiment()
    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "03_revocation_churn.json").write_text(json.dumps(res, indent=2), encoding="utf-8")

    print("[Experiment 03] Revocation & Entitlement Churn (100-user group, 50 cached items)")
    for s in res["strategies"]:
        print(
            f"  - {s['strategy']:25s} | stale_window={s['stale_read_window_s']:2d}s"
            f" | cold_misses={s['cold_miss_storm_items']:2d}"
            f" | per_read={s['per_read_authz_rpcs']:5d} | refresh={s['token_or_key_refresh_rpcs']:4d}"
        )
    ks = res["key_space_growth"]
    print(
        f"  Key space for {ks['groups']} groups: "
        f"exact-set worst case = {ks['exact_entitlement_set_worst_case']} vs per-group epoch = {ks['per_group_epoch_keys']}"
    )


if __name__ == "__main__":
    main()
