# IGRIS AI: Security Model

**Status:** Approved by founder 2026-12-27. Controls for tokens, events, blocks, tool approval, the proxy, the web guard, decoys, policy and the console are built (M1 to M5); LLM controls are planned.
**Date:** 2026-12-27

The [threat model](THREAT_MODEL.md) says what could go wrong. This document sets the rules IGRIS must follow. IDs such as T8 refer to the threat model.

## Who can do what

| Action | Agent | LLM | Rules | Analyst |
|---|---|---|---|---|
| Call approved tools | Yes | No | No | No |
| Read events and incidents | No | Redacted extract only | Yes | Yes |
| Open an incident | No | No | Yes | No |
| Revoke a test token | No | No | After canary use only | Yes |
| Block a web address temporarily | No | No | After canary use only, within the cap | Yes |
| Undo a block | No | No | No | Yes |
| Approve or reject a response | No | No | No | Yes |
| Approve a tool definition | No | No | No | Yes |
| Change or delete an event | No | No | No | No |

## Response levels

| Level | Meaning | Stage 1 |
|---|---|---|
| **L0** Observe | Record, correlate, explain, recommend | Yes |
| **L1** Pre-authorised and reversible | Revoke a test token, block a changed tool, block a web address temporarily | Yes, lab only |
| **L2** Human-approved production action | Revoke production credentials, isolate an endpoint | No; Stage 3 at the earliest |

Revocation is reversible because the analyst can issue a new token. The old token is never reactivated.

## Security requirements

### Access

| ID | Requirement | Threats |
|---|---|---|
| SR-1 | Tokens contain at least 256 bits of randomness, expire, and are shown only once | T3 |
| SR-2 | Only a hash of each agent token is stored | T3 |
| SR-3 | IGRIS never forwards an agent's token to the upstream server | T1 |
| SR-4 | The upstream test server refuses requests without the proxy's credential | T1 |
| SR-5 | The analyst password is stored using a slow password hash | T12 |
| SR-6 | Proxy and console use separate ports and listen on localhost by default | T12 |
| SR-7 | The console checks Host and Origin, uses secure session cookie settings, and protects every change against forged requests | T12 |
| SR-8 | Repeated failed logins are slowed or temporarily blocked | T12 |

### Untrusted content

| ID | Requirement | Threats |
|---|---|---|
| SR-9 | Tool definitions, arguments, results and client names are always treated as data | T2, T5, T6 |
| SR-10 | The console escapes all captured content and uses a content security policy that blocks inline scripts | T11 |
| SR-11 | Invisible and direction-changing characters are made visible during tool review | T5 |
| SR-12 | Requests, results and stored fields have size limits | T14 |

### Decoys

| ID | Requirement | Threats |
|---|---|---|
| SR-13 | Decoys have no shell, file or network access | T10 |
| SR-14 | Canary values are fictional, belong to no real provider and grant no access | T10 |
| SR-15 | Decoy descriptions never encourage an agent to use them | T9 |
| SR-16 | Decoys contain no real company or personal data | T13 |

### Policy

| ID | Requirement | Threats |
|---|---|---|
| SR-27 | A new or changed tool is unavailable until a person approves that exact definition | T4 |
| SR-28 | A decoy call alone never revokes access automatically | T8 |
| SR-29 | Every web block expires. Automatic blocks last at most 15 minutes and at most five are active at once | T20 |
| SR-30 | The analyst can undo any block with one click, and addresses on the never-block list are never blocked | T20 |
| SR-31 | Automatic web blocks need canary use in a login form or authorization header, never a decoy visit alone | T19 |
| SR-32 | Block limits are settings outside the reach of the LLM and of web visitors | T6, T20 |

### Web guard

| ID | Requirement | Threats |
|---|---|---|
| SR-33 | The test web app refuses requests without the guard's credential | T17 |
| SR-34 | Source address comes only from the connection; forwarded-address headers are ignored | T18, T21 |
| SR-35 | The guard forwards only to one configured destination | T22 |
| SR-36 | Decoy paths must not match real application paths; IGRIS uses only paths where the app answers 404, and refuses to start if none is free | T20 |
| SR-37 | Form bodies, cookies and authorization headers are checked in memory and never saved | T13 |
| SR-38 | Decoy paths and content differ between installations | T23 |
| SR-39 | Requests have size and rate limits, and repeated refusals are saved as counts | T14, T24 |
| SR-40 | The guard never forwards headers that ask for another page or claim the visitor is local: `X-Original-URL`, `X-Rewrite-URL`, `X-Custom-IP-Authorization` | T25 |

### LLM

| ID | Requirement | Threats |
|---|---|---|
| SR-17 | The LLM has no tools and no credentials, and its output cannot reach policy code | T6 |
| SR-18 | Only redacted evidence from one incident is sent | T13 |
| SR-19 | Output must match a fixed format, and every cited event must belong to the incident | T7 |
| SR-20 | Daily and per-incident limits are enforced in code | T14 |

### Evidence

| ID | Requirement | Threats |
|---|---|---|
| SR-21 | No call is forwarded before its event is saved | T16 |
| SR-22 | Events can only be added through the application | T15 |
| SR-23 | An action and its audit event are saved together or not at all | T15 |
| SR-24 | Known secret patterns are redacted before storage | T13 |

### Software supply chain

| ID | Requirement |
|---|---|
| SR-25 | Dependencies are few, pinned to exact versions and checked for known vulnerabilities |
| SR-26 | Secrets come from environment variables and never enter the repository |

## How data is handled

| Data | Stored | Sent to the LLM |
|---|---|---|
| Agent tokens | Hash only | Never |
| Upstream credential and LLM key | Environment only | Never |
| Canary values | Yes, in their own table | Never; replaced by the canary ID |
| Tool arguments and results | Redacted and size-limited | Redacted extract |
| Web method, path, query, status and browser name | Redacted and size-limited | Redacted extract |
| Form bodies, cookies and authorization headers | Never | Never |
| Source addresses | Yes, lab addresses only | Replaced by labels such as `source-1` |
| Tool definitions | Yes | Only when relevant to the incident |
| Analyst password | Hash only | Never |

Pattern-based redaction will miss some secrets. **Stage 1 must therefore use synthetic data only.**

## Legal and ethical limits

- Deploy only with the environment owner's written authorisation.
- Do not use IGRIS for covert employee monitoring.
- Serve decoys only from systems the owner controls. Deception and privacy law varies by country.
- Treat source addresses as personal data in any real deployment.
- Do not act on systems outside the authorised environment.
- Get qualified legal advice before any pilot with real data. This document is not legal advice.

## Accepted limits in Stage 1

- The machine's administrator is trusted and can alter the database file.
- Local traffic uses plain HTTP. Any use beyond one machine needs TLS.
- One analyst account means approvals are not separated between people.
- Agents that avoid the proxy are not monitored.
- Any program on the same computer can use up the console's login attempts for a while. Sessions that are already open continue, and so does the command line.
- Tool review reveals invisible characters, but not letters that merely look alike.
- The web guard listens on local addresses only. It must not face the internet in Stage 1.
