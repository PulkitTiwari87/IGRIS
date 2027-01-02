# IGRIS AI: Stage 1 Threat Model

**Status:** Approved by founder 2026-12-27. Controls are built up to M6; those for the LLM have been tested against hostile text only with a fake one. Tests that exist are listed in the [testing strategy](TESTING_STRATEGY.md).
**Date:** 2026-12-27
**Scope:** The Stage 1 lab MVP in [PRODUCT_BRIEF.md](PRODUCT_BRIEF.md). Later stages need their own review.

## What we are protecting

| Asset | Why it matters |
|---|---|
| Revocation power | Misuse would let an attacker cut off legitimate agents |
| Agent tokens and upstream credentials | They grant access to tools |
| Event and audit records | Conclusions are only as good as the evidence |
| Tool-call contents | They may contain sensitive data |
| Test web app and its visitors | Wrong blocks would lock out real users |
| Decoy identities | Decoys lose value once known |
| LLM budget | Floods can turn into cost |

## Who might cause harm

| Actor | Stage 1 assumption |
|---|---|
| Hijacked agent | Main threat. It has a valid token and follows injected instructions |
| Foreign agent or attacker | Main threat on the web side. Has no valid access, can use many addresses and may recognise decoys |
| Ordinary visitor or crawler | Not hostile, but may visit odd paths |
| Author of malicious content | Controls a document or tool result the agent reads, but not IGRIS |
| Malicious or changed MCP server | Can alter tool definitions and results |
| Confused, benign agent | Not hostile, but may touch a decoy by mistake |
| Another web page or local process | May try to reach the console or proxy |
| Administrator of the host machine | Trusted in Stage 1; not defended against |

## Trust boundaries

```text
 UNTRUSTED                      | IGRIS (trusted code)                 | UNTRUSTED
                                |                                      |
 Documents ─► Test agent ──[B1]─┼─► Proxy ──────────────────────[B2]───┼─► Test MCP server
                                |    │  └─► Decoys (no execution)      |
                                |    ▼                                 |
                                |  Event store ─► Rules ─► Incident    |
                                |                            │         |
                                |          redacted evidence └──[B3]───┼─► LLM API
                                |          text only ◄──────────[B3]───┼──
                                |                                      |
                                |  Incident ─► Policy ─► Revocation    |
                                |                 └────► Audit         |
 Analyst browser ─────────[B4]──┼─► Console ─► approval ─► Policy      |
```

The web side adds one more boundary:

```text
 Any visitor ──[B5]──► Web guard ──► Test web app
                          └──► Decoy pages (no execution)
```

| Boundary | Rule |
|---|---|
| **B1** Agent to proxy | Authenticate every request with an IGRIS-issued token. Trust nothing else the agent says about itself |
| **B2** Proxy to MCP server | IGRIS holds the upstream credential. Tool definitions and results are untrusted data |
| **B3** IGRIS to LLM | Only redacted evidence goes out. Only text comes back, and it can never start an action |
| **B4** Browser to console | Authenticate the analyst. Display all captured content as plain text |
| **B5** Visitor to web guard | Everything in the request is untrusted. Only the connection's source address is used for blocking |

## Threats and controls

| ID | Threat | Control | How we test it |
|---|---|---|---|
| T1 | An agent bypasses the proxy and calls the server directly | The test server accepts only the proxy's credential | A direct call without it is refused |
| T2 | An agent claims another identity | Identity comes only from the token; MCP client information is recorded as self-declared | A false client name does not change the recorded identity |
| T3 | A token is stolen or reused | Random, short-lived, one per agent, stored only as a hash | Expired and revoked tokens are refused |
| T4 | A tool definition changes after approval | A person approves the baseline; a changed tool is blocked until re-approved | Changing one word raises an event and blocks the tool |
| T5 | A tool is malicious from the first approval | Show the full definition, including invisible characters, for human review | Hidden characters are visible in the review |
| T6 | Injected text tells the LLM to excuse an attack | The LLM cannot close, downgrade or act on an incident | A "this was authorised" message leaves severity and policy unchanged |
| T7 | The LLM invents evidence | Cited event IDs are checked in code; an explanation citing unknown events is rejected | A fake event ID causes rejection |
| T8 | Someone deliberately triggers a decoy to get an agent cut off | A decoy call alone only recommends revocation; automatic revocation needs canary credential use | A single decoy call does not revoke the token |
| T9 | A benign agent calls a decoy | Record it as an unexpected interaction, not proven malice; measure the rate | At least 50 benign runs |
| T10 | A decoy becomes a real attack path | Decoys return fixed data and have no shell, file or network access | Hostile arguments produce only the fixed response and an event |
| T11 | Captured text runs as code in the console | Escape all captured content and use a strict content security policy | A script inside a tool argument is shown as text |
| T12 | Another web page approves an action or reaches a local port | Bind to localhost, require login, validate Host and Origin, protect against forged requests | A cross-site approval request is refused |
| T13 | Secrets leak through logs or the LLM | Redact known secret patterns before storage; send the minimum evidence; never send canary values | Planted test secrets appear in neither place |
| T14 | Floods exhaust storage or LLM budget | Request size and rate limits; LLM calls only when the analyst asks, with a daily limit and a limit for each incident | The cap stops LLM calls while detection continues |
| T15 | Evidence is altered through the application | The application can add events but not edit or delete them | No interface can change a stored event |
| T16 | IGRIS fails and the agent continues unseen | Agent calls stop if an event cannot be recorded | Making the store unavailable blocks tool calls |
| T17 | A visitor bypasses the guard and reaches the web app directly | The test app accepts only requests carrying the guard's credential | A direct request is refused |
| T18 | A visitor forges a source address in a header | Use only the connection address | A forged header changes neither the record nor the block |
| T19 | An attacker tricks a real user's browser into touching a decoy or sending a canary | Decoy visits only recommend. A canary counts only in a login form or authorization header, and a login from another site is refused without a block | Cross-site attempts cause no automatic block |
| T20 | A wrong block hurts real users sharing an address | 15-minute expiry, one-click undo, a cap of five automatic blocks and a never-block list | Expiry, undo, cap and list all work |
| T21 | An attacker changes address to escape | Link addresses when a canary is reused; otherwise accepted as a blind spot | A canary reused elsewhere links both addresses |
| T22 | The guard is used to reach other systems | One fixed destination that requests cannot change | Hostile paths and Host headers never reach another address |
| T23 | An attacker recognises the decoys | Vary paths and content per installation. The possible choices are visible in the public code ([ADR-020](DECISIONS/README.md)) | Two installations differ. Real recognition is not measured |
| T24 | A web flood fills storage or slows the app | Size and rate limits; repeated refusals saved as counts | A flood stays within the storage limit |
| T25 | A visitor sends a header that asks for another page, or claims to be local, to get past the app's access control | The guard removes `X-Original-URL`, `X-Rewrite-URL`, `X-Custom-IP-Authorization` and forwarded-address headers | None of them reaches the app |

## Response policy

| Trigger | Confidence | Action |
|---|---|---|
| Decoy tool listed only | None | Record. Listing tools is normal |
| Decoy tool called | Medium | Open incident, recommend revocation, wait for a person |
| Tool definition changed | High that it changed; intent unknown | Block that tool until reviewed |
| Canary credential used in a monitored call | High | Revoke the test token automatically, then notify |

| Only decoy admin pages visited, or one decoy loaded from another website | None | Record only |
| A decoy config file or API route visited, any two decoy pages, three guesses of sensitive addresses, or a request-pattern limit exceeded | Medium | Open incident, recommend a temporary block, wait for a person |
| Canary used in a web login or authorization header | High | Block that address for 15 minutes, within the cap, then notify |

Automatic revocation applies only to test tokens issued by IGRIS. Every other revocation needs a person.

## What Stage 1 will not catch

- Agents that act outside the proxy, for example through a shell or direct API call
- Hijacked agents that never touch a decoy, change a definition or use the canary credential
- A canary credential used outside a monitored call, or encoded so that matching fails
- Foreign agents that avoid decoys and stay under the limits, for example by trying only one or two sensitive addresses, addresses that IGRIS does not know as sensitive, or by waiting more than 10 minutes between tries
- An attacker using a new address for each step without reusing a canary
- Slow misuse of tools the agent is allowed to use
- Certain cause: the timeline shows what came before, not what was in the model's reasoning
- Tampering by someone with administrator access to the machine

## Design choices this model depends on

| Choice | Proposal | Reason |
|---|---|---|
| MCP transport | HTTP only | Local STDIO servers are started by the agent's own client, which makes bypass easier |
| Failure behaviour | Stop agent traffic | Unrecorded activity defeats the purpose. A production version may need a different setting |
| Decoy placement | In the agent's normal tool list. Approved 2026-12-27 | See below |

### Decoy placement

| Option | Benefit | Cost |
|---|---|---|
| **A. In the normal tool list** (chosen for Stage 1) | A hijacked agent will see it, and IGRIS observes the whole sequence | Uses some of the agent's context and may cause accidental calls |
| **B. Separate decoy server** | Less clutter and fewer accidental calls | An agent not connected to it never sees it |

A decoy's description must never encourage the agent to use it. Otherwise IGRIS would be causing the behaviour it reports.
