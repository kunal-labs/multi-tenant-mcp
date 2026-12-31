"""Layer 4: Treat the cache as untrusted storage.

Story: on Tuesday morning Alice asks Ryde's in-app assistant "show my trips last
week". That afternoon she asks Northwind's travel assistant exactly the same
question. Both go through Ryde's shared answer cache.

Naive: the cache key is (person, question) and answers are stored as plain text,
so Northwind's assistant gets Alice's Personal answer.
Fixed: the key is built from the verified profile, company, group, tool version
and question, then hashed. Each entry is locked with a key that belongs to one
profile (or one group) and stamped with its owner. On the way out Ryde unlocks
with the CALLER's key and expected stamp; a mismatch is a cache miss, not a leak.
Answers that mix personal and group data are cached as separate parts.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import statistics
import sys
import time
from typing import Any, Dict, List, Tuple

from cryptography.exceptions import InvalidTag

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.context import Caller
from shared.crypto import LockedEntry, blind_key, lock, unlock
from shared.domain import (
    ALICE_HOME,
    ALICE_NORTHWIND,
    ALICE_PERSONAL,
    BOB_NORTHWIND,
    CAROL_GLOBEX,
    TRIPS,
    visible_trips,
)
from shared.story import heading, outcome, parse_mode, save

TOOL_VERSION = "search_trips@3"
QUESTION = "show my trips last week"


class NaiveCache:
    def __init__(self) -> None:
        self.store: Dict[Tuple[str, str], str] = {}

    def ask(self, caller: Caller, question: str) -> str:
        key = (caller.principal_id, question)  # forgets which profile was used
        if key not in self.store:
            self.store[key] = json.dumps(visible_trips(caller, "trip ride"), ensure_ascii=False)
        return self.store[key]


class LockedCache:
    """Ryde's fixed cache. The storage itself is a plain dict that we assume can misbehave."""

    def __init__(self) -> None:
        self.master_key = os.urandom(32)
        self.hmac_key = os.urandom(32)
        self.store: Dict[str, LockedEntry] = {}
        self.key_version: Dict[str, int] = {}

    def version(self, scope: str) -> int:
        return self.key_version.get(scope, 1)

    def rotate(self, scope: str) -> None:
        self.key_version[scope] = self.version(scope) + 1

    def parts_for(self, caller: Caller) -> List[Tuple[str, str]]:
        """Which separately locked parts an answer is made of: (part name, key scope)."""
        parts = [("own trips", caller.owner_key())]
        for group in sorted(caller.groups):
            if group not in ("employee", "rider"):  # groups with shared records get their own locked part
                parts.append((f"{group} records", caller.group_key(group)))
        return parts

    def cache_key(self, caller: Caller, part: str, question: str, tool_version: str = TOOL_VERSION) -> str:
        return blind_key(self.hmac_key, [caller.tenant_id, caller.profile, part, tool_version, question])

    def stamp(self, caller: Caller, part: str, tool_version: str = TOOL_VERSION) -> Dict[str, Any]:
        return {"tenant": caller.tenant_id, "profile": caller.profile, "part": part, "tool": tool_version}

    def put(self, caller: Caller, part: str, scope: str, question: str, value: str, tool_version: str = TOOL_VERSION) -> str:
        key = self.cache_key(caller, part, question, tool_version)
        self.store[key] = lock(self.master_key, scope, self.version(scope), self.stamp(caller, part, tool_version), value.encode("utf-8"))
        return key

    def get(self, caller: Caller, part: str, scope: str, key: str) -> str | None:
        entry = self.store.get(key)
        if entry is None:
            return None
        try:
            return unlock(self.master_key, scope, self.version(scope), self.stamp(caller, part), entry).decode("utf-8")
        except InvalidTag:
            return None  # treated as a cache miss: fetch fresh data instead

    def ask(self, caller: Caller, question: str) -> Dict[str, str]:
        answer = {}
        for part, scope in self.parts_for(caller):
            key = self.cache_key(caller, part, question)
            value = self.get(caller, part, scope, key)
            if value is None:
                if part == "own trips":
                    trips = [
                        {"trip_id": t.trip_id, "title": t.title, "summary": t.summary}
                        for t in TRIPS
                        if t.tenant_id == caller.tenant_id and t.owner == caller.principal_id
                    ]
                elif part == "travel-admin records":
                    trips = [t for t in visible_trips(caller, "trip ride") if not t["trip_id"].startswith("P-")]
                else:
                    trips = []  # no shared records for this group in the example data
                value = json.dumps(trips, ensure_ascii=False)
                self.put(caller, part, scope, question, value)
            answer[part] = value
        return answer


def _swap_attacks() -> Dict[str, bool]:
    """A misbehaving cache hands the wrong entry to a caller. True means it could NOT be opened."""
    c = LockedCache()
    results = {}

    # Personal answer served to Alice's Business profile.
    k_personal = c.put(ALICE_PERSONAL, "own trips", ALICE_PERSONAL.owner_key(), QUESTION, "personal answer")
    k_business = c.cache_key(ALICE_NORTHWIND, "own trips", QUESTION)
    c.store[k_business] = c.store[k_personal]
    results["Alice's Personal answer handed to her Business profile"] = c.get(ALICE_NORTHWIND, "own trips", ALICE_NORTHWIND.owner_key(), k_business) is None

    # Travel-admin team records handed to Bob (employee only) as if they were his own trips.
    k_team = c.put(ALICE_NORTHWIND, "travel-admin records", ALICE_NORTHWIND.group_key("travel-admin"), QUESTION, "team spend")
    k_bob = c.cache_key(BOB_NORTHWIND, "own trips", QUESTION)
    c.store[k_bob] = c.store[k_team]
    results["Northwind's team records handed to Bob"] = c.get(BOB_NORTHWIND, "own trips", BOB_NORTHWIND.owner_key(), k_bob) is None

    # Northwind's team records handed to Globex.
    k_globex = c.cache_key(CAROL_GLOBEX, "travel-admin records", QUESTION)
    c.store[k_globex] = c.store[k_team]
    results["Northwind's team records handed to Globex"] = c.get(CAROL_GLOBEX, "travel-admin records", CAROL_GLOBEX.group_key("travel-admin"), k_globex) is None

    # An entry written by an older tool version.
    k_old = c.put(ALICE_NORTHWIND, "own trips", ALICE_NORTHWIND.owner_key(), QUESTION, "old format", tool_version="search_trips@2")
    k_new = c.cache_key(ALICE_NORTHWIND, "own trips", QUESTION)
    c.store[k_new] = c.store[k_old]
    results["an entry from an older tool version"] = c.get(ALICE_NORTHWIND, "own trips", ALICE_NORTHWIND.owner_key(), k_new) is None

    # Someone edits the stored stamp so the entry claims to be Bob's.
    entry = c.store[k_team]
    c.store[k_bob] = LockedEntry(entry.nonce, entry.ciphertext, dict(entry.stamp, tenant="northwind", part="own trips"))
    results["a stamp edited to claim a different owner"] = c.get(BOB_NORTHWIND, "own trips", BOB_NORTHWIND.owner_key(), k_bob) is None

    # An entry written before the travel-admin key was changed (Layer 5).
    scope = ALICE_NORTHWIND.group_key("travel-admin")
    k_before = c.put(ALICE_NORTHWIND, "travel-admin records", scope, "before rotation", "team spend")
    c.rotate(scope)
    results["an entry from before the group's key was changed"] = c.get(ALICE_NORTHWIND, "travel-admin records", scope, k_before) is None

    return results


def run_experiment(iterations: int = 1000) -> Dict[str, Any]:
    naive = NaiveCache()
    naive.ask(ALICE_PERSONAL, QUESTION)
    naive_business = naive.ask(ALICE_NORTHWIND, QUESTION)

    locked = LockedCache()
    locked.ask(ALICE_PERSONAL, QUESTION)
    fixed_business = locked.ask(ALICE_NORTHWIND, QUESTION)
    fixed_text = json.dumps(fixed_business, ensure_ascii=False)

    attacks = _swap_attacks()

    plain = {"k": "v" * 200}
    plain_ns, locked_ns = [], []
    scope = ALICE_NORTHWIND.owner_key()
    key = locked.put(ALICE_NORTHWIND, "own trips", scope, "bench", "v" * 200)
    for _ in range(iterations):
        t0 = time.perf_counter_ns()
        _ = plain["k"]
        plain_ns.append(time.perf_counter_ns() - t0)
        t1 = time.perf_counter_ns()
        locked.get(ALICE_NORTHWIND, "own trips", scope, locked.cache_key(ALICE_NORTHWIND, "own trips", "bench"))
        locked_ns.append(time.perf_counter_ns() - t1)
    assert locked.get(ALICE_NORTHWIND, "own trips", scope, key) is not None

    return {
        "experiment": "04_untrusted_cache",
        "naive": {
            "business_gets_personal_answer": ALICE_HOME in naive_business,
        },
        "fixed": {
            "business_gets_personal_answer": ALICE_HOME in fixed_text,
            "business_answer_parts": sorted(fixed_business.keys()),
            "attacks_blocked": attacks,
            "blocked_count": sum(attacks.values()),
            "attack_count": len(attacks),
        },
        "timing": {
            "iterations": iterations,
            "plain_dict_us_median": round(statistics.median(plain_ns) / 1000, 2),
            "locked_lookup_us_median": round(statistics.median(locked_ns) / 1000, 2),
        },
    }


def main() -> None:
    mode = parse_mode(__doc__.splitlines()[0])
    res = run_experiment()
    save("04_untrusted_cache", res)
    print("Layer 4: A cache that can't hand out the wrong answer")
    if mode in ("naive", "both"):
        heading("Naive: cache key is (person, question), plain-text answers")
        leaked = res["naive"]["business_gets_personal_answer"]
        outcome(leaked, "Northwind's assistant gets Alice's Personal trips (home address, Visa •••• 4242)" if leaked else "no leak")
    if mode in ("fixed", "both"):
        f = res["fixed"]
        heading("Fixed: keys from verified identity, entries locked and stamped")
        outcome(f["business_gets_personal_answer"], "Northwind's assistant gets only Alice's Business trips"
                if not f["business_gets_personal_answer"] else "Personal trips leaked")
        print(f"  Alice's Business answer is cached as separate parts: {', '.join(f['business_answer_parts'])}.")
        print("\n  A misbehaving cache hands over the wrong entry:")
        for text, blocked in f["attacks_blocked"].items():
            outcome(not blocked, f"{text}: {'cannot be opened' if blocked else 'OPENED'}")
        t = res["timing"]
        print(f"\n  Lookup: about {t['locked_lookup_us_median']} µs locked vs {t['plain_dict_us_median']} µs for an in-memory dict"
              f" (median of {t['iterations']}; a real cache also adds a network round trip).")


if __name__ == "__main__":
    main()
