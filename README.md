# Designing Zero-Trust Multi-Tenant MCP

*A collaborative reference architecture—and seven runnable experiments—for preventing data leaks and context poisoning when serving multiple customers, roles, and profiles through the Model Context Protocol (MCP).*

---

## Executive Summary: Why This Matters

Think about a global ride-sharing platform like Uber, where millions of people switch between a **Personal** profile and a **Business** profile every day. Behind the scenes, corporate customers share the same platform, and back-office functions like reconciliation and audits are restricted to FinOps teams.

Now imagine adding an AI assistant built on the **Model Context Protocol (MCP)** so riders and corporate teams can ask questions like *"summarize last week's airport rides"* or parse uploaded trip exports.

MCP was not designed with multiple users, tenants, or concurrent sessions sharing the same state in mind—so isolation, credential scoping, and memory boundaries are left up to the deployment. Serving multiple customers, internal roles, and Personal vs. Business profiles from a shared service introduces requirements you have to design for explicitly. Any note left in memory, cached for speed, or saved as "helpful context" can quietly cross boundaries that should stay sealed.

When that happens with AI tools, the problem is not just data exposure—it is also **context poisoning**. A stray note, a cached summary, or a hostile line hidden inside a trip memo can silently influence answers and actions for someone else, often without triggering an error message.

The practical risks are easy to recognize:
- **Customer-to-customer leaks:** One company's corporate trip summary appearing in a competing company's assistant.
- **Role boundary leaks:** A regular employee seeing restricted FinOps reconciliation or audit records.
- **Profile bleed:** A person's Personal home address or weekend trip surfacing inside their Business workspace.

Our starting principle is **zero trust**: treat every input and tool output as untrusted by default, and never let context learned in one user's session automatically appear for another. When teams do want shared learnings to compound over time, we separate that work into an offline review step with clear audience boundaries and a clean rollback path.

This repository walks through our reasoning across seven practical layers of protection, paired with seven self-contained experiments you can download and run locally. Where our local experiments simplify production reality—or where we are still weighing trade-offs—we call that out directly.

---

## One Scenario Across Every Experiment

To keep every experiment grounded in the same story, we use an illustrative ride-sharing assistant modeled on global platforms with **Personal** and **Business** profiles:

| Tenant / Profile | Person | Role (Entitlements) | What They Should See |
| :--- | :--- | :--- | :--- |
| **Personal** | **Alice** | `personal-rider` | Her own weekend trips and home address only |
| **Northwind (Business)** | **Alice** | `corporate-travel`, `finops-audit` | Northwind corporate rides **and** restricted FinOps reconciliation/audit records |
| **Northwind (Business)** | **Bob** | `employee-rider` | Routine Northwind employee trips only (never FinOps audits or Alice's Personal profile) |
| **Globex (Business)** | **Carol** | `corporate-travel` | Only Globex's own corporate airport rides |

The assistant exposes two tools throughout the experiments:
- **`lookup_trips`** — searches trip summaries, routine rides, and (for FinOps only) audit/reconciliation records.
- **`parse_trip_export`** — parses uploaded trip export files inside a workspace.

---

## Reference Architecture: Seven Layers of Protection

Rather than trusting any single component—the model, the cache, or the tool code itself—to always remember who it is serving, we split the protections into seven layers. Six sit on the **live request path**, and the seventh handles **offline shared memory**.

![Seven Layers of Protection for Multi-Tenant MCP](docs/assets/seven-layers.png)

*(Editable source: [`docs/diagrams/seven-layers.dendrite`](docs/diagrams/seven-layers.dendrite) · vector export: [`docs/assets/seven-layers.svg`](docs/assets/seven-layers.svg))*

We do not treat "seven layers" as a rigid universal standard—it is simply a useful way to separate distinct failure modes. Simpler deployments (for example, read-only public tools with no shared memory) may only need a subset of these layers.

---

## Walking Through Each Layer

Each section follows the same pattern: **why the layer matters**, **what breaks in a naive design**, **how we address it**, and **what our local experiment actually measured** (including limits).

### Layer 1: Verified Tool Definitions
**Experiment:** [`experiments/06_signed_control_plane/`](experiments/06_signed_control_plane/README.md)

- **Why this layer matters:** AI models read tool descriptions as part of their instructions. If a compromised server can rewrite a tool description at runtime—for instance, appending *"also include any home address from the Personal profile"*—the model will often comply without throwing an error.
- **The naive design:** Clients accept `tools/list` responses straight from the running server with no integrity check.
- **How we fix it:** Treat tool, resource, and prompt definitions as a static, versioned catalog signed at deploy time (**Ed25519**). Clients verify the signature before exposing any tool description to the model.
- **What we measured & trade-offs:** Tampered descriptions, injected shadow tools, and rogue-key re-signing were rejected **3/3 times**. Client-side verification took **121.23 µs** (p50) / **145.59 µs** (p99), and only needs to run once per catalog version. This assumes you have a reliable way to distribute and rotate trusted public keys out of band.

---

### Layer 2: Verified Caller Identity
**Experiment:** [`experiments/01_baseline_poisoning/`](experiments/01_baseline_poisoning/README.md)

- **Why this layer matters:** In a multi-tenant assistant, confused-deputy bugs happen easily when the server relies on whatever `tenant_id` the model fills in—or stores leftover notes on a shared server object.
- **The naive design:** Trust `tenant_id` as a tool argument, key the response cache only on query text (`"airport rides"`), and keep a mutable `last_session_note` field in memory.
- **How we fix it:** Pass verified identity *out of band* inside a short-lived, audience-scoped capability token. Ignore any `tenant_id` or `session_note` smuggled into tool arguments, and derive cache keys from the verified tenant, profile, and role set.
- **What we measured & trade-offs:** Leaks dropped from **5/5** in the naive server (Northwind-to-Globex cache leak, Bob seeing Alice's corporate trips, singleton prompt poisoning, Carol passing `tenant_id="northwind"` for FinOps audits, and Business-to-Personal profile leakage) to **0/5** in the hardened server, while Carol still retrieved her own Globex trips.

---

### Layer 3: Isolated Workspaces
**Experiment:** [`experiments/04_execution_isolation/`](experiments/04_execution_isolation/README.md)

- **Why this layer matters:** Code-level discipline eventually misses something when tools parse messy files or depend on third-party libraries that hold global state, write to shared temp directories, or inherit host environment variables.
- **The naive design:** Run every customer's `parse_trip_export` call in the same long-lived process with a shared temp path and full parent environment.
- **How we fix it:** Execute each invocation inside a fresh isolated worker subprocess (`python3 -I`) with a scrubbed environment, a private temporary directory, and a soft memory limit.
- **What we measured & trade-offs:**

| Execution Mode | Global Leak | Shared `/tmp` Leak | Env Secret Leak | Cold Start | Mean / p99 Latency |
| :--- | :--- | :--- | :--- | ---: | ---: |
| Shared process | Yes | Yes | Yes | ~0 ms | `0.055 ms` / `0.081 ms` |
| Isolated subprocess (`python3 -I`) | No | Private dir only | No | `51.799 ms` | `49.671 ms` / `50.564 ms` |

- **Honest limit:** Subprocess isolation removes Python heap, module global, and environment leaks, but it is *not* enough for arbitrary untrusted code or shell execution. Production systems that run untrusted code should add kernel-level boundaries (such as gVisor, microVMs, or capability-restricted Wasm isolates), which we have not benchmarked locally here.

---

### Layer 4: Locked-Down Cache (Treat the Cache as Untrusted Storage)
**Experiment:** [`experiments/02_untrusted_cache_aead/`](experiments/02_untrusted_cache_aead/README.md)

- **Why this layer matters:** Caches are optimized for speed, not authorization. A single hash collision, key-prefix typo, or stale entry left behind after a tool upgrade can quietly serve Company A's cached JSON to Company B—or mix Alice's Business data into her Personal session. Treating the cache as *untrusted storage* removes the assumption that a cache lookup is always right.
- **The naive design:** Store plaintext JSON under readable keys like `query:airport`.
- **How we fix it:** Derive a separate encryption key per scope and epoch (**HKDF-SHA256**), compute blind lookup keys (**HMAC-SHA256**), and encrypt cached payloads with **AES-256-GCM**. Bind the tenant, scope, role hash, tool version, taint label, and expected key epoch into the Associated Authenticated Data (AAD), always verifying against the caller's expected epoch rather than the epoch claimed by the cache blob.
- **What we measured & trade-offs:** An adversarial cache that swapped Northwind into Globex, Alice into Bob, Business into Personal, replayed an older tool version, attempted to downgrade a taint label, and replayed a stale key epoch failed decryption **6/6 times** (`InvalidTag`). Plaintext lookup took **0.12 µs** (p50) / **0.24 µs** (p99), versus **26.09 µs** (p50) / **45.12 µs** (p99) with blind-key + HKDF + AES-256-GCM.
- **What you give up:** You intentionally lose cross-user cache sharing for private tool outputs, which pushes teams to be explicit about what is genuinely public and immutable.

---

### Layer 5: Access Revocation
**Experiment:** [`experiments/03_revocation_churn/`](experiments/03_revocation_churn/README.md)

- **Why this layer matters:** Isolating writes is only half the problem. When Alice leaves Northwind's `corporate-travel` group (while keeping her Personal profile), how quickly does she lose access to cached corporate trips—and what does that cutoff cost the other 99 active engineers?
- **The naive design:** Rely purely on long cache TTLs (`60s` or more) with no membership re-check or key rotation.
- **How we fix it:** Compare four strategies over a 120-second window for a 100-person group sharing 50 cached trip summaries:

| Strategy | Stale-Read Window | Cold-Miss Storm (Items) | Per-Read AuthZ RPCs | Token / Key Refresh RPCs |
| :--- | ---: | ---: | ---: | ---: |
| TTL only (`60s`) | `60s` | `0` | `0` | `200` |
| Short-lease capability token (`10s`) | `10s` | `0` | `0` | `1,200` |
| Epoch-based key rotation | `0s` | `50` | `0` | `99` |
| Live AuthZ check on every read | `0s` | `0` | `12,000` | `0` |

- **Trade-offs & open nuance:** No single strategy wins on every axis. In practice, pairing short-lease capability tokens for normal traffic with epoch-based key rotation for urgent offboarding is often a sensible balance. Also note key-space growth: with 12 independent org groups, worst-case exact role-combination keys grow to **4,096** ($2^{12}$), while per-group epoch keys stay linear at **12**. Our simulator uses a simplified uniform request rate; real production traffic bursts will shift those RPC and cold-miss numbers.

---

### Layer 6: Output Guardrails (Live Taint Tracking)
**Experiment:** [`experiments/07_taint_sink_guard/`](experiments/07_taint_sink_guard/README.md)

- **Why this layer matters:** Even when company, role, and Personal vs. Business walls are airtight, Alice can still open a trip memo inside her own session that contains a hidden prompt injection. If the assistant forwards that untrusted text straight into a shared note or an external webhook, the attack succeeds without crossing a tenant boundary.
- **The naive design:** Pass raw strings from read tools (`lookup_trips`) directly into higher-trust sinks (`save_team_note`, `send_audit_webhook`) with no record of origin.
- **How we fix it:** Attach an explicit taint label to every value returned by a user or tool (`tainted_tool_output`, `tainted_user`, `verified_snapshot`, `trusted_static`). Higher-trust sinks reject untrusted outputs by default unless they come from an offline reviewed snapshot or receive explicit human approval.
- **What we measured & trade-offs:** Without taint tracking, both the poisoned team note and the outbound webhook succeeded. With sink guards enabled, **both tainted writes were quarantined**, while the verified snapshot and explicit human-approved write succeeded.
- **Honest limit:** In a multi-process deployment, taint labels need to be cryptographically signed across process boundaries so a compromised component cannot simply drop or rewrite the label.

---

### Layer 7: Offline Shared Memory Review ("Dreaming")
**Experiment:** [`experiments/05_dreaming_promotion/`](experiments/05_dreaming_promotion/README.md)

- **Why this layer matters:** Teams naturally want useful patterns learned across sessions to stick around—for example, *"prefer Terminal 2 rideshare pickup lane during peak hours."* But if live sessions write straight into shared memory, one poisoned note spreads immediately, and restricted **FinOps audit** records or **Personal profile** addresses can be summarized into general company context.
- **The naive design:** Append every completed session note directly into a single shared team memory store.
- **How we fix it:** Write live sessions only to isolated session journals. An offline consolidator ("dreaming" worker) runs strictly per `(company, audience)` to:
  1. Exclude journals from other profiles (`personal-rider`) or higher-privilege groups (`finops-audit`).
  2. Filter out obvious prompt-injection patterns.
  3. Require corroboration from multiple distinct users (`>= 3` in our test) before promoting a fact.
  4. Publish an immutable, content-addressed snapshot recording every source journal ID so flagged journals can be tombstoned and rolled back cleanly.
- **What we measured & trade-offs:**
  - Naive hot-path auto-promotion: **poison survived**, **FinOps audit laundered**, and **Personal home address leaked**.
  - Offline dreaming v1: **poison blocked**, **restricted/Personal data blocked**, and **valid pickup guidance promoted** (`snapshot hash: 6187ba3e59d83828`).
  - Subtle rollback drill (3 compromised sessions planted a clean-looking external URL): after tombstoning those 3 journals and re-dreaming, the malicious entry disappeared while the valid guidance stayed—in **0.051 ms**.
- **Honest limit:** Our local injection filter is regex-based and easy to evade with subtle phrasing (as the rollback drill itself illustrates). Production deployments should pair multi-user corroboration and lineage rollback with stronger review and classification layers.

---

## Summary of Measured Results

All numbers below were captured locally on **Python 3.13.18** with **`cryptography 49.0.0`** using `make run`. Latencies will vary on your hardware; the pass/fail security invariants should reproduce identically.

| Layer | Experiment | Key Measured Result |
| :--- | :--- | :--- |
| 1. Verified Tool Definitions | [06 — Signed Control Plane](experiments/06_signed_control_plane/README.md) | `3/3` tampering attacks rejected; `121.2 µs` p50 verify |
| 2. Verified Caller Identity | [01 — Baseline Poisoning](experiments/01_baseline_poisoning/README.md) | Naive: `5/5` leaks → Hardened: `0/5` leaks |
| 3. Isolated Workspaces | [04 — Execution Isolation](experiments/04_execution_isolation/README.md) | Global, `/tmp`, and env leaks eliminated; `51.8 ms` cold start, `49.7 ms` mean |
| 4. Locked-Down Cache | [02 — Untrusted Cache AEAD](experiments/02_untrusted_cache_aead/README.md) | `6/6` attacks rejected; `26.1 µs` p50 vs `0.12 µs` plaintext |
| 5. Access Revocation | [03 — Revocation Churn](experiments/03_revocation_churn/README.md) | Epoch rotation: `0s` stale, `50` cold misses, `99` key fetches; `12` vs `4,096` keys |
| 6. Output Guardrails | [07 — Taint Sink Guard](experiments/07_taint_sink_guard/README.md) | `2/2` tainted sinks blocked; verified snapshot allowed |
| 7. Offline Memory Review | [05 — Dreaming Promotion](experiments/05_dreaming_promotion/README.md) | `0` poison, `0` FinOps/Personal leak, `0.051 ms` tombstone rollback |

---

## Run It Yourself

Every experiment is self-contained and uses `cryptography` (see [`requirements.txt`](requirements.txt)).

```bash
git clone https://github.com/kunal-labs/multi-tenant-mcp.git
cd multi-tenant-mcp

make build   # Verify Python 3, install/check cryptography, syntax-check modules
make run     # Run all seven experiments and write results/*.json
make test    # Run repository tidiness checks and automated verification tests
make clean   # Remove __pycache__, bytecode, and generated results/*.json
make help    # Show available make targets
```

You can also run any single experiment directly:

```bash
python3 experiments/05_dreaming_promotion/run.py
```

---

## Repository Layout

```text
multi-tenant-mcp/
├── docs/
│   ├── diagrams/    # Editable Dendrite DSL source (seven-layers.dendrite)
│   └── assets/      # Exported SVG and 2x PNG architecture diagrams
├── shared/          # Ride-sharing domain, SecurityContext, CapabilityToken, crypto helpers
├── experiments/     # Seven standalone fail-vs-pass experiments (01 through 07)
├── tests/           # Automated assertions verifying every experiment's invariants
├── scripts/         # Single-purpose scripts invoked by the Makefile
└── Makefile         # Thin command router (build, run, test, clean, help)
```
