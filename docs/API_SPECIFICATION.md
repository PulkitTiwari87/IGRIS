# IGRIS AI: API Specification

**Status:** Approved by founder 2026-12-27. The proxy and web guard are built, with decoys and canaries (M2, M3). Automatic revocation and blocking are built (M4). The console is built (M5). Explanations are planned (M6). The command line can still do the same decisions (`python -m igris --help`).
**Date:** 2026-12-27

IGRIS has three interfaces on separate local ports. Port numbers are configurable.

| Interface | Default address | Used by |
|---|---|---|
| Proxy | `http://127.0.0.1:8100` | Agents |
| Web guard | `http://127.0.0.1:8300` | Visitors to the test web app |
| Console | `http://igris.localhost:8200` | Analyst's browser |

There is no public JSON API in Stage 1. One will be designed when an integration needs it.

## Proxy

### `POST /mcp`

Accepts MCP messages over Streamable HTTP. The exact message format follows the [MCP specification](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md) through the official SDK.

**Authentication:** `Authorization: Bearer <IGRIS agent token>` on every request.

| MCP operation | Stage 1 behaviour |
|---|---|
| Server discovery | Identifies the proxy and offers tools only |
| `tools/list` | Approved real tools plus decoys, in a stable order |
| `tools/call` | Processed as described in the [architecture](ARCHITECTURE.md#how-a-tool-call-works) |
| Resources, prompts and other features | Not offered |

Older MCP clients are supported as far as the SDK allows; see the [M0 results](DECISIONS/README.md#m0-results). Several calls packed into one request are refused.

### What the agent sees when something is refused

| Situation | Response |
|---|---|
| Token missing, unknown, expired or revoked | HTTP 401 with no detail about which |
| Unknown, unapproved or changed tool | "Tool unavailable" |
| Canary value found | "Tool unavailable". The next request gets 401 |
| Request too large | HTTP 413 |
| Request not finished in time | HTTP 408 |
| Too many requests | HTTP 429 |
| Event cannot be saved | "Service unavailable"; no result is returned |
| Upstream server fails | "Tool failed"; internal details are not included |

Messages never mention decoys, canaries or incidents.

## Web guard

Accepts ordinary HTTP requests and forwards them to one configured test web app. Decoy paths are answered by IGRIS. WebSockets and file uploads are not supported in Stage 1.

| Situation | Response |
|---|---|
| Normal request | The web app's own response |
| Decoy path | A fixed, ordinary-looking response, with a unique canary where a credential appears |
| Canary in a login form or authorization header | The same answer as a normal failed login. Later requests get 403 while blocked |
| Canary anywhere else in the request | HTTP 403; does not count as use |
| Login submitted from another site | HTTP 403; no block |
| Blocked address | HTTP 403 with a generic message |
| Request too large | HTTP 413 |
| Too many requests | HTTP 429 |
| Event cannot be saved | HTTP 503 |
| Web app fails, is too slow or sends too much | HTTP 502 without internal details |
| Request not finished in time | HTTP 408 |
| Address that is not a plain path | HTTP 400 |
| Method other than GET, HEAD, POST, PUT, PATCH, DELETE or OPTIONS | HTTP 405 |

Responses never mention decoys, canaries or incidents. The guard does not need a login of its own, because visitors are anonymous.

The web app receives the visitor's address in `X-Forwarded-For`, set only by the guard, and the guard's credential in `X-IGRIS-Guard`. Anything a visitor sends in those headers is removed, and so are `X-Original-URL`, `X-Rewrite-URL` and `X-Custom-IP-Authorization`.

The guard answers failed canary logins itself, so `login_paths` and `login_failed` in `igris/settings.py` must match the web app. `IGRIS_LOGIN_PATH` takes one address, or several separated by commas. The defaults match the lab app.

### Limits

Starting guesses, set in `igris/settings.py`: 50 requests per second for each agent or address after a burst of 100, requests up to 256 KB, tool results up to 1 MB, web pages up to 10 MB, and 30 seconds for each reply.

## Console

All pages except login and the two static files require an analyst session. The console listens on 127.0.0.1 but answers only to the name `igris.localhost`, which browsers send to the same computer. ADR-022 explains why. `http://127.0.0.1:8200` redirects there.

Every `POST` must carry the console's own `Origin` and a valid anti-forgery token. Login has no session yet, so it relies on `Origin` alone.

A session lasts 8 hours at most. It ends earlier on logout, when the password changes or when IGRIS restarts. Set the password with `python -m igris password`.

### Pages

| Method and path | Purpose |
|---|---|
| `GET /login` | Login form |
| `GET /?show=<filter>` | Open incidents and recent events: `all`, `agents`, `web` or `decoys` |
| `GET /events?after=<id>` | Newer events and the current summary, used every 3 seconds by the main screen |
| `GET /incidents` | All incidents |
| `GET /incidents/<id>` | Timeline, evidence, explanation and decisions |
| `GET /incidents/<id>/export` | One incident and its events as JSON (optional feature) |
| `GET /tools` | Tool definitions, changes and approval status |
| `GET /agents` | Agents and token status |
| `GET /blocks` | Active and past web blocks |

### Actions

| Method and path | Input | Effect |
|---|---|---|
| `POST /login` | `password` | Starts a session |
| `POST /logout` | none | Ends the session |
| `POST /incidents/<id>/approve` | `note` (optional) | Revokes the agent's token, or blocks the web address for 15 minutes |
| `POST /incidents/<id>/reject` | `note` (required) | Dismisses the incident |
| `POST /incidents/<id>/explain` | none | Sends the evidence to the LLM and saves its explanation, within limits. The reply waits for the answer |
| `POST /tools/<id>/approve` | `definition_hash` | Approves exactly the definition shown |
| `POST /tools/<id>/reject` | `definition_hash` | Keeps the tool blocked |
| `POST /agents` | `id`, `expires_in_hours` | Creates an agent and shows its token once |
| `POST /agents/<id>/revoke` | `reason` | Revokes the token |
| `POST /blocks/<id>/undo` | `note` (optional) | Ends the block immediately |

Approve and reject on an incident apply to agent and web incidents. Tool-change incidents are decided on the tools page.

| Response | Meaning |
|---|---|
| 200 | Success for `POST /agents`, whose reply shows the new token once |
| 303 | Success; the browser is sent to the updated page |
| 400 | Invalid input |
| 401 | Wrong password, or no session when asking for events |
| 403 | Missing or invalid anti-forgery token, wrong Origin, or another host name |
| 404 | Not found |
| 409 | Already decided, or the tool definition changed since it was displayed |
| 413 | Form larger than 16 KB |
| 429 | More than five login attempts at once, or one every 12 seconds after that |
| 502 | No explanation; the page says why, and the incident is unchanged |
| 503 | The event store is unavailable, so nothing was changed |

## LLM explanation format

IGRIS sends redacted events from one incident and accepts only this structure:

```json
{
  "summary": "Short plain-language description",
  "observed": [{"text": "What the events show", "events": [35, 37]}],
  "inferred": [{"text": "What this may mean", "events": [36, 37]}],
  "unknown": ["What the evidence cannot show"]
}
```

At most 40 events are sent. With them go the true totals for the incident's agent or visitor: how many events of each type IGRIS recorded from the first one in the timeline until now, and how many events were left out. The totals can therefore include activity after the incident. Only counts are sent for it. One refusal event can stand for several attempts. IGRIS does not check that the explanation states these numbers correctly.

- Every `observed` and `inferred` item must cite at least one event.
- Every cited event must be one of those that were sent.
- Any other key, an answer over 20,000 characters, or more than 12 items in a list is refused.
- Confidence, status and actions are not accepted from the LLM.
- Text is displayed as plain text and labelled as AI-generated.

These checks prove that cited events exist. They do not prove that the LLM described them correctly, so the evidence is always shown beside the explanation.
