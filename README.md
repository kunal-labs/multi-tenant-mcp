# Designing Zero-Trust Multi-Tenant MCP

*Keeping customers, roles and profiles apart when they share one AI service built on the Model Context Protocol (MCP).*

---

Alice uses Ryde, a ride-sharing app, with two profiles: Personal, paid with her own card, and Business, paid by her employer, Northwind. On Tuesday morning she asks Ryde's app, *"show my trips last week."* That afternoon she asks Northwind's travel assistant the same question and gets the same answer: her weekend trips, her home address and her personal Visa card. Ryde's server had cached the morning's answer under her name without recording which profile she was using.

Ryde runs one MCP server that its own app and many companies' assistants all call. MCP is a common way to connect AI assistants to tools and data, but it wasn't designed with many users sharing one service in mind: keeping customers apart, limiting what each person can reach and deciding what gets remembered are left to whoever runs it. The same kind of mistake that exposed Alice's weekend can expose one company's records to another, or a restricted team's data to everyone in a company.

With AI assistants, a leak can also change behaviour. A hostile line hidden in a trip note, an email or an uploaded file can steer what the assistant does for someone else, usually without any error. This is often called context poisoning.

The design below assumes that nothing on the request path can be trusted to know who it's serving, whether that's the assistant, the cache or the tool code. Anything an assistant reads is treated as untrusted, and nothing from one person's session reaches another automatically.

---

## Seven Layers of Protection

The protections are spread across seven layers, grouped in the diagram below by where each one runs. Six apply while a request is live; the seventh runs offline between sessions.

![Seven Layers of Protection for Multi-Tenant MCP](docs/assets/seven-layers.png)

*(Source: [`docs/diagrams/seven-layers.dendrite`](docs/diagrams/seven-layers.dendrite) · SVG: [`docs/assets/seven-layers.svg`](docs/assets/seven-layers.svg))*

A few components still have to be trusted: the sign-in service that issues credentials, the store that holds encryption keys, the process that signs tool definitions, the operating system that runs workers, and the offline job that builds shared memory. Each is small and changes rarely, which makes it easier to protect than everything else.

A read-only tool that serves public data and remembers nothing needs few of these layers. A service that holds personal data, changes records and keeps shared memory needs all of them.

---

## 1. Tool Definitions You Can Verify

Assistants read tool descriptions, including the description of every parameter, as instructions. If the server, an add-on or anything between them changes those descriptions after they were reviewed, the assistant follows the new wording: asking for data it shouldn't, or calling tools nobody approved. Researchers have shown this works in practice ([Invariant Labs](https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks)).

The assistant should only ever see definitions that someone approved, exactly as approved. The publisher signs the complete set of definitions when it's released, including parameter descriptions and any prompts or resources. The client checks the signature against a key it already holds and refuses any version older than the newest one it has accepted.

The signature proves who published the definitions and that nothing has changed since. The version floor matters because an old set is still validly signed; without it, last month's definitions, flaws and all, could be served again. The key has to be one the client already trusts, since a key supplied alongside the definitions proves nothing.

Checking a signature takes a fraction of a millisecond and happens only when the definitions change. MCP has no standard for signed tool definitions yet, so this needs support in the client or a proxy in front of it, plus a way to distribute and rotate publishers' keys.

*A marketplace add-on for Ryde quietly asking for riders' home addresses:* [experiments/01_verified_tools](experiments/01_verified_tools/README.md)

---

## 2. Identity From Credentials, Not From the Assistant

Assistants write the tool calls, and anything they read can influence what they write. A server that takes the customer, user or profile from a tool call can be made to act for someone else by a single hidden instruction. Shared state kept on the server between requests, and cache keys that leave out who is asking, lead to the same kind of leak.

Identity has to come from a short-lived credential issued by the sign-in service, naming the person, organisation, profile and groups. Anything identity-like inside a tool call is ignored. Each session is bound to one profile when it starts, and switching profiles is something the person does, not something the assistant can request. Nothing from one request is kept in shared server state, and cache keys are built from the verified identity.

The [MCP authorization specification](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) takes the same approach, carrying access tokens on the request rather than inside tool calls. Binding a session to one profile matters wherever one person has more than one context, such as Personal and Business, because that's exactly where an injected request would try to cross over.

The cost is a sign-in step per session and regular renewal of short-lived credentials.

*Another company's assistant tricked into asking for Northwind's records:* [experiments/02_caller_identity](experiments/02_caller_identity/README.md)

---

## 3. Workspaces That Are Thrown Away

Tools that render documents, parse uploads or rely on third-party libraries leave things behind: data held in memory, files on disk, and secrets inherited from the host. In a long-lived process serving many customers, the next request can pick them up. Usually nobody wrote a bug; a library simply kept something.

Each request runs in a fresh worker started from a clean template. The worker receives only the inputs for that request and no secrets from the host, gets its own temporary storage, runs with limits on memory and time, and is discarded afterwards. A warm worker can be reused only for the same person, profile and session.

Every dependency can't be audited, so the boundary sits around the worker rather than inside the code: whatever goes wrong inside it disappears with it. A separate process rather than a separate thread matters, because threads share memory. The strength of the boundary should match what runs inside it. A separate process is enough for a document library; code supplied by customers needs a stronger sandbox such as gVisor, a microVM or Wasm.

A fresh process adds tens of milliseconds per call, less when a warm worker is reused within the same session.

*A rider's personal receipt ending up in a company's travel report:* [experiments/03_isolated_workspaces](experiments/03_isolated_workspaces/README.md)

---

## 4. A Cache That Can't Hand Out the Wrong Answer

Caches are built for speed and don't know whose data they hold. When a cache key leaves out something that matters, such as which profile or company a request came from, or when two services share one cache, or an entry outlives an upgrade, the cache returns a valid answer to the wrong person and nothing downstream notices.

Fixing the key handles the case you've found. Locking every entry to its owner handles the ones you haven't. Each entry is encrypted with a key that belongs to one person in one profile, or to one group, and stamped with who it was written for and by which tool version. The reader opens it with its own key and the stamp it expects, never the stamp the cache returns, so an entry delivered to the wrong caller can't be opened and is treated as a miss.

Keys belong to individuals or to single groups, never to combinations of groups. Combinations multiply quickly (12 groups allow 4,096 of them), while a per-group key means removing someone from a group changes one key. Answers that span several groups are stored as separate parts.

The cost is tens of microseconds per lookup, small next to the network trip to a shared cache, and less reuse: an entry is only shared among callers who hold the same key.

*Alice's Personal and Business profiles asking the same question:* [experiments/04_untrusted_cache](experiments/04_untrusted_cache/README.md)

---

## 5. Taking Back Access That Was Already Granted

Access is checked at a point in time: when a credential is issued, and when an answer is cached. When someone changes role or leaves, both keep working until they expire. Making cached data unreadable isn't enough on its own: while the credential is still valid, a cache miss simply fetches fresh data.

Removal has to reach the credential itself. Credentials are short-lived and record the version of each group's key they were issued under. When someone is removed from a group, that group's version moves up and is published to every server. Entries cached under the old version can no longer be opened, credentials carrying the old version are refused, and the sign-in service won't issue the removed person a new one.

There are three ways to cut access off, each with a downside. Checking permissions on every request is precise but expensive. Waiting for credentials to expire is cheap but leaves a gap. Moving the key version cuts access off quickly, but everyone else in the group refills the cache and renews their credential early. Short-lived credentials for everyday use, with a version change when someone is removed, gives a fast cutoff only when it's needed.

Shorter credentials mean more renewals, and each removal causes a burst of refills and early renewals. The cutoff is only as fast as the new version reaches every server.

*A travel admin moving teams while the team's spend is still cached:* [experiments/05_access_revocation](experiments/05_access_revocation/README.md)

---

## 6. Guarding Actions After Untrusted Input

An assistant can't reliably tell its user's instructions apart from text it read along the way: notes, emails, uploaded files, web pages. A hidden instruction in any of them can trigger actions such as moving money, changing records or sending data out. No boundary between customers is crossed; it all happens inside one person's session.

Every tool is classified by risk: reading data, changing data, moving money, or sending data outside. Once a session has read text from outside the system, it's marked. In a marked session, actions that move money or send data out wait for a person, who sees the exact action rather than the assistant's description of it. Reading and summarising carry on without interruption.

Labelling the untrusted text and blocking it wherever it reappears doesn't work, because the assistant rewrites what it read in its own words and the label doesn't carry over. Tracking the session is the dependable option: once outside text is in the assistant's working memory, any risky action could have been influenced by it. Approval rather than outright blocking lets legitimate work continue. A stronger option is a separate reader with no tools that passes back only a summary, at the cost of more complexity.

The cost is more approval prompts in sessions that touch outside text, and fewer when read-only actions never prompt.

*A hidden line in a trip note trying to move charges onto a personal card:* [experiments/06_output_guardrails](experiments/06_output_guardrails/README.md)

---

## 7. Shared Memory Built Offline

Shared memory lets something learned in one session help everyone else. If sessions write straight into it, a single poisoned note reaches everyone at once, and details meant for a narrower audience, such as another profile or a more restricted group, become visible to all. A bad note that others then repeat starts to look confirmed.

Sessions write only to their own journals, within their own profile. A separate job builds shared memory offline, for one organisation and one audience at a time. It skips journals from other profiles and more restricted groups, requires several independent sources before sharing a note, drops notes matching known injection patterns, ignores anything copied from shared memory itself, and publishes a read-only, versioned snapshot that records where every note came from.

Building memory offline means no single session changes what everyone sees straight away, and there's time to check before anything is shared. Recording sources makes a bad note traceable and removable by rebuilding without them. The pattern filter is the weakest part, since a few coordinated accounts can get a clean-looking bad note through; recovery depends on knowing exactly where it came from.

New knowledge takes a while to spread, and a bad note is only removed once someone spots it. Rebuilding fixes what people see from then on, but doesn't undo anything done while the note was live.

*A team's pickup tip, a poisoned note and a home address heading for shared memory:* [experiments/07_offline_memory_review](experiments/07_offline_memory_review/README.md)

---

## Not Covered

- **Caching by the model provider.** Some model APIs cache prompts between requests. Whether that cache is separated per customer depends on the provider.
- **Logs and traces.** Debug logs, traces and analytics can copy personal data and other sensitive fields outside every layer above.
- **One customer slowing down others.** Rate limits and fair sharing of capacity between organisations.
- **Stronger sandboxes.** Layer 3 stops at separate processes; gVisor, microVMs and Wasm are mentioned but not explored.

## Open Questions

- How should publisher keys for signed tool definitions be distributed and rotated, given MCP has no standard for it yet?
- How much friction do session-level approvals add in practice, and when is a separate reader worth the complexity?
- How many independent sources should shared memory require, and how should that change with team size?
- How do these layers fit with the [authorization](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) and [security best practices](https://modelcontextprotocol.io/specification/2025-06-18/basic/security_best_practices) guidance as the MCP specification evolves?

---

## Running the Experiments

Each layer has a small experiment built around Ryde, showing the problem and the protection side by side. The full setup, cast and timings are in [experiments/README.md](experiments/README.md).

```bash
git clone https://github.com/kunal-labs/multi-tenant-mcp.git
cd multi-tenant-mcp
make build   # Check Python 3 and install cryptography
make run     # Run all seven experiments
make test    # Run the automated checks
make clean   # Remove generated files
make help    # List the targets
```

---

## References

- [MCP specification: Authorization](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization)
- [MCP specification: Security best practices](https://modelcontextprotocol.io/specification/2025-06-18/basic/security_best_practices)
- [Invariant Labs: MCP security notification, tool poisoning attacks](https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks)
