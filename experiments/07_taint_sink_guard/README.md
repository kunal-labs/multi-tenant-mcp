# Experiment 07: Live Taint Propagation & Sink Guard

Shows that cross-tenant isolation alone does not stop **indirect prompt injection inside a single tenant's session**. When `lookup_incident` returns untrusted text (`TAINTED_TOOL_OUTPUT`), higher-trust sinks (`save_team_note`, `send_external_webhook`) fail closed unless the value comes from a verified dreaming snapshot or receives explicit human approval.

## Run

Prerequisite: run `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/07_taint_sink_guard/run.py
```

## Expected Output

- Writes structured results to `results/07_taint_sink_guard.json`.
- Prints unsafe runtime allowing both tainted writes, and guarded runtime blocking both (`note_blocked=True webhook_blocked=True verified_allowed=True quarantined=2`).
