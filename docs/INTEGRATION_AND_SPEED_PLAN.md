# IGRIS AI: Integration and Speed Plan

**Status:** Proposed. Nothing here is built or approved.
**Date:** 2027-01-02

Goal: put IGRIS in front of a real website and real agents, and make it faster. M7 is still open (the README test), so none of these phases has started. Phases that change an accepted decision say so.

## 1. Where the time goes

Measured on one Windows laptop with `python -m lab.measure speed`, on commit `40f01fb` with uncommitted changes. One run.

| Added time, 95th percentile | One at a time | 20 at once | Existing target |
|---|---|---|---|
| Web page | 1.2 ms | 50 ms (3 to 12 ms in M7) | under 5 ms, one at a time |
| MCP call | 9.3 ms | 197 ms | under 100 ms, one at a time |

- Both existing targets are met. There is no target under load.
- The web figure under load varies too much to use as a baseline.
- One proxied tool call sends **4 requests** to the real MCP server: `server/discover`, `tools/list`, `server/discover`, `tools/call`. A direct call sends 1.
- A profile of the whole lab process (load generator, lab servers and IGRIS together) spent about 2% of its time in IGRIS's own Python and 2% in SQLite. The rest includes the HTTP and MCP libraries and the event loop, for all of those parts together. It does not show IGRIS's share.

### Separate-process measurement (first part of P1)

`python -m lab.bench` runs IGRIS, each lab server and the load generator as separate processes. Three runs on 2027-01-02, same laptop (20 logical processors), commit `40f01fb` with uncommitted changes.

| Traffic, 20 requests in progress | MCP call | Web page |
|---|---|---|
| Requests per second through IGRIS | 134 to 148 | 487 to 869 |
| Requests per second without IGRIS | 1,135 to 1,211 | 1,194 to 2,530 |
| Added time, 95th percentile | 157 to 170 ms | 24 to 51 ms |
| IGRIS processor time for each request | 6.6 to 7.2 ms | 1.0 to 1.8 ms |
| Processor cores IGRIS kept busy | 0.96 to 0.97 | 0.85 to 0.87 |

- **One processor core is the limit.** IGRIS stays near one of the 20 cores; the load generator stayed well below one.
- At 100 MCP calls in progress, throughput stayed at 133 to 135 per second and added time rose to 0.8 to 0.9 seconds.
- MCP runs agree closely. Web runs differ by up to twice, so a web comparison needs more runs.
- In one profiled run of the IGRIS process (mixed MCP and web load), IGRIS's own Python was about 4% of busy time and SQLite about 5%. Most of the rest was the HTTP and MCP libraries and the event loop.
- Fewer requests to the MCP server (P2) should lower the 7 ms. This is not yet measured.

For P5, the time is inside the IGRIS process, mostly in libraries that a Rust request path would replace. The other condition, missing the target, cannot be judged until a target is set.

P1 is not finished: the load target is open, and nothing is measured on the deployment system.

## 2. Phases

Sizes compare phases with each other. They are not time estimates.

| Phase | Work | Size | Changes a decision |
|---|---|---|---|
| P1 | Fair benchmark and targets | S | No |
| P2 | Fewer requests to the MCP server | S to M | ADR-019 |
| P3 | Integration with a real site | M | No; extends the deployment plan |
| P4 | Concurrency | M | ADR-007, if more than one process |
| P5 | Rust request path, only if P1 to P4 miss the target | L | ADR-007, ADR-018 |

P2 and P3 can be built independently after P1.

### P1: Fair benchmark
Run the load generator, both lab servers and IGRIS as separate processes, on the system it will be deployed on. Record requests per second and added time at 1, 20 and 100 at once, and CPU use of the IGRIS process alone. Profile IGRIS only.

**Done when:** three runs agree closely enough to compare two versions, and the founder has set a load target.

### P2: Fewer requests to the MCP server

| Step | Requests per call | Security effect |
|---|---|---|
| a. Use one session for the check and the call | 3 | None expected. A changed tool is still blocked on the very next call |
| b. Also remember the server's discovery answer | 2 | A restarted or upgraded server must be noticed and discovered again |
| c. Also remember the tool list for a few seconds | 1 | **Weakens ADR-019:** a changed tool could be called until the cache expires |

**Step a is built (2027-01-02).** All 366 tests pass, including a new one that counts the 3 requests. The old and new proxy were benchmarked alternately, four times each, while the laptop was also doing other work:

| MCP calls, medians of 4 runs | Old | New |
|---|---|---|
| IGRIS processor time, 20 in progress | 8.4 ms | 7.3 ms |
| IGRIS processor time, 100 in progress | 9.8 ms | 7.7 ms |
| Calls per second, 100 in progress | 99 | 125 |

The new proxy was better in all four pairs at 100 in progress, and in three of four at 20. The runs vary too much to give a reliable size for the gain.

Do a, then b. Do c only if the target still fails and the founder accepts the window. Older MCP servers need a longer handshake than the lab's and are not measured.

**Done when (internal):** the request count is tested, the changed-tool tests still pass, and P1 is run again.
**Foreign side:** no change; measure it again so the shared process has not slowed it.

### What may be cached

| Item | Cache? | Why |
|---|---|---|
| Web pages and tool results | Never | Content can be private to one visitor or agent, and a cached reply would skip its event |
| Token and block checks | Never | Revocation and blocking must take effect at once |
| Decoy pages and decoy answers | Never | Each one with a credential carries a unique canary (ADR-011) |
| MCP discovery answer | Yes (P2b) | Rarely changes |
| MCP tool definitions | Only with approval (P2c) | See above |

A CDN or web server in front of IGRIS could cache a real site's static files. IGRIS would then not see or count those requests.

### P3: Integration with a real site

Proposed layout, on one server:

```text
Internet ──HTTPS──► TLS web server (Caddy or nginx) ──► IGRIS (127.0.0.1) ──► your app and MCP server
Analyst  ──tunnel─► console (never public)
```

IGRIS can keep listening on `127.0.0.1`, so its ports need not be opened.

| Change | Where |
|---|---|
| Setting for the public address, used for the `Host` sent to the app and for the cross-site check | `guard.py`, lines 58 to 61 |
| Setting for one trusted front server. Only from it, read the last `X-Forwarded-For` address; from anyone else, ignore the header | `guard.py`, line 100 |
| Check that the proxy accepts agents arriving under a public name. Not yet tested | `proxy.py` |
| Safest saving (`synchronous=FULL`, slower), stricter limit for large requests, private decoy lists | Already listed as needed before a pilot |
| Run as a service, with backups and a health check | New |
| Example snippets that refuse requests without `X-IGRIS-Guard` | Documentation |

Tests must show that a visitor cannot forge their address, dodge a block or block someone else. Any other program on the same server could pose as the front server, so the server must be dedicated.

**Still not covered:** WebSockets, file uploads, streaming replies, several apps or MCP servers, agents' own built-in tools, and an API for sending alerts elsewhere. Each is separate work.

**Also needed before real data:** replacing the rule "synthetic data only" (ADR-023), closing redaction gaps, legal advice and data protection. Speed work does not remove these.

**Done when:** a copy of a real site and a real MCP server, with invented data, work through the layout, and all three scripted attacks are detected there.

### P4: Concurrency

Only if P1 shows that one processor core is the limit. Running the web guard and the proxy as two processes, so that one cannot slow the other, is the cheaper first step; both would write the same SQLite file, which allows one writer at a time. Several copies of either would also split the rate limits, the R4 and R6 counts (ADR-021) and the console sessions, and so need shared counters and probably PostgreSQL (ADR-007 names several writers as the point to move).

### P5: Rust

- A Rust **extension** for IGRIS's own logic is unlikely to be worth it: it can only speed up IGRIS's own code, which is a small part of the profile.
- A Rust **request path** that replaces `guard.py` and `proxy.py` could help under load. The console and explainer would stay in Python.
- The price: the security rules on the request path are rewritten, their tests must be proved again, and the MCP proxy no longer rests on the official Python SDK (ADR-018 chose that over a custom proxy). ADR-007 suggested Go, not Rust, for this case.

**Gate:** start only if P1 to P4 miss the load target and the profile shows the time is inside the IGRIS process. First a throwaway web guard in `spikes/`, compared under P1. Continue only if it meets the target that Python misses.

## 3. Decisions for the founder

1. **Where will it run?** One Linux or Windows server. This plan assumes one server.
2. **What load must it carry?** Requests per second, and how much added time is acceptable.
3. **May the tool list be cached (P2c)?** Recommended: no, unless the target needs it.
4. **Rust:** accept the gate above, or start the rewrite regardless of the numbers.
5. **Order:** P3 before P2 if the first real user matters more than speed.
