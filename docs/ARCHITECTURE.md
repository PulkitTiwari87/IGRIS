# IGRIS AI: Stage 1 Architecture

**Status:** Approved by founder 2026-12-27. The foundation, proxy, web guard, decoys, rules, policy and console are built (M1 to M5). The explainer (M6) is built and was tried with a real LLM on invented incidents.
**Date:** 2026-12-27
**Builds on:** [PRODUCT_BRIEF.md](PRODUCT_BRIEF.md) and [THREAT_MODEL.md](THREAT_MODEL.md). IDs such as T8 refer to the threat model.

## Overview

Stage 1 is one Python application with one SQLite database. It has two entry points, the **MCP proxy** for internal agents and the **web guard** for foreign visitors, plus a separate console port. Both entry points share one event store, rule engine and policy.

```text
 Test agent ──► PROXY PORT ─► authenticate ─► record call ─► route
                                                             ├─► decoy (fixed response)
                                                             └─► real test MCP server
                                      record result ◄────────┘
                                            │
                                            ▼
                              SQLite ─► rules ─► incident ─► policy ─► revoke token
                                                    │           ▲
                                                    ▼           │ approve or reject
                                              LLM explainer     │
                                                    │           │
 Analyst ────► CONSOLE PORT ─► login ─► incident page ──────────┘
```

The web side feeds the same core:

```text
 Any visitor ─► WEB GUARD PORT ─► blocked? ─► record request ─► route
                                                                ├─► decoy page (fixed response)
                                                                └─► test web app
                                       record outcome ◄─────────┘
                                             │
                                             ▼
                      same SQLite ─► same rules ─► same incidents ─► policy ─► temporary block
```

## Components

| Component | Does | Must not do |
|---|---|---|
| **Proxy** (Sentinel) | Authenticates agents, merges real and decoy tools, forwards calls, records events | Pass the agent's token to the real server |
| **Web guard** (Sentinel) | Forwards visitors to one configured web app, records requests, enforces blocks | Forward to any other address, or trust a claimed source address |
| **Decoys** (Deception Lab) | Serve decoy tools and web paths, return fixed responses and issue canary values | Run commands, read files or use the network |
| **Rules** (Hunter) | Open incidents and build timelines from events | Call the LLM to decide anything |
| **Explainer** (Hunter) | Sends redacted evidence to an LLM and checks the cited event IDs | Hold tokens or call policy code |
| **Policy** (Command) | Decides, requests approval, revokes tokens and creates temporary blocks | Accept LLM output as an input |
| **Console** | Shows events and incidents, takes approvals | Render captured content as HTML |

These are modules in one codebase, not separate services.

## How a tool call works

1. Check the agent's token. Refuse it if unknown, expired or revoked.
2. Save a `tool.call` event, so that even a refused attempt leaves evidence. **If saving fails, refuse the call.**
3. Scan the tool name and arguments for canary values. If one is found, save `canary.used` and `tool.refused`, open an incident, revoke the token, and do not forward the call. A decoy call without a canary opens an incident that only recommends revocation.
4. Ask the real server for its tools. Decoys wait for this too, so that they behave like real tools.
5. Check that the tool is a decoy, or is approved and unchanged. If neither, save `tool.refused` and stop.
6. Otherwise, send it to the decoy or the real server.
7. Save a `tool.result` event. **If saving fails, withhold the result.** The real tool may already have acted, so the call stays visible as having no recorded result.
8. Check the token again before returning the result, in case it was revoked meanwhile.

## How a web request works

1. Take the source address from the network connection. Ignore forwarded-address headers.
2. If the address is blocked or over its rate limit, refuse the request.
3. Look for canary values in the whole request.
4. Save a `web.request` event. **If saving fails, refuse the request.** Form bodies are never saved.
5. If a canary was found, or a login came from another website, do not forward the request. Only a canary in a login form or authorization header counts as used ([ADR-020](DECISIONS/README.md)); it opens an incident and blocks the address within the limits.
6. Otherwise, serve the decoy or forward to the test web app. The visitor's `Forwarded`, `X-Forwarded-For`, `X-Forwarded-Host`, `X-Forwarded-Proto`, `X-Forwarded-Port` and `X-Real-IP` headers are never passed on, and neither are `X-Original-URL`, `X-Rewrite-URL` or `X-Custom-IP-Authorization` ([ADR-026](DECISIONS/README.md)). Other headers are.
7. Save a `web.result` event. **If saving fails, withhold the response.**

To limit storage during floods, repeated refusals from one address are saved as a count, at most once per second.

## How canaries work

- Calling the credential decoy creates a **unique fake value** and records which agent received it.
- If that value later appears in any call through the proxy, IGRIS knows where it came from.
- Web decoys work the same way, recording the source address that received the value.
- One canary table serves both channels. A web canary used in a tool call, or the reverse, appears in one incident.
- If a different agent uses it, both agents appear in the incident. Only the agent that used it is automatically revoked.
- The database stores a canary ID in events, not the value itself. The live value is kept in a separate table for matching.
- Matching is on the exact value. The web guard first undoes percent and JSON escapes, and reads Basic authorization. Values encoded in other ways, or split, are missed.

## Rules

| Rule | Opens an incident when | Policy result |
|---|---|---|
| R1 | A decoy tool is called | Medium confidence. Recommend revocation and wait for approval |
| R2 | A canary value appears in a monitored call | High confidence. Revoke the test token automatically |
| R3 | An approved tool's definition changes | Block the tool until reviewed |
| R4 | Within 10 minutes, one address visits a decoy config file or API route, visits any two decoy pages, or asks for three different sensitive addresses that do not exist | Medium confidence. Recommend a temporary block. A visit to decoy admin pages alone is only recorded, because staff look for those too |
| R5 | A canary value appears in a login sent to a named login address or to a decoy admin page, or in an authorization header | High confidence. Block that address for 15 minutes automatically, within the cap |
| R6 | One address exceeds a limit for request bursts, step-by-step record lookups or repeated failures | Medium confidence. Recommend a temporary block |

R4 to R6 limits are settings and starting guesses, to be adjusted after measurement. R6 follows behaviours listed in the [FBI advisory on ARTEX](https://www.ic3.gov/csa/2026/261113.pdf).

R1 followed by R2 for the same agent updates one incident instead of opening two. R4 or R6 followed by R5 for the same address works the same way. Details of counting and grouping: [ADR-021 and ADR-025](DECISIONS/README.md).

**Other parties:** the address or agent that *received* a reused canary is shown in the incident. It is never blocked or revoked automatically.

**Wording:** IGRIS reports "automated hostile behaviour" only when R6 supports it, and never claims a visitor is definitely an AI.

**Timeline:** the agent's events before and after the trigger, in recorded order. Results received shortly before the trigger are labelled **"preceding content"**, never "cause".

## Data and interfaces

- Events and their fields: [EVENT_SCHEMA.md](EVENT_SCHEMA.md)
- Tables, statuses and transactions: [DATA_MODEL.md](DATA_MODEL.md)
- Proxy and console endpoints: [API_SPECIFICATION.md](API_SPECIFICATION.md)

MCP no longer has protocol-level sessions, so IGRIS groups activity by agent token.

## Technology

Approved 2026-12-27. Packages were confirmed in [M0](DECISIONS/README.md#m0-results).

| Part | Choice | Reason |
|---|---|---|
| Language | Python 3.11 or later | One language for everything, with an official MCP SDK |
| MCP proxy | [Official MCP SDK](https://pypi.org/project/mcp/) 2.x | Supports the July 2026 protocol and serves older clients |
| Web guard and console server | Starlette with Uvicorn, and `httpx2` for forwarding | Small, and already installed by the MCP SDK |
| Database | SQLite, through the standard library | No server to run; enough for one lab process |
| Frontend | Server-rendered HTML (Jinja2), plain CSS and a little JavaScript | Enough for the Aegis-style dark design, without a separate frontend build |
| LLM | Hosted API | No GPU required; Claude, with Claude Code for our own testing (ADR-023) |
| Tests | pytest | Runs the threat-model tests |

PostgreSQL, Go, NATS, ClickHouse, OPA, Temporal, LangGraph, React and Next.js are deliberately left out of Stage 1. Reconsider a frontend framework in M5 only if the agreed screens need more interaction than plain pages can give.

## Threat coverage

| Component | Threats handled |
|---|---|
| Proxy | T1, T2, T3, T4, T14, T16 |
| Web guard | T14, T16, T17, T18, T21, T22, T24 |
| Tool approval page | T5 |
| Decoys | T9, T10, T23 |
| Explainer | T6, T7, T13, T14 |
| Policy | T6, T8, T19, T20 |
| Console | T11, T12 |
| Event store | T13, T15, T16 |

## Decisions

The reasons and trade-offs behind this design are in the [decision log](DECISIONS/README.md), mainly ADR-005 to ADR-016.

## Unproven parts

| Question | How we settle it |
|---|---|
| Can the MCP SDK forward another server's tools unchanged and add ours? | **Yes**, proven in [M0](DECISIONS/README.md#m0-results) |
| Can one Python process forward web traffic and save events within the 5 ms target? | **Yes for one request at a time**, measured in M0. Slower under heavy simultaneous load |
| Can the lab use several local source addresses on Windows? | **Yes**, proven in M0 |
| Will real attack agents touch web decoys? | Not answered in the MVP. The scripted attacker proves the mechanism only |
| Do real LLM agents call the decoys during normal work? | The 50 benign runs |
| Does the poisoned document reliably mislead a real agent? | Reported runs; the scripted agent proves detection separately |
| Is the timeline more useful than a plain alert? | Show it to potential users |

The fallback, a custom HTTP proxy that handles MCP messages directly, is not needed.
