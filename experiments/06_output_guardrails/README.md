# Layer 6: Output Guardrails

Isolation between companies, roles and profiles doesn't help when the attack arrives inside a user's own session. Alice can open a trip memo that contains a hidden instruction; if the assistant passes that text straight into `save_team_note` or `send_audit_webhook`, the instruction takes effect without crossing any tenant boundary.

In this experiment, the guardrail treats values from tools or users as untrusted, and tests a poisoned tool output against both sinks. Tools that write to shared places or send data out reject untrusted values unless they come from a reviewed snapshot (Layer 7) or a person explicitly approves them. Without labels, both poisoned writes go through; with labels, both are held back while the reviewed snapshot and the approved write succeed.

The experiment keeps labels in memory within one process. Across process boundaries the labels would need to be signed, so a compromised component can't strip them.

## Run

```bash
make build   # or: pip install -r requirements.txt
python3 experiments/06_output_guardrails/run.py
```

Writes `results/06_output_guardrails.json` and prints which writes were allowed or held back.
