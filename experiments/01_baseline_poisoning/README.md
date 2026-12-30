# Experiment 01: Why Naive Multi-Tenant MCP Fails

Demonstrates four common poisoning and leakage vectors when a single-tenant stdio MCP server is lifted directly to multi-tenant HTTP:

1. **Intra-tenant RBAC leak** — Bob (`support-tier1`) receives Alice's cached `oncall-eng` incident.
2. **Cross-tenant cache leak** — Carol (`globex`) receives Northwind's cached checkout outage summary.
3. **Singleton prompt poisoning** — Alice's session note leaks into Carol's response via a shared instance field.
4. **Confused-deputy `tenant_id` argument** — Carol's LLM is injected into passing `tenant_id="northwind"` and reads an executive postmortem.

## Run

Prerequisite: run `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/01_baseline_poisoning/run.py
```

## Expected Output

- Writes structured results to `results/01_baseline_poisoning.json`.
- Prints `Naive leaks: 4/4`, `Hardened leaks: 0/4`, and `Carol still sees own Globex incident: True`.
