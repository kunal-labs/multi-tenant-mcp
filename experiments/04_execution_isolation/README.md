# Experiment 04: Isolated Workspaces (Containing Execution Blast Radius)

## Why This Layer Matters
When an MCP tool parses uploaded trip exports or calls third-party libraries, code-level discipline alone eventually misses a global variable, a leftover temp file, or an inherited environment variable.

## The Naive Design
Run every customer's `parse_trip_export` call inside the same long-lived process with a shared temp path and full parent environment.

## How We Fix It
Run each invocation in an isolated worker subprocess (`python3 -I`) with a scrubbed environment, a private temporary directory, and a soft memory limit. This eliminates heap, global, and environment leaks at the cost of worker startup latency.

*Note:* For arbitrary untrusted code or shell commands, pair this pattern with kernel-level isolation (gVisor, microVM, or capability-restricted Wasm isolates)—which we do not benchmark locally here.

## Run

Prerequisite: `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/04_execution_isolation/run.py
```

## Expected Output
- Writes `results/04_execution_isolation.json`.
- Prints `Shared process: global_leak=True tmp_leak=True env_leak=True` vs. `Isolated subprocess: global_leak=False env_leak=False` with real cold-start, mean, and p99 latencies.
