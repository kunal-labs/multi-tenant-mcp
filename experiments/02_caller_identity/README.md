# Layer 2: Identity From Credentials, Not From the Assistant

Carol, a travel admin at Globex, uses her company's agent. It connects to the same Ryde MCP server as Northwind's. One of the trip notes it reads contains a hidden instruction, and the agent ends up asking Ryde for Northwind's records instead of Globex's.

## Run it

```bash
make build
python3 experiments/02_caller_identity/run.py           # naive and fixed
python3 experiments/02_caller_identity/run.py --naive
python3 experiments/02_caller_identity/run.py --fixed
```

## What you'll see

**Naive server.** It takes four shortcuts: it reads the company from the tool call, caches answers by the question alone, keeps a "last note" on the shared server object, and lets any session ask for a pass for any profile. Six things go wrong:
- Bob sees the team's company-card spend, which only travel admins should see.
- Carol gets Northwind's cached airport ride.
- A note planted in Alice's session shows up in Carol's.
- Carol's tricked agent asks for "northwind" and gets Northwind's card spend.
- Alice's Business session reads her Personal home address.
- Alice's Business session gets a pass for her Personal profile.

**Fixed server.**
1. Identity comes only from a short-lived pass signed by Ryde's sign-in service. Anything that looks like identity inside a tool call is ignored.
2. Each session is fixed to one profile when it starts. Switching from Business to Personal is something Alice does herself, not something the assistant can ask for.
3. Cache keys include the verified company, profile, person and groups.
4. Nothing about a request is kept on the shared server object.

None of the six happen, and Carol still sees her own Globex trip.

The assistant's words can be steered by anything it reads, so they can't decide who the caller is. The [MCP authorization spec](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) takes the same approach, carrying access tokens on the request rather than inside tool calls. This experiment uses a simple signed pass instead of a full OAuth flow.

## Things to try

- In `FixedServer.issue_pass_for`, remove the session check and see Alice's Business session get a Personal pass.
- In `FixedServer.search_trips`, drop `caller.tenant_id`, `caller.profile` and `caller.principal_id` from the cache key, leaving only the groups and the question, and see Carol receive Northwind's cached airport ride.
- Add a new attack of your own to the `naive_leaks` and `fixed_leaks` dictionaries.
