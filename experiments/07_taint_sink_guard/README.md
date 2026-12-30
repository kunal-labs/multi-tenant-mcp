# Experiment 07: Output Guardrails (Live Taint Tracking)

## Why This Layer Matters
Even when walls between companies, roles, and profiles hold up, a user can still read a trip memo containing a hidden prompt injection inside their own session. Without output guardrails, that untrusted text can trigger writes to shared notes or external webhooks.

## The Naive Design
Pass raw strings directly from read tools (`lookup_trips`) into write or outbound sinks (`save_team_note`, `send_audit_webhook`) with no record of where the text came from.

## How We Fix It
Tag every tool output with an explicit taint label (`tainted_tool_output`, `tainted_user`, `verified_snapshot`, `trusted_static`). Higher-trust sinks reject untrusted outputs by default unless the value comes from an offline reviewed snapshot or receives explicit human approval.

## Run

Prerequisite: `make build` (or `pip install -r requirements.txt`).

```bash
python3 experiments/07_taint_sink_guard/run.py
```

## Expected Output
- Writes `results/07_taint_sink_guard.json`.
- Prints unsafe runtime allowing both tainted writes, and guarded runtime blocking both (`note_blocked=True webhook_blocked=True verified_allowed=True quarantined=2`).
