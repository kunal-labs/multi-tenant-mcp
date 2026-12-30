# Experiment 03: Revocation & Entitlement Churn

Models rotating one engineer (**Alice**) off a 100-person `oncall-eng` group that shares 50 cached incident summaries over a 120-second window, comparing four strategies:

- **TTL only (`60s`)**
- **Short-lease capability token (`10s`)**
- **Epoch-based key rotation**
- **Live authorization check on every read**

Reports both per-read authorization RPCs and control-plane token/key refresh RPCs, plus the combinatorial key-space difference between exact entitlement-set keys ($2^N$) and per-group epoch keys ($N$).

## Run

Prerequisite: run `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/03_revocation_churn/run.py
```

## Expected Output

- Writes structured results to `results/03_revocation_churn.json`.
- Prints stale-read windows, cold-miss storm counts, per-read RPCs, refresh RPCs, and key-space growth (`4096` vs `12` for 12 groups).
