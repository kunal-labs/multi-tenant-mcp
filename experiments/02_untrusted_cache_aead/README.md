# Experiment 02: Locked-Down Cache (Treat the Cache as Untrusted Storage)

## Why This Layer Matters
Caches are built for speed, not access control. If a cache layer ever suffers a key collision, a misconfigured prefix, or a replay after a permission change, plaintext entries leak across companies, roles, or Personal vs. Business profiles without raising an error.

## The Naive Design
Store raw JSON responses under readable keys like `query:airport`. Any bug or tampering in the cache serves another customer's trip summary cleanly.

## How We Fix It
Treat the cache as untrusted storage. Derive a separate encryption key per scope and epoch (**HKDF-SHA256**), compute blind lookup keys (**HMAC-SHA256**), and encrypt values with **AES-256-GCM** binding the tenant, role set, tool version, taint label, and expected key epoch into the Associated Authenticated Data (AAD). Swapped or stale blobs fail decryption closed (`InvalidTag`).

## Run

Prerequisite: `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/02_untrusted_cache_aead/run.py
```

## Expected Output
- Writes `results/02_untrusted_cache_aead.json`.
- Prints `Alice own decrypt OK: True` and `Attacks rejected: 6/6`, followed by plaintext vs AEAD+AAD microsecond latencies.
