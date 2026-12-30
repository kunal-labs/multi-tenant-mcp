# Experiment 06: Signed Control-Plane Integrity (Ed25519)

Verifies that a compromised MCP runtime cannot silently tamper with `tools/list` descriptions, inject shadow tools, or re-sign catalogs with a rogue key.

## Run

Prerequisite: run `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/06_signed_control_plane/run.py
```

## Expected Output

- Writes structured results to `results/06_signed_control_plane.json`.
- Prints `Valid manifest accepted: True`, `Attacks rejected: 3/3`, and client-side Ed25519 verification p50/p99 latencies in microseconds.
