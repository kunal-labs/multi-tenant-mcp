# Experiments

Each folder lets you see one layer of protection fail and then hold, using the Ryde example from the [main write-up](../README.md). Every experiment runs in a few seconds, prints a short story of what happened, and writes its full results to `results/<name>.json`.

## Before you start

- Python 3.10 or later on Linux or macOS (Layer 3 uses POSIX process limits)
- `cryptography` 42 or later, installed by `make build`

These are small, self-contained Python programs. They don't call an AI model or a live MCP server, and they don't use a networked cache. Layer 6 uses a simple stand-in for the model, and Layer 5 is an arithmetic simulation. They show how each mechanism behaves, not how a production system performs.

## Run them

```bash
make build   # Check Python 3, install cryptography if needed, syntax-check modules
make run     # Run all seven experiments
make test    # Repository checks and automated tests
make clean   # Remove caches and generated results
make help    # List the targets
```

Each experiment also runs on its own, with `--naive` or `--fixed` to show just one side:

```bash
python3 experiments/04_untrusted_cache/run.py --naive
```

Each folder's README ends with a few things to try, such as removing a check or changing a setting to see what breaks.

## The experiments

| Layer | Folder | What you'll see |
| :--- | :--- | :--- |
| 1. Verified tool definitions | [01_verified_tools](01_verified_tools/README.md) | Five ways to tamper with a tool list, all accepted by a naive client and rejected by one that checks a signature and version |
| 2. Verified caller identity | [02_caller_identity](02_caller_identity/README.md) | Six leaks between companies, roles and profiles when the server trusts the tool call, none when identity comes from a signed pass |
| 3. Isolated workspaces | [03_isolated_workspaces](03_isolated_workspaces/README.md) | Alice's personal receipt ends up in Northwind's report, then doesn't once each report gets a fresh worker |
| 4. Untrusted cache | [04_untrusted_cache](04_untrusted_cache/README.md) | Alice's Personal trips served to her Business profile, then six wrong entries that can't be opened |
| 5. Access revocation | [05_access_revocation](05_access_revocation/README.md) | How long Alice keeps access after leaving a role, and what each way of cutting her off costs |
| 6. Output guardrails | [06_output_guardrails](06_output_guardrails/README.md) | A hidden instruction in a trip note moves money and posts data; labelling the note doesn't stop it, session tracking does |
| 7. Offline memory review | [07_offline_memory_review](07_offline_memory_review/README.md) | A poisoned note, an admin-only note and a Personal address kept out of team memory, and a repeated bad tip removed |

## Timings

Measured with `make run` on Linux x86_64, Python 3.13, `cryptography` 49. Medians, with the number of runs in brackets. Expect different numbers on your machine; the pass/fail results should be the same.

| What | Time |
| :--- | ---: |
| Checking a tool list signature (500) | about 0.13 ms |
| Building a report in the shared process (200) | about 0.5 ms |
| Building a report in a fresh worker (15) | about 50 ms |
| Cache lookup, in-memory dictionary (1,000) | about 0.1 µs |
| Cache lookup, locked entry (1,000) | about 16 µs |

## Layout

```text
multi-tenant-mcp/
├── docs/
│   ├── diagrams/    # Editable diagram source
│   └── assets/      # Exported SVG and PNG diagrams
├── shared/          # The Ryde example, verified identity, crypto helpers, output helpers
├── experiments/     # One folder per layer, each with its own README
├── tests/           # Automated checks for every experiment
├── scripts/         # Scripts called by the Makefile
└── Makefile         # build, run, test, clean, help
```
