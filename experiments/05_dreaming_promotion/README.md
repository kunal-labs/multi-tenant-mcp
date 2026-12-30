# Experiment 05: Out-of-Band "Dreaming" Promotion & Rollback

Instead of letting live sessions mutate shared team memory directly, each session writes an isolated journal. An offline consolidator ("dreaming" worker) runs strictly per target audience to:

1. Filter out journals from higher-privilege audiences (preventing entitlement laundering).
2. Reject obvious prompt-injection patterns.
3. Require multi-principal corroboration (default: `>= 3` distinct engineers) before promotion.
4. Emit an immutable, content-addressed snapshot with full source lineage so poisoned journals can be tombstoned and rolled back cleanly.

## Run

Prerequisite: run `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/05_dreaming_promotion/run.py
```

## Expected Output

- Writes structured results to `results/05_dreaming_promotion.json`.
- Prints naive hot-path leakage (`poison=True exec_laundered=True`), safe dreaming v1 (`poison=False exec_laundered=False valid_fix=True`), and tombstone rollback (`pre=True post=False`) latency.
