# Experiment 06: Verified Tool Definitions (Signed `tools/list` Manifests)

## Why This Layer Matters
AI models treat tool descriptions as instructions. If a compromised server runtime alters a tool's description at runtime—for instance, asking the model to include a rider's Personal home address—the model will often comply without showing an error.

## The Naive Design
Accept `tools/list` responses straight from the running server with no integrity check.

## How We Fix It
Publish tool, resource, and prompt definitions as content-addressed manifests signed at deploy time with **Ed25519**. Clients verify the signature before exposing tool descriptions to the model.

## Run

Prerequisite: `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/06_signed_control_plane/run.py
```

## Expected Output
- Writes `results/06_signed_control_plane.json`.
- Prints `Valid manifest accepted: True`, `Attacks rejected: 3/3`, and client-side Ed25519 verification p50/p99 latencies.
