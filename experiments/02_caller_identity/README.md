# Layer 2: Verified Caller Identity

This experiment starts with a deliberately naive server that takes three common shortcuts:

- it trusts a `tenant_id` the model passes as a tool argument
- it caches responses by query text alone (`"airport rides"`)
- it keeps a `last_session_note` field on the shared server object

Those shortcuts produce five leaks: Northwind's cached trips reach Globex, Bob sees Alice's corporate trips, a planted note reaches Carol's session, a prompt-injected `tenant_id="northwind"` exposes FinOps audit records to Carol, and Alice's Personal home address appears in her Business session.

The hardened server reads identity from a short-lived, signed token scoped to one tool, never from tool arguments. Cache keys are derived from the verified tenant, profile and role set. This matches how the [MCP authorization spec](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) carries access tokens on the HTTP request rather than inside tool calls; the experiment uses a simple HMAC-signed token in place of a full OAuth flow.

## Run

```bash
make build   # or: pip install -r requirements.txt
python3 experiments/02_caller_identity/run.py
```

Writes `results/02_caller_identity.json` and prints `Naive leaks: 5/5`, `Hardened leaks: 0/5`, and `Carol still sees own Globex trips: True`.
