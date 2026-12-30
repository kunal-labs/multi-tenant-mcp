# Experiment 01: Verified Caller Identity (Why Naive Multi-Tenant MCP Fails)

## Why This Layer Matters
When a single MCP server serves multiple companies, internal roles, and **Personal vs. Business** profiles, relying on tool arguments or shared in-process state lets one user's data silently appear in another user's answer.

## The Naive Design
The flawed baseline keeps three common shortcuts:
- Trusts `tenant_id` supplied by the model as a tool argument.
- Keys its response cache solely on the query text (`"airport rides"`).
- Stores a mutable `last_session_note` field on the shared server object.

## How We Fix It
Identity moves out of band into a short-lived, audience-scoped capability token verified before every tool call. Any `tenant_id` or `session_note` passed inside tool arguments is ignored, and cache keys are blind composites derived from the verified scope and role.

## Run

Prerequisite: `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/01_baseline_poisoning/run.py
```

## Expected Output
- Writes `results/01_baseline_poisoning.json`.
- Prints `Naive leaks: 5/5`, `Hardened leaks: 0/5`, and `Carol still sees own Globex trips: True`.
