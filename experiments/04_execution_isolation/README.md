# Experiment 04: Execution Isolation TCB Trade-offs

Compares running `parse_incident_bundle` in:

1. **Shared process** — ultra-fast, but module globals, shared temp files, and inherited environment secrets leak from Northwind to Globex.
2. **Isolated subprocess (`python3 -I`)** — scrubbed environment, private temporary directory, and memory `rlimit`. Eliminates heap, global, and env leaks at the cost of subprocess spawn latency.

For arbitrary untrusted code or shell tools, production deployments add kernel-level boundaries (gVisor, microVM, or capability-restricted Wasm isolates).

## Run

Prerequisite: run `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/04_execution_isolation/run.py
```

## Expected Output

- Writes structured results to `results/04_execution_isolation.json`.
- Prints `Shared process: global_leak=True tmp_leak=True env_leak=True` vs `Isolated subprocess: global_leak=False env_leak=False` alongside real cold-start, mean, and p99 latencies.
