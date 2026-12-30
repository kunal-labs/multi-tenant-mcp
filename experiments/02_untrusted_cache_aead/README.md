# Experiment 02: Untrusted Cache Isolation (AES-256-GCM + AAD)

Treats the cache (e.g., Redis) as untrusted storage that may collide keys, swap blobs across tenants, replay stale tool versions, tamper with taint labels, or replay an older key epoch after revocation.

Uses **HKDF-SHA256** scope-derived keys, **HMAC-SHA256** blind cache keys, and **AES-256-GCM** with Associated Authenticated Data (AAD), then measures p50/p95/p99 latency overhead over 1,000 lookups.

## Run

Prerequisite: run `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/02_untrusted_cache_aead/run.py
```

## Expected Output

- Writes structured results to `results/02_untrusted_cache_aead.json`.
- Prints `Alice own decrypt OK: True` and `Attacks rejected: 5/5` (all failing closed with `InvalidTag`), followed by plaintext vs AEAD+AAD microsecond latencies.
