# Layer 7: Offline Shared Memory Review

Teams want useful knowledge to carry over between sessions, such as *"prefer the Terminal 2 rideshare pickup lane during peak hours."* If sessions write straight into shared memory, a single poisoned note spreads immediately, and restricted FinOps details or Personal addresses can end up in general company context.

In this experiment, live sessions only write to their own journals. A separate offline job (sometimes called "dreaming", after how sleep consolidates memory) builds shared memory for one company and one audience at a time. It:

1. skips journals from other profiles (`personal-rider`) or more restricted groups (`finops-audit`)
2. drops notes that match known injection patterns
3. only promotes a note when at least three different people reported it
4. publishes a read-only, versioned snapshot that records which journals each note came from

The test feeds it ten genuine sessions, one poisoned session, one FinOps session and one Personal session. Writing straight to shared memory keeps all three problem notes; the offline job keeps only the genuine pickup tip. A second round plants a clean-looking malicious link from three compromised accounts, which gets past both the pattern filter and the three-person check. Removing those three journals and rebuilding the snapshot takes it back out.

The pattern filter is a simple regex list and easy to evade, as that second round shows. Recording where each note came from, so bad entries can be removed, does more of the work here than the filter does.

## Run

```bash
make build   # or: pip install -r requirements.txt
python3 experiments/07_offline_memory_review/run.py
```

Writes `results/07_offline_memory_review.json` and prints what survived in each approach, plus the rollback result.
