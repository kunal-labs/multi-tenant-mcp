# Layer 3: Isolated Workspaces

Tools that parse uploaded files or call third-party libraries can leave things behind: a module-level variable, a file in a shared temp directory, or a secret inherited from the host environment. Careful code reviews catch some of these, but not reliably.

This experiment runs the same `parse_trip_export` tool two ways:

- **Shared process:** every call runs in one long-lived process with a shared temp path and the full parent environment. Northwind's data leaks to Globex through all three channels.
- **Isolated subprocess:** each call runs in a fresh `python3 -I` worker with a scrubbed environment, a private temp directory and a memory limit. None of the three leaks occur, at the cost of process start-up time on every call.

A subprocess boundary only covers Python-level state. Tools that run arbitrary untrusted code or shell commands also need kernel-level isolation such as gVisor, microVMs or Wasm sandboxes, which this experiment doesn't cover.

## Run

```bash
make build   # or: pip install -r requirements.txt
python3 experiments/03_isolated_workspaces/run.py
```

Writes `results/03_isolated_workspaces.json` and prints leak results and latency for both modes.
