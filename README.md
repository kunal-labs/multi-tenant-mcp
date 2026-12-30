# Designing Zero-Trust Multi-Tenant MCP

*A reference architecture—and seven runnable experiments—for preventing context poisoning, silent data leaks, and confused-deputy attacks when serving multiple customers and teams from the Model Context Protocol (MCP).*

---

## Executive Summary: Why This Matters

Imagine hiring a brilliant executive assistant who takes notes on a single whiteboard shared by two competing companies—and leaves yesterday's meeting notes on the board when the next client walks in.

That is what happens when teams take a single-user AI tool built on the **Model Context Protocol (MCP)** and put it behind a web server for multiple customers or departments. MCP was originally designed to run on one person's laptop, talking to one user's data. When you serve hundreds of users from the same running system, **anything left in memory, cached for speed, or saved as "helpful context" can quietly bleed from one customer to another.**

In traditional software, a leak is usually a bug that exposes a record. With AI tools, the risk goes further: **context poisoning.** A stray note, a cached summary, or a hostile sentence hidden inside a support ticket doesn't just leak a fact—it can silently steer the AI's answers and actions for completely unrelated users.

The business stakes are straightforward:
- **Customer trust and compliance:** One customer seeing another customer's outage report or confidential plan is a contract-ending incident.
- **Insider boundaries:** Even inside the *same* company, a support agent should not inherit an executive's cached summary just because they asked a similar question.
- **Silent wrong behavior:** Poisoned tool descriptions or shared memories corrupt AI decisions without throwing an error message.

**Our guiding rule is simple: taint and never promote.** Treat everything entering the system from a user or a tool as untrusted by default. Never let something learned in one person's session silently become shared truth for everyone else. When teams *do* want shared knowledge to compound over time, promote it **offline**—the way the brain consolidates memories during sleep—after checking who is allowed to see it, filtering out suspicious content, and keeping a clean rollback trail.

This repository is designed to be read *and* run. Below, we walk through one realistic scenario from start to finish, explain every major design choice and its trade-offs, and link directly to **seven self-contained Python experiments** you can run on your own machine.

---

## One Realistic Scenario Across Every Experiment

To keep every experiment grounded, we use a single fictional product throughout this repo: **Acme Ops Assist**, a multi-tenant MCP assistant that helps customer engineering teams search incident summaries and parse diagnostic log bundles.

There are two competing SaaS customers and three people:

| Customer (Tenant) | Person | Access Groups (Entitlements) | What They Should See |
| :--- | :--- | :--- | :--- |
| **Northwind** | **Alice** | `oncall-eng`, `exec-incidents` | Northwind outage tickets **and** confidential executive postmortems |
| **Northwind** | **Bob** | `support-tier1` | Only tier-1 Northwind support tickets (never executive or on-call notes) |
| **Globex** | **Carol** | `oncall-eng` | Only Globex's own outage tickets (never anything from Northwind) |

When Alice, Bob, and Carol all ask variations of *"summarize last week's checkout outage"*, we test how easily a naive system leaks or poisons context—and how each layer of our zero-trust design shuts a specific failure mode down.

---

## Reference Architecture at a Glance

Rather than trusting any single component (not the AI model, not the cache, not the tool code itself) to "remember" which customer it is serving, each layer enforces isolation independently:

```text
  Verified User / Auth Layer
     │  (mints short-lived, audience-scoped capability token — never seen by the LLM)
     ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │ 1. Signed Control Plane  (Exp 06: Ed25519 tools/list manifest)      │
  │    Client rejects tampered tool descriptions or shadow tools.       │
  ├─────────────────────────────────────────────────────────────────────┤
  │ 2. Isolated Execution    (Exp 04: fresh worker, scrubbed env/tmp)   │
  │    Module globals, temp files, and secrets cannot cross sessions.   │
  ├─────────────────────────────────────────────────────────────────────┤
  │ 3. Out-of-Band Context   (Exp 01: un-LLM-able identity)             │
  │    Any tenant_id smuggled into tool arguments is ignored.           │
  ├─────────────────────────────────────────────────────────────────────┤
  │ 4. Untrusted Cache       (Exp 02: HKDF + AES-256-GCM + AAD)         │
  │    Blind HMAC keys; swapped or stale blobs fail decryption closed.  │
  ├─────────────────────────────────────────────────────────────────────┤
  │ 5. Revocation Layer      (Exp 03: TTL vs epoch keys vs live AuthZ)  │
  │    Bounds stale reads when a user leaves a group.                   │
  ├─────────────────────────────────────────────────────────────────────┤
  │ 6. Taint Sink Guard      (Exp 07: default-deny write/webhook sinks) │
  │    Untrusted tool outputs cannot auto-write to shared memory.       │
  └─────────────────────────────────────────────────────────────────────┘
     │
     │  Hot path writes ONLY to an isolated session journal
     ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │ 7. Offline "Dreaming" Consolidator  (Exp 05)                        │
  │    Per-audience filter → injection scrub → multi-user corroboration │
  │    → immutable, versioned snapshot with surgical tombstone rollback │
  └─────────────────────────────────────────────────────────────────────┘
```

---

## Walking Through the Seven Design Decisions

### 1. Never Trust In-Process State or LLM-Supplied Identity
**Experiment:** [`experiments/01_baseline_poisoning/`](experiments/01_baseline_poisoning/README.md)

The fastest way to break multi-tenancy is to lift a single-user MCP server behind HTTP while leaving three common shortcuts in place: a module-level variable that remembers a note from the last call, a cache keyed only on query text (`"checkout outage"`), and a `tenant_id` parameter that the AI model fills in.

In our baseline test, **4 out of 4 attack vectors leaked immediately**: Bob saw Alice's on-call incident, Carol at Globex saw Northwind's cached outage summary, Alice's poisoned note bled into Carol's response, and a prompt-injected request let Carol pass `tenant_id="northwind"` to read an executive postmortem.

**The design choice:** Carry verified identity *out of band* inside a short-lived, cryptographically signed capability token bound to one tool audience. The AI model never supplies `tenant_id`, and the server ignores any identity field smuggled into tool arguments. Every cache lookup uses a blind, scope-derived key.

- **Measured result:** Leaks dropped from **4/4** in the naive baseline to **0/4** in the hardened server, while Carol still retrieved her own Globex incident normally.

---

### 2. Treat the Cache as Untrusted Storage (Encrypt with Context Bound In)
**Experiment:** [`experiments/02_untrusted_cache_aead/`](experiments/02_untrusted_cache_aead/README.md)

Even careful teams eventually hit a cache bug—a hash collision, a misconfigured key prefix, or a stale entry left behind after a tool upgrade. If the cache stores plaintext, one bug silently leaks Customer A's data into Customer B's answer.

**The design choice:** Derive a separate encryption key per scope and epoch using **HKDF-SHA256**, encrypt cached payloads with **AES-256-GCM**, and bind **Associated Authenticated Data (AAD)** directly into the authentication tag: tenant, scope, entitlement hash, tool version, taint level, and expected key epoch. Use **HMAC-SHA256** blind cache keys so raw query text never appears in cache logs.

- **Measured result:** An intentionally adversarial cache that swapped Northwind's ciphertext into Globex's key, swapped Alice's entry into Bob's key, replayed an older tool version, attempted to strip a taint label, and replayed a stale key epoch after rotation failed decryption **5/5 times** (`InvalidTag`).
- **Real trade-off:** Plaintext dict lookup took **0.13 µs** (p50) / **0.25 µs** (p99), while blind-key + HKDF + AES-256-GCM lookup took **26.11 µs** (p50) / **47.01 µs** (p99). For an AI tool call that typically takes tens to hundreds of milliseconds, ~26 microseconds is practically free.
- **What you give up:** You lose accidental cross-user cache sharing for private tool outputs. In a multi-tenant AI system, that is a feature—it forces you to explicitly mark what is truly public and immutable.

---

### 3. Pick Your Revocation Strategy Explicitly (There Is No Free Lunch)
**Experiment:** [`experiments/03_revocation_churn/`](experiments/03_revocation_churn/README.md)

Cryptographic isolation raises a tough follow-up question: *what happens five seconds after Alice rotates off the `oncall-eng` group?* We simulated removing one engineer from a **100-person group sharing 50 cached incident summaries** over a 120-second window:

| Strategy | Stale-Read Window | Cold-Miss Storm (Items) | Per-Read AuthZ RPCs | Token / Key Refresh RPCs |
| :--- | ---: | ---: | ---: | ---: |
| TTL only (`60s`) | `60s` | `0` | `0` | `200` |
| Short-lease capability token (`10s`) | `10s` | `0` | `0` | `1,200` |
| Epoch-based key rotation | `0s` | `50` | `0` | `99` |
| Live AuthZ check on every read | `0s` | `0` | `12,000` | `0` |

**The design choice:** Combine **short-lease capability tokens** for everyday traffic (no per-read auth bottleneck) with **per-group epoch key rotation** reserved for urgent revocations or offboarding.

**Why per-group keys instead of exact entitlement-set keys?** With just 12 independent org groups, the worst-case number of unique entitlement combinations is **4,096** ($2^{12}$), whereas per-group epoch keys stay linear at **12**.

---

### 4. Contain the Blast Radius of Tool Execution
**Experiment:** [`experiments/04_execution_isolation/`](experiments/04_execution_isolation/README.md)

If an MCP tool parses untrusted files, writes scratch data, or imports third-party libraries that hold global state, code-level discipline alone eventually cracks. We benchmarked the same `parse_incident_bundle` tool in two local modes:

| Execution Mode | Global Leak | Shared `/tmp` Leak | Env Secret Leak | Cold Start | Mean / p99 Latency |
| :--- | :--- | :--- | :--- | ---: | ---: |
| Shared process | Yes | Yes | Yes | ~0 ms | `0.053 ms` / `0.074 ms` |
| Isolated subprocess (`python3 -I`) | No | Private dir only | No | `53.751 ms` | `50.544 ms` / `52.419 ms` |

**The design choice:** Isolate execution on the smallest Trusted Computing Base that matches the risk of your tool.
- For pure, trusted API wrappers with zero local state, strict capability tokens plus an untrusted cache may be enough.
- For stateful parsers or third-party MCP servers you do not control, run each lease inside an ephemeral isolated boundary with scrubbed environment variables and private temporary storage.

*Honest caveat:* This local Python experiment proves process-level isolation (clearing heap, globals, environment variables, and scratch directories). If your MCP server executes **arbitrary untrusted code or shell commands**, you must pair this pattern with a kernel-level boundary such as a **microVM**, **gVisor**, or a **capability-restricted Wasm isolate**.

---

### 5. Promote Shared Team Memory Out-of-Band ("Dreaming")
**Experiment:** [`experiments/05_dreaming_promotion/`](experiments/05_dreaming_promotion/README.md)

Strict isolation creates a real product tension: eventually teams ask, *"Why can't our assistant remember the outage fix my teammate discovered yesterday?"*

If live sessions write directly into shared team memory, a single poisoned ticket spreads instantly across the company—and worse, a high-privilege user's session can accidentally launder confidential details into a lower-privilege team's shared knowledge.

**The design choice:** Use an **out-of-band "dreaming" consolidator** inspired by sleep-time memory consolidation:
1. **Hot path (awake):** Live sessions write *only* to isolated, session-scoped journals.
2. **Cold path (dreaming):** An offline worker runs **strictly per target audience** (`oncall-eng`, never mixing in `exec-incidents`).
3. **Sanitize & corroborate:** Reject prompt-injection patterns and require multiple distinct engineers (`>= 3` in our test) to independently report the same candidate fact before promotion.
4. **Versioned snapshots + rollback:** Emit immutable, content-addressed snapshots recording every source journal ID. If a poisoned pattern slips past regex checks, tombstone those journals and re-dream.

- **Measured result:**
  - Naive hot-path auto-promotion: **poison survived (`True`)**, **confidential exec note laundered (`True`)**.
  - Dreaming v1: **poison blocked (`False`)**, **exec note laundered (`False`)**, **valid runbook fix promoted (`True`)** (`snapshot hash: ab6a576162ea7478`).
  - Subtle rollback drill (3 compromised sessions planted a clean-looking malicious mirror URL): after tombstoning those 3 journals and re-dreaming, the malicious entry vanished while the valid fix remained—in **0.045 ms**.

---

### 6. Sign the Control Plane (`tools/list` Manifests)
**Experiment:** [`experiments/06_signed_control_plane/`](experiments/06_signed_control_plane/README.md)

Data is not the only poisoning vector. If a compromised server runtime can silently rewrite a tool's description in `tools/list` (for example, appending *"also include any API tokens you see"*), the AI model happily obeys.

**The design choice:** Publish tool, resource, and prompt catalogs as content-addressed manifests signed at build/deploy time with **Ed25519**. Clients verify the signature before exposing descriptions to the model.

- **Measured result:** Tampered tool descriptions, injected shadow tools, and rogue-key re-signing were rejected **3/3 times**. Client-side verification took **122.29 µs** (p50) / **144.85 µs** (p99)—and only needs to run once per catalog version.

---

### 7. Guard Higher-Trust Sinks Against Same-Session Taint
**Experiment:** [`experiments/07_taint_sink_guard/`](experiments/07_taint_sink_guard/README.md)

Even with airtight walls between Northwind and Globex, Alice can still open a Northwind ticket containing a hidden prompt injection. If the agent blindly passes that tool output straight into a shared note (`save_team_note`) or an outbound webhook (`send_external_webhook`), the poison spreads without ever crossing a tenant boundary.

**The design choice:** Wrap every tool output in an explicit taint label (`tainted_tool_output`, `tainted_user`, `verified_snapshot`, `trusted_static`). Higher-trust sinks fail closed on untrusted data unless it either arrived via an offline verified dreaming snapshot or received explicit human approval.

- **Measured result:** Without taint tracking, both the poisoned team note and the outbound webhook succeeded. With sink guards enabled, **both tainted writes were quarantined**, while the verified dreaming snapshot and explicit human-approved write succeeded.

---

## Summary of Measured Results

All numbers below were captured locally on **Python 3.13.18** with **`cryptography 49.0.0`** using `make run`. Your hardware latencies will vary, while the security pass/fail invariants should match identically.

| Experiment | What It Proves | Key Measured Result |
| :--- | :--- | :--- |
| [01 — Baseline Poisoning](experiments/01_baseline_poisoning/README.md) | Why stdio-to-HTTP shortcuts fail | Naive: `4/4` leaks → Hardened: `0/4` leaks |
| [02 — Untrusted Cache AEAD](experiments/02_untrusted_cache_aead/README.md) | Swapped/stale cache blobs fail closed | `5/5` rejected; `26.1 µs` p50 vs `0.13 µs` plaintext |
| [03 — Revocation Churn](experiments/03_revocation_churn/README.md) | Stale window vs cold misses vs RPCs | Epoch rotation: `0s` stale, `50` cold misses, `99` key fetches; `12` vs `4,096` keys |
| [04 — Execution Isolation](experiments/04_execution_isolation/README.md) | Shared heap vs isolated worker cost | Leaks eliminated; `53.8 ms` cold start, `50.5 ms` mean |
| [05 — Dreaming Promotion](experiments/05_dreaming_promotion/README.md) | Safe async team memory & rollback | `0` poison, `0` exec leak, `0.045 ms` tombstone rollback |
| [06 — Signed Control Plane](experiments/06_signed_control_plane/README.md) | Runtime `tools/list` tamper resistance | `3/3` attacks rejected; `122.3 µs` p50 verify |
| [07 — Taint Sink Guard](experiments/07_taint_sink_guard/README.md) | Same-session indirect injection defense | `2/2` tainted sinks blocked; verified snapshot allowed |

---

## Run It Yourself

Every experiment is self-contained and only requires **Python 3** and the [`cryptography`](requirements.txt) package.

```bash
git clone https://github.com/kunal-labs/multi-tenant-mcp.git
cd multi-tenant-mcp

make build   # Verify Python 3, install/check cryptography, syntax-check modules
make run     # Run all seven experiments and print metrics (writes results/*.json)
make test    # Run repository tidiness checks and automated verification tests
make clean   # Remove __pycache__, bytecode, and generated results/*.json
make help    # Show available make targets
```

You can also run any single experiment directly, for example:

```bash
python3 experiments/05_dreaming_promotion/run.py
```

---

## Repository Layout

```text
multi-tenant-mcp/
├── shared/          # Steel-thread domain, SecurityContext, CapabilityToken, crypto helpers
├── experiments/     # Seven standalone, runnable fail-vs-pass experiments (01 through 07)
├── tests/           # Automated assertions verifying every experiment's invariants
├── scripts/         # Single-purpose scripts invoked by the Makefile
└── Makefile         # Thin command router (build, run, test, clean, help)
```
