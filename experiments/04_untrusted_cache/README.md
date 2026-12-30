# Layer 4: Treat the Cache as Untrusted Storage

Caches are built for speed, not access control. A bug in how a cache key is built, a missing prefix, or an entry left over from an older tool version can return one customer's data to another. If cached values are plaintext, nothing downstream notices.

This experiment encrypts every cached value with a key derived for its scope (HKDF-SHA256), looks entries up by a keyed hash rather than readable text (HMAC-SHA256), and encrypts with AES-256-GCM. The tenant, role set, tool version, taint label and expected key epoch are bound into the ciphertext, and the reader always checks against the epoch it expects rather than the one the cache claims.

An adversarial cache then tries six attacks: swapping Northwind into Globex, Alice into Bob, Business into Personal, replaying an older tool version, relabelling the taint level, and replaying an entry from before a key rotation. Each one fails to decrypt.

The latency comparison is against an in-memory Python dictionary. A real shared cache adds a network round trip, which isn't included here, so the relative overhead in production is smaller than these numbers suggest.

## Run

```bash
make build   # or: pip install -r requirements.txt
python3 experiments/04_untrusted_cache/run.py
```

Writes `results/04_untrusted_cache.json` and prints `Attacks rejected: 6/6` with lookup latencies.
