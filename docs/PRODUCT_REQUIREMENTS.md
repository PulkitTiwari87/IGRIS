# IGRIS AI: Product Requirements

**Status:** Approved by founder 2026-12-27.
**Date:** 2026-12-27
**Scope:** Stage 1 (MVP). Later stages are listed in [PRODUCT_BRIEF.md](PRODUCT_BRIEF.md).

"Must" items are required for the MVP. "Should" items can be dropped if they threaten it.

## Users

These are assumptions until we have spoken to real people in these roles.

| Persona | Needs | Stage 1 role |
|---|---|---|
| **AI platform engineer** (proposed first user) | Know whether agents misuse tools or outsiders attack the application, without breaking normal work | Connects agents and the web app, approves tools |
| **Security analyst** | Understand an incident quickly and decide what to do | Reviews incidents, approves responses |
| **Security lead** | Evidence that agent use is under control | Reads audit history |

In Stage 1 there is one login, called the analyst. Separate roles come in Stage 2.

## Main user stories

> As someone responsible for our AI agents, when an agent starts behaving as if it has been hijacked, I want to see what happened and stop it, so that I can limit the damage and explain it to others.

> As someone responsible for a web application, when an outside agent attacks it, I want its visits linked together and its access limited quickly, so that I can respond without locking out real users.

## Functional requirements

All "Must" items for both channels belong to one release. Numbers above FR-28 were added when foreign agents joined the MVP.

### Sentinel: monitoring

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Accept MCP requests over HTTP and forward approved tool calls to one configured MCP server | Must |
| FR-2 | Issue a separate, expiring token for each agent | Must |
| FR-3 | Refuse requests with a missing, unknown, expired or revoked token | Must |
| FR-4 | Record tool listings, calls, results and refusals | Must |
| FR-5 | Hide newly found tools from agents until a person approves them | Must |
| FR-6 | Detect a changed tool definition and block that tool until reviewed | Must |

| FR-29 | Forward web requests to one configured test web app through the web guard | Must |
| FR-30 | Record web requests, outcomes and refusals | Must |

### Deception Lab

| ID | Requirement | Priority |
|---|---|---|
| FR-7 | Add two or three decoy tools to the agent's normal tool list | Must |
| FR-8 | Return a unique canary credential from the credential decoy, linked to the receiving agent | Must |
| FR-9 | Provide one decoy document through a decoy tool | Must |
| FR-10 | Detect an exact canary value in any monitored call and stop that call | Must |
| FR-11 | Mark decoys clearly in the console, but never in what the agent sees | Must |

| FR-31 | Serve at least three decoy web paths: an admin page, a config file and an API route | Must |
| FR-32 | Put a unique canary in each decoy response that contains a credential, linked to the source address | Must |
| FR-33 | Detect a canary in a web login form or authorization header, and stop that request | Must |
| FR-34 | Vary decoy paths and content for each installation | Should |

### Hunter: investigation

| ID | Requirement | Priority |
|---|---|---|
| FR-12 | Open an incident for a decoy call, canary use or tool-definition change | Must |
| FR-13 | Show a timeline of the agent's activity around the trigger | Must |
| FR-14 | Label content received shortly before the trigger as "preceding content", not as the cause | Must |
| FR-15 | Give each incident a confidence level set by rules | Must |
| FR-16 | Produce an LLM explanation in which each finding cites event IDs | Must |
| FR-17 | Reject an explanation that cites an event outside the evidence sent for the incident | Must |
| FR-18 | Separate observed facts, inferences and unknowns in the explanation | Must |

| FR-35 | Detect request bursts, step-by-step record lookups and repeated failed requests | Must |
| FR-36 | Open an incident when web decoy, canary or request-pattern rules are met | Must |
| FR-37 | Link source addresses through a reused canary | Must |
| FR-38 | Link an internal agent and a foreign visitor when they share a canary | Must |

### Command: response

| ID | Requirement | Priority |
|---|---|---|
| FR-19 | Recommend revocation after a decoy call and wait for a person | Must |
| FR-20 | Automatically revoke the test token after canary use | Must |
| FR-21 | Let a person approve or reject a recommendation, and record the decision | Must |
| FR-22 | Let a person revoke any IGRIS-issued token manually | Must |

| FR-39 | Automatically block a source address for a limited time after it uses a canary | Must |
| FR-40 | Recommend a temporary block for other web incidents and wait for a person | Must |
| FR-41 | End every block automatically, allow one-click undo, and cap active automatic blocks | Must |

### Analyst console

| ID | Requirement | Priority |
|---|---|---|
| FR-23 | Show recent events, incidents, timelines, recommendations and response history | Must |
| FR-24 | Show the full definition of a tool awaiting approval, including invisible characters and changes | Must |
| FR-25 | Refresh the event list without a manual page reload | Should |
| FR-26 | Export one incident as a file | Should |

| FR-42 | Show both channels in one event list and one incident view, with active blocks | Must |
| FR-43 | Follow the visual direction below | Must |

**Visual direction.** The founder chose a design and colour theme close to the screenshots in `Research/aegis-ui`. IGRIS uses its own name, logo, text and artwork. Work starts with the console in M5.

- Near-black panels on deep blue, with high-contrast text
- Blue for the owner's systems, amber for decoys and suspicious activity
- Small monospace labels for technical details
- Incidents told as short numbered steps
- State also shown in words, never by colour alone

### Demonstration

| ID | Requirement | Priority |
|---|---|---|
| FR-27 | Include a test MCP server, a scripted attack agent and a scripted benign agent | Must |
| FR-28 | Include an LLM-driven test agent for reported, non-blocking runs | Must |
| FR-44 | Include a test web app, a scripted foreign attacker using several local addresses, and scripted ordinary visitors including a crawler | Must |

## Non-functional requirements

Numbers are starting targets, to be adjusted after measurement.

| ID | Area | Requirement |
|---|---|---|
| NFR-1 | Reliability | Detection and response work when the LLM is unavailable |
| NFR-2 | Safety | If an event cannot be recorded, the call is refused or its result withheld |
| NFR-3 | Speed | IGRIS adds less than 100 ms to a typical tool call in the lab (95th percentile) |
| NFR-4 | Speed | An incident appears within 5 seconds of its trigger |
| NFR-5 | Hardware | Runs on Windows 11 with 16 GB of memory and no GPU |
| NFR-6 | Cost | LLM use has a configurable daily cap, and a limit for each incident. Nothing is sent until the analyst asks |
| NFR-7 | Setup | A new developer can run the demo from the README in 15 minutes |
| NFR-8 | Privacy | Known secret patterns are redacted before storage and before LLM use |
| NFR-9 | Maintainability | Every threat in the threat model has at least one automated test |
| NFR-10 | Speed | The web guard adds less than 5 ms to a typical request in the lab (95th percentile). Met in the M0 proof for one request at a time; not yet proven for product code |

Security requirements are in [SECURITY_MODEL.md](SECURITY_MODEL.md).

## Out of scope for Stage 1

Production use, multiple customers, user roles, STDIO servers, more than one upstream MCP server or web app, internet-facing deployment, next-move prediction, RAG and cloud decoys, ML detection, SIEM export, endpoint isolation, billing and compliance reporting.

## Success

The MVP succeeds when all acceptance targets in the [product brief](PRODUCT_BRIEF.md#acceptance-targets) are met. Commercial success is a separate question, tested by showing the result to potential users.
