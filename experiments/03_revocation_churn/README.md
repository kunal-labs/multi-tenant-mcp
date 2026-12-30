# Experiment 03: Access Revocation & Entitlement Churn

## Why This Layer Matters
Strong isolation at write time is not enough if removed users can keep reading cached corporate data long after changing roles or leaving a company.

## The Naive Design
Rely purely on long cache TTLs (for example, `60s` or longer) without re-checking membership or rotating keys—leaving an open window where a revoked user still sees cached trips.

## How We Fix It
Compare four practical options when **Alice** leaves Northwind's 100-person `corporate-travel` group sharing 50 cached trip summaries:
- **TTL only (`60s`)** — zero per-read RPCs, long stale window.
- **Short-lease capability token (`10s`)** — shrinks the stale window while trading periodic token renewals (`1,200` over 120s).
- **Epoch-based key rotation** — immediate `0s` cutoff with a one-time cold-miss storm (`50` items) and `99` key fetches.
- **Live authorization check on every read** — `0s` stale window with high per-read RPC load (`12,000`).

Also compares key-space growth for 12 independent groups (`4,096` worst-case exact combinations vs. `12` per-group epoch keys).

## Run

Prerequisite: `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/03_revocation_churn/run.py
```

## Expected Output
- Writes `results/03_revocation_churn.json`.
- Prints stale-read windows, cold-miss storm counts, per-read RPCs, refresh RPCs, and key-space growth.
