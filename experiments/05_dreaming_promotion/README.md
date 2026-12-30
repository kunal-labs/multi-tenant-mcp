# Experiment 05: Offline Shared Memory Review ("Dreaming") & Rollback

## Why This Layer Matters
Teams eventually want useful knowledge learned across sessions to compound over time. If live sessions write straight into shared memory, one poisoned note spreads immediately—and restricted **FinOps audit** details or **Personal profile** addresses can be summarized into general company context.

## The Naive Design
Append every completed session note directly into shared team memory without checking its source audience, profile, or corroboration.

## How We Fix It
Write live sessions only to isolated session journals. An offline consolidator runs strictly per `(company, audience)` to:
1. Exclude journals from other profiles or higher-privilege groups (`finops-audit`, `personal-rider`).
2. Screen out obvious prompt-injection patterns (*note: our local filter is regex-based; production systems need stronger layered classifiers*).
3. Require corroboration across `>= 3` distinct users before promoting a candidate note.
4. Emit an immutable, content-addressed snapshot with full source lineage so flagged journals can be tombstoned and rolled back cleanly.

## Run

Prerequisite: `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/05_dreaming_promotion/run.py
```

## Expected Output
- Writes `results/05_dreaming_promotion.json`.
- Prints naive leaks (`poison=True finops_laundered=True personal_leaked=True`), safe dreaming v1 (`poison=False restricted_leaked=False valid_hint=True`), and tombstone rollback (`pre=True post=False`) timing.
