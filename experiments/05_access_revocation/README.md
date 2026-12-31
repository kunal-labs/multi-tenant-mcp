# Layer 5: Access Revocation

In March, Alice moves from travel admin to the sales team and Priya takes over. At 10:00 Northwind removes Alice's admin role. At 10:01 Alice asks Northwind's travel assistant, *"what did the team spend on travel this month?"* How long does she keep getting an answer covering everyone's company cards, and what does cutting her off cost the rest of the team?

This one is mostly an arithmetic simulation, not a load test, plus one small concrete check.

## Run it

```bash
make build
python3 experiments/05_access_revocation/run.py           # all four strategies
python3 experiments/05_access_revocation/run.py --naive   # relying on expiry alone
python3 experiments/05_access_revocation/run.py --fixed   # faster cutoffs
```

## What you'll see

**Changing the key on its own isn't enough.** After the group key changes, Alice's old cache entry can't be opened, but her pass is still valid, so Ryde treats it as a cache miss and fetches fresh team spend for her. The fix is for each pass to carry the version of each group's key it was issued under; Ryde's servers refuse passes with an older version, and Alice's request for a new admin pass is refused.

The simulation: 100 people share 50 cached admin answers for two minutes after Alice's role is removed, each making one request per second.

| Strategy | Alice keeps access | Cache refills | Permission checks | Pass renewals | Early renewals |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Passes last 60s | up to 60s | 0 | 0 | 200 | 0 |
| Passes last 10s | up to 10s | 0 | 0 | 1,200 | 0 |
| Passes last 10s + change the group key on removal | about 2s | 50 | 0 | 1,200 | 99 |
| Check permissions on every request | 0s | 0 | 12,000 | 0 | 0 |

**How the key change works.** Every group's cache key has a version number ([Layer 4](../04_untrusted_cache/README.md)), and every pass records the versions it was issued under. When Alice leaves the admin group, the version goes up and is published to Ryde's servers. Anything cached under the old version can't be opened, passes carrying the old version are refused, and the other 99 members renew their pass once. Pass renewals count all 100 members; Alice's renewals are refused but still count as calls.

**Why combine them.** Each option has a downside. Checking every request is precise but expensive. Expiry alone is cheap but leaves a gap. A key change cuts off quickly but makes everyone refill the cache and renew their pass early, on top of their normal renewals. Short passes for everyday use plus a key change when someone leaves gives a fast cutoff only when it's needed.

One key per group also keeps the numbers manageable: 12 groups need 12 keys, while one key per combination of groups could need up to 4,096.

## Assumptions you can change

All in [`run.py`](run.py):
- `PUBLISH_DELAY_S = 2`: how long servers take to learn a new key version. "Immediate" really means "as fast as the change is published".
- Refills assume duplicate requests for the same entry are merged; without that, a burst of misses can trigger extra refills.
- One request per person per second; real traffic is burstier.

## Things to try

- Set `PUBLISH_DELAY_S = 30` and see the key change lose its advantage over 10-second passes.
- Change `GROUP_SIZE` to 10,000 and compare the permission checks with the early renewals.
