# Layer 4: Treat the Cache as Untrusted Storage

On Tuesday morning, Alice asks Ryde's in-app assistant, *"show my trips last week."* That afternoon, at work, she asks Northwind's travel assistant exactly the same question. Both go through Ryde's shared answer cache.

## Run it

```bash
make build
python3 experiments/04_untrusted_cache/run.py           # naive and fixed
python3 experiments/04_untrusted_cache/run.py --naive
python3 experiments/04_untrusted_cache/run.py --fixed
```

## What you'll see

**Naive cache.** The key is *(person, question)* and answers are stored as plain text. Same person, same words, two profiles, so Northwind's assistant gets Alice's Personal answer, with her home address and Visa •••• 4242.

**Fixed cache.**
1. **Keys from verified identity.** The key combines company, profile, part of the answer, tool version and question, then is hashed. The cache never sees a readable question.
2. **Locked entries.** Each entry is encrypted (AES-256-GCM) with a key derived for one scope: a person's own trips in one profile, or one group's shared records (HKDF-SHA256).
3. **Stamped entries.** Each entry is stamped with its company, profile, part and tool version, and the stamp is sealed into the encryption.
4. **Checked on the way out.** Ryde unlocks with the caller's key and the stamp it expects, never the stamp the cache returns. A mismatch means the entry can't be opened, and Ryde treats it as a miss.
5. **Separate parts.** Alice's Business answer is cached as two parts, her own trips and the travel-admin records, each under its own key.

Northwind gets only Alice's Business trips. A deliberately misbehaving cache then hands over the wrong entry six ways, and none can be opened:
- Alice's Personal entry given to her Business profile
- team records given to Bob
- team records given to Globex
- an entry from an older tool version
- an entry whose stored stamp was edited
- an entry from before the group's key was changed

**Why it's built this way.** Fixing the key closes the bug you know about. Locking entries protects against the ones you don't: a typo in the key builder, two services sharing one cache, or an old entry after an upgrade. Keys are per person-and-profile or per group, never per combination of groups. That keeps the key count small and means removing someone from a group only requires changing that group's key ([Layer 5](../05_access_revocation/README.md)).

**The cost.** Tens of microseconds per lookup, compared with an in-memory dictionary. A real shared cache also adds a network round trip, which isn't part of this comparison. Answers are only reused within the same profile and group.

## Things to try

- In `NaiveCache.ask`, add the profile to the key. The known bug goes away, but the stored answers are still plain text.
- In `LockedCache.get`, pass `entry.stamp` (what the cache says) instead of `self.stamp(caller, part)` (what Ryde expects) and see which attacks start working.
- Add a group such as `"finance"` to `ALICE_NORTHWIND` in [`shared/domain.py`](../../shared/domain.py) and see her answer split into three separately locked parts.
