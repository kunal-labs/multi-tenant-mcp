"""Experiment 02: Locked-down cache isolation with AES-256-GCM + AAD.

Even if Redis / the cache layer itself has a key-collision bug or an attacker
swaps ciphertext between keys, HKDF-derived scope DEKs + AEAD Associated Data
(tenant_id, entitlement_hash, tool_version, taint, expected_epoch) guarantee
decryption fails closed.

Also benchmarks plaintext vs AES-256-GCM+AAD latency across 1,000 iterations.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import statistics
import sys
import time
from typing import Any, Dict, List

from cryptography.exceptions import InvalidTag

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.context import Scope, TaintLevel
from shared.crypto import EncryptedEnvelope, blind_cache_key, decrypt_for_scope, encrypt_for_scope
from shared.domain import ALICE_NORTHWIND, ALICE_PERSONAL, BOB_NORTHWIND, CAROL_GLOBEX


class AdversarialCache:
    """An untrusted cache that supports injecting swaps and stale replays."""

    def __init__(self) -> None:
        self._store: Dict[str, EncryptedEnvelope] = {}

    def put(self, key: str, value: EncryptedEnvelope) -> None:
        self._store[key] = value

    def get(self, key: str) -> EncryptedEnvelope | None:
        return self._store.get(key)

    def swap(self, source_key: str, target_key: str) -> None:
        self._store[target_key] = self._store[source_key]


def _percentile_us(samples_ns: List[int], pct: float) -> float:
    ordered = sorted(samples_ns)
    idx = min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[idx] / 1_000.0, 2)


def run_experiment(iterations: int = 1000) -> Dict[str, Any]:
    master_key = os.urandom(32)
    hmac_key = os.urandom(32)
    cache = AdversarialCache()

    alice_biz_key = blind_cache_key(hmac_key, ALICE_NORTHWIND, Scope.ENTITLEMENT_SET, "1.2.0", {"query": "airport"})
    alice_personal_key = blind_cache_key(hmac_key, ALICE_PERSONAL, Scope.ENTITLEMENT_SET, "1.2.0", {"query": "airport"})
    carol_key = blind_cache_key(hmac_key, CAROL_GLOBEX, Scope.ENTITLEMENT_SET, "1.2.0", {"query": "airport"})
    bob_key = blind_cache_key(hmac_key, BOB_NORTHWIND, Scope.ENTITLEMENT_SET, "1.2.0", {"query": "airport"})
    alice_v1_key = blind_cache_key(hmac_key, ALICE_NORTHWIND, Scope.ENTITLEMENT_SET, "1.0.0", {"query": "airport"})

    payload = json.dumps(
        {
            "trip_id": "NW-401",
            "summary": "14 Northwind airport pickups last week; 2 flagged for missing client-code tags.",
            "secret_marker": "NW_SECRET_AIRPORT_401",
        }
    ).encode("utf-8")

    # Alice (Business) stores legitimate v1.2.0 ciphertext under her blind key.
    alice_env = encrypt_for_scope(
        master_key, ALICE_NORTHWIND, Scope.ENTITLEMENT_SET, "1.2.0", TaintLevel.TAINTED_TOOL_OUTPUT, payload
    )
    cache.put(alice_biz_key, alice_env)

    # Sanity check: Alice Business can decrypt her own entry.
    alice_ok = (
        decrypt_for_scope(
            master_key, ALICE_NORTHWIND, Scope.ENTITLEMENT_SET, "1.2.0", TaintLevel.TAINTED_TOOL_OUTPUT, cache.get(alice_biz_key)
        )
        == payload
    )

    attacks: Dict[str, bool] = {}

    # Attack 1: Untrusted cache swaps Northwind ciphertext into Globex lookup key.
    cache.swap(alice_biz_key, carol_key)
    try:
        decrypt_for_scope(
            master_key, CAROL_GLOBEX, Scope.ENTITLEMENT_SET, "1.2.0", TaintLevel.TAINTED_TOOL_OUTPUT, cache.get(carol_key)
        )
        attacks["cross_tenant_swap_rejected"] = False
    except InvalidTag:
        attacks["cross_tenant_swap_rejected"] = True

    # Attack 2: Untrusted cache swaps Alice (corporate-travel + finops-audit) into Bob (employee-rider).
    cache.swap(alice_biz_key, bob_key)
    try:
        decrypt_for_scope(
            master_key, BOB_NORTHWIND, Scope.ENTITLEMENT_SET, "1.2.0", TaintLevel.TAINTED_TOOL_OUTPUT, cache.get(bob_key)
        )
        attacks["intra_tenant_rbac_swap_rejected"] = False
    except InvalidTag:
        attacks["intra_tenant_rbac_swap_rejected"] = True

    # Attack 3: Untrusted cache swaps Alice's Business ciphertext into her Personal profile key.
    cache.swap(alice_biz_key, alice_personal_key)
    try:
        decrypt_for_scope(
            master_key, ALICE_PERSONAL, Scope.ENTITLEMENT_SET, "1.2.0", TaintLevel.TAINTED_TOOL_OUTPUT, cache.get(alice_personal_key)
        )
        attacks["business_to_personal_swap_rejected"] = False
    except InvalidTag:
        attacks["business_to_personal_swap_rejected"] = True

    # Attack 4: Replay an old tool_version=1.0.0 entry when caller expects 1.2.0.
    old_env = encrypt_for_scope(
        master_key, ALICE_NORTHWIND, Scope.ENTITLEMENT_SET, "1.0.0", TaintLevel.TAINTED_TOOL_OUTPUT, payload
    )
    cache.put(alice_v1_key, old_env)
    try:
        decrypt_for_scope(
            master_key, ALICE_NORTHWIND, Scope.ENTITLEMENT_SET, "1.2.0", TaintLevel.TAINTED_TOOL_OUTPUT, cache.get(alice_v1_key)
        )
        attacks["stale_tool_version_replay_rejected"] = False
    except InvalidTag:
        attacks["stale_tool_version_replay_rejected"] = True

    # Attack 5: Attempt to relabel TAINTED_TOOL_OUTPUT ciphertext as TRUSTED_STATIC.
    try:
        decrypt_for_scope(
            master_key, ALICE_NORTHWIND, Scope.ENTITLEMENT_SET, "1.2.0", TaintLevel.TRUSTED_STATIC, alice_env
        )
        attacks["taint_downgrade_tamper_rejected"] = False
    except InvalidTag:
        attacks["taint_downgrade_tamper_rejected"] = True

    # Attack 6: Stale epoch replay — cache serves epoch=1 envelope after rotation to expected_epoch=2.
    try:
        decrypt_for_scope(
            master_key,
            ALICE_NORTHWIND,
            Scope.ENTITLEMENT_SET,
            "1.2.0",
            TaintLevel.TAINTED_TOOL_OUTPUT,
            alice_env,
            expected_epoch=2,
        )
        attacks["stale_epoch_replay_rejected"] = False
    except InvalidTag:
        attacks["stale_epoch_replay_rejected"] = True

    # --- Latency benchmark (plaintext dict lookup vs blind key + HKDF + AES-GCM decrypt) ---
    plain_cache: Dict[str, bytes] = {"airport": payload}
    plain_ns: List[int] = []
    enc_ns: List[int] = []

    for _ in range(iterations):
        t0 = time.perf_counter_ns()
        _ = plain_cache["airport"]
        plain_ns.append(time.perf_counter_ns() - t0)

        t1 = time.perf_counter_ns()
        k = blind_cache_key(hmac_key, ALICE_NORTHWIND, Scope.ENTITLEMENT_SET, "1.2.0", {"query": "airport"})
        env = cache.get(k)
        assert env is not None
        _ = decrypt_for_scope(
            master_key, ALICE_NORTHWIND, Scope.ENTITLEMENT_SET, "1.2.0", TaintLevel.TAINTED_TOOL_OUTPUT, env
        )
        enc_ns.append(time.perf_counter_ns() - t1)

    return {
        "experiment": "02_untrusted_cache_aead",
        "alice_own_decrypt_ok": alice_ok,
        "attacks_rejected": sum(attacks.values()),
        "total_attacks": len(attacks),
        "attacks": attacks,
        "iterations": iterations,
        "plaintext_lookup_us": {
            "p50": _percentile_us(plain_ns, 50),
            "p95": _percentile_us(plain_ns, 95),
            "p99": _percentile_us(plain_ns, 99),
            "mean": round(statistics.mean(plain_ns) / 1_000.0, 2),
        },
        "aead_aad_lookup_us": {
            "p50": _percentile_us(enc_ns, 50),
            "p95": _percentile_us(enc_ns, 95),
            "p99": _percentile_us(enc_ns, 99),
            "mean": round(statistics.mean(enc_ns) / 1_000.0, 2),
        },
    }


def main() -> None:
    res = run_experiment()
    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "02_untrusted_cache_aead.json").write_text(json.dumps(res, indent=2), encoding="utf-8")

    print("[Experiment 02] Locked-Down Cache Isolation (AES-256-GCM + AAD)")
    print(f"  Alice own decrypt OK: {res['alice_own_decrypt_ok']}")
    print(f"  Attacks rejected:     {res['attacks_rejected']}/{res['total_attacks']}")
    for k, v in res["attacks"].items():
        print(f"    - {k}: {'rejected (InvalidTag)' if v else 'FAILED'}")
    p = res["plaintext_lookup_us"]
    e = res["aead_aad_lookup_us"]
    print(f"  Plaintext lookup (us): p50={p['p50']}  p95={p['p95']}  p99={p['p99']}")
    print(f"  AEAD+AAD lookup  (us): p50={e['p50']}  p95={e['p95']}  p99={e['p99']}")


if __name__ == "__main__":
    main()
