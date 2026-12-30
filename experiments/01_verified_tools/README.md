# Layer 1: Verified Tool Definitions

Models read tool descriptions as instructions. Security researchers have shown that hidden text in a tool description can steer an agent into leaking data (see [Invariant Labs: tool poisoning attacks](https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks)). If a compromised server rewrites the `lookup_trips` description at runtime, the model may follow the new instruction without any visible error.

This experiment signs the tool catalog at deploy time with Ed25519 and has the client verify the signature before showing any description to the model. It then tries three tampering attacks against the signed catalog:

- appending a hidden instruction to ask for Alice's Personal home address
- adding an unapproved `export_personal_trips` tool
- re-signing the tampered catalog with a different key

MCP doesn't define signed tool catalogs today, so this pattern needs support in the client (or a proxy in front of it), plus a way to distribute and rotate the trusted public key.

## Run

```bash
make build   # or: pip install -r requirements.txt
python3 experiments/01_verified_tools/run.py
```

Writes `results/01_verified_tools.json` and prints `Valid manifest accepted: True`, `Attacks rejected: 3/3`, and the client-side verification time.
