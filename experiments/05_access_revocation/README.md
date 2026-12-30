# Layer 5: Access Revocation

When Alice leaves Northwind's `corporate-travel` group (keeping her Personal profile), how long can she still read cached corporate trips, and what does cutting her off cost everyone else?

This is an arithmetic simulation, not a load test. It models a 100-person group sharing 50 cached trip summaries over 120 seconds, with each person making one request per second, and compares four strategies:

- **Cache TTL of 60s, tokens renewed every 60s:** no extra checks per read, but Alice keeps access for up to 60 seconds. Token renewals still cost 100 people × 2 renewals = 200 calls.
- **Tokens renewed every 10s:** Alice's access ends within 10 seconds, at the cost of 1,200 renewal calls.
- **Rotate the group's encryption key:** Alice loses access immediately. All 50 cached entries have to be refilled, and the 99 remaining members each fetch the new key once.
- **Check permissions on every read:** immediate cutoff with no refills, but 12,000 permission checks.

It also counts how many keys you'd need for 12 independent groups: one per group (12) versus one per possible combination of groups (up to 4,096).

Real traffic is burstier than one request per second, so treat the numbers as a way to compare the shape of each trade-off rather than as capacity estimates.

## Run

```bash
make build   # or: pip install -r requirements.txt
python3 experiments/05_access_revocation/run.py
```

Writes `results/05_access_revocation.json` and prints the stale-read window, refills, per-read checks and renewal calls for each strategy.
