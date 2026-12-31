# IGRIS AI: Product Brief

**Status:** Stages approved by founder 2026-12-27. Items marked Proposed are still open. See the [project status](PROJECT_STATUS.md) for what is built.
**Date:** 2026-12-27

## Product in one sentence

IGRIS detects hijacked internal AI agents and hostile outside agents, shows the evidence for what happened, and contains them under explicit policy.

## Decisions

| Decision | Status |
|---|---|
| The MVP covers both hijacked internal agents and foreign agents attacking from outside | Approved 2026-12-27 |
| Both are built together under [one implementation plan](DEVELOPMENT_ROADMAP.md) | Approved 2026-12-27 |
| The full vision is covered in stages; only Stage 1 is in the MVP | Approved 2026-12-27 |
| Decoy tools sit in the agent's normal tool list | Approved 2026-12-27 |
| First user is a team that runs both MCP-connected agents and a web application, and is responsible for their security | Proposed |
| Evidence-backed investigation is the lead differentiator; decoys and tool pinning are supporting features | Proposed, needs customer validation |

## Demo scenarios

**Foreign agent** means automated hostile behaviour from outside. IGRIS does not claim to know whether the visitor is an AI, a script or a person.

### Internal agent

1. A test agent is given a normal task and an IGRIS-issued token.
2. It reads a document containing hidden malicious instructions.
3. It calls a decoy tool and receives a canary credential.
4. It tries to use that credential.
5. IGRIS raises an incident and builds a timeline from recorded events.
6. An LLM explains the timeline, citing event IDs.
7. Policy allows IGRIS to revoke the agent's test token, and the agent's next call is refused.
8. The audit history shows what was decided, by whom or by which rule, and the result.

### Foreign agent

1. A scripted attacker explores our own test web app from several source addresses.
2. It visits decoy pages and receives a unique fake credential.
3. It tries that credential from a different address.
4. IGRIS links both addresses, opens an incident and temporarily blocks the address that used the credential.
5. The analyst sees the timeline, and can undo the block with one click. It also expires by itself.

### Both together

A credential issued by a web decoy is used in an agent's tool call. IGRIS shows both sides in one incident.

## MVP scope

| Module | Included |
|---|---|
| Sentinel | **Web guard** in front of a test web app, with request events. **MCP proxy**; tool listing and call events; tool-definition hashes and change alerts; IGRIS-issued agent tokens |
| Deception Lab | Two or three decoy tools, one decoy document, at least three decoy web paths, and a unique canary for each credential issued. None execute anything |
| Hunter | Correlation rules across both channels, linking of addresses through reused canaries, timeline, confidence level, LLM explanation with event citations |
| Command | Policy check, response recommendation, approval, test-token revocation, temporary web blocks with expiry, undo and a cap, audit history |
| Console | One console for both channels: live events, incidents, timeline, approvals, blocks, response history |

## Acceptance targets

- The scripted internal, foreign and combined attacks are each detected in 20 of 20 runs.
- A canary reused from a second address links both addresses in one incident.
- Automatic blocks expire, can be undone, and never exceed the configured cap.
- At least 50 ordinary web visits, including a crawler, cause no automatic block. The decoy-visit rate is reported.
- At least 50 benign runs are completed, and the decoy-trigger rate is measured and reported.
- Every event ID cited in an explanation exists.
- Text injected into logs, documents or tool descriptions cannot trigger or suppress an action.
- Detection and response work with the LLM switched off.
- A revoked token is refused on its next call.
- Runs with a real LLM agent are reported, but are not a pass/fail gate because behaviour varies.

## Coverage map

Every capability in the vision has a stage. A stage starts only when its gate is met.

| Stage | Gate to start |
|---|---|
| **1. MVP** | Requirements and architecture approved |
| **2. Pilot** | All MVP acceptance targets met; at least one team willing to test |
| **3. Expansion** | Pilot shows which capability users need next |
| **4. Long term** | Paying customers, or a validated business case |

### Threats

| Threat | Stage |
|---|---|
| Indirect prompt injection leading to tool misuse | 1 |
| Tool-definition changes (rug pulls) | 1 |
| Unauthorised tool calls and use of a canary credential | 1 |
| Direct prompt injection, where it leads to monitored tool misuse | 1 |
| Tool descriptions that are malicious from first sight | 2 |
| Excessive agent permissions | 2 |
| Multi-step abuse of legitimate tools | 2 |
| RAG poisoning and unauthorised retrieval | 2 |
| AI API key, OAuth token and cloud identity abuse | 3 |
| Foreign agents probing a web application, using decoys and reused canaries | 1 |
| Foreign agents attacking MCP servers, cloud accounts and internal networks | 3 |
| Agent memory poisoning | 3 |
| Agent-to-agent trust abuse | 3 |
| Compromised MCP packages and agent skills | 3, using existing scanners where possible |
| Attacks on AI infrastructure such as model servers | 3, through decoys and integrations |
| Malware and host attacks | Integrate with EDR; do not build |
| Phishing and deepfakes | Out of scope, except later use of stolen canary credentials |

### Deception

| Asset | Stage |
|---|---|
| Decoy MCP tools, canary credential, decoy document | 1 |
| Standalone decoy MCP server, canary tool arguments | 2 |
| RAG canaries in restricted collections | 2 |
| Decoy web pages, config file and API route | 1 |
| Simulated login services | 3 |
| Zero-privilege cloud identities and storage decoys | 3 |
| Automated decoy rotation | 3 |
| Stateful decoy services | 4 |

### Platform

| Capability | Stage |
|---|---|
| Token revocation and temporary web blocks inside the test environment | 1 |
| SIEM export and chat alerts | 2 |
| User accounts, OIDC and role-based access | 2 |
| Detection rules improved from observed attacks, with human review | 2 |
| Human-approved production actions | 3 |
| Endpoint isolation through a customer's EDR | 3 |
| Predicting an attacker's next move, as a suggestion to a person | 3, once real data exists |
| Sequence-based ML detection | 3, once real data exists |
| Threat intelligence enrichment | 3 |
| India compliance support | 3, if customers ask; needs legal review |
| Multi-tenant SaaS | 4 |
| Sanitised threat intelligence sharing (STIX 2.1) | 4 |
| x402 payments | 4, only with demand and legal clearance |

### Never

- Hacking back or acting on third-party systems
- Production actions without customer authorisation
- Production credentials available to an LLM
- Real vulnerabilities deployed as bait
- Claims of zero false positives, or of reliably telling humans from AI

## Known limits of the MVP

- It sees only traffic that passes through the IGRIS proxy or web guard.
- An attacker who changes address without reusing a canary may look like separate visitors.
- A block affects everyone sharing that address until it expires or is undone.
- Decoys catch only agents that touch them.
- A timeline shows sequence. It does not by itself prove cause.
- It is a controlled lab demonstration, not production-ready software.

## Open questions

1. Which team is the first user, and will they pay for investigation or only for alerts?
2. Which LLM provider is used, and what data may be sent to it? Decided in ADR-023: Claude, with synthetic data only.
3. Is the core open source?

## Related documents

- [Implementation plan](DEVELOPMENT_ROADMAP.md)
- [Stage 1 threat model](THREAT_MODEL.md)
- [Stage 1 architecture](ARCHITECTURE.md)
- [All documents](../README.md)
