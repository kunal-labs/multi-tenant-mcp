# multi-tenant-mcp

Reference architecture and reproducible experiments for zero-trust multi-tenant MCP (Model Context Protocol).

## Guiding Principle

**Taint and never promote.** Treat all user inputs and tool outputs as untrusted data. Never allow state learned during one session or principal to silently mutate shared tool definitions, global caches, or another principal's context.

## Planned Experiments

1. **Naive baseline failure modes** — shared process state, query-keyed semantic caching, and LLM-supplied tenant identifiers.
2. **Untrusted cache with AEAD + AAD** — cryptographic isolation bound to scope, tenant, principal, tool version, and taint metadata.
3. **Revocation and entitlement churn** — comparing short TTL + live authorization checks, epoch-based key rotation, and short-lease capability tokens.
4. **Execution isolation trade-offs** — latency, density, and blast-radius benchmarks across shared process + capabilities, Wasm isolates, and microVM/gVisor sandboxes.
5. **Out-of-band "dreaming" promotion** — async, per-audience consolidation from tainted session journals into typed, corroborated, immutable snapshots with rollback.
6. **Signed control plane integrity** — content-addressed, signed tool/resource/prompt manifests rejecting runtime tampering.
