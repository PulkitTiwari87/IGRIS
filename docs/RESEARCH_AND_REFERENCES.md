# IGRIS AI: Research and References

**Status:** Living document
**Last reviewed:** 2026-12-31. The sources used on the website were reopened that day

The starting point is `Research/IGRIS AI Technical Feasibility Study.pdf`. It is an input, not an authority.

## How we label evidence

| Label | Meaning |
|---|---|
| **Checked** | We read the original source, or its abstract where noted |
| **Search only** | Seen in search results; the source was not opened |
| **Unverified** | Appears in the report; not checked |

Only checked claims may be used in public material, always with their caveats.

## Problems with the report

- **Missing text.** Formatting errors cut off threats 1–4, most SOC role descriptions, several competitor rows, validation scenarios 2–10, and most of its recommended MVP and Phase 1. A fresh export is needed.
- **Weak citations.** Many claims cite vendor blogs or summary articles instead of original sources.
- **Overstated evidence.** Some single-author or simulated studies are presented as firm results.
- **Wrong scale.** Its architecture assumes a team of 4–6 engineers.

## Checked claims

| Claim | Finding | Source |
|---|---|---|
| Attackers use agentic offensive frameworks | Supported. CISA says they do not change attackers' techniques or the vulnerabilities targeted. The alert does not mention decoys or MCP | [CISA](https://www.cisa.gov/news-events/alerts/2026/11/30/defending-against-malicious-use-agentic-offensive-frameworks) |
| An agent performed 94 actions against a decoy MCP server | Supported. One session; AWS has moderate confidence it was an autonomous agent. It used a decoy tool within 348 ms of reading the descriptions, and the actions took 12.7 minutes. Separately, in August 2026 someone tried to plant hidden instructions in tool definitions on a decoy server; no agent was seen reading them | [AWS](https://www.aboutamazon.com/news/aws/aws-madpot-ai-threat-intelligence) |
| Honeytokens stopped 1,209 of 1,294 sandbox escapes | Supported as a replay of recorded sessions, not live use. No false positives in 459 non-escape sessions. On 2026-12-31 the page text gave "about 93%", and we did not see the exact counts again, so quote the percentage | [Anthropic](https://www.anthropic.com/research/honeytokens) |
| LLM triage erased 31–44% of attacks | Supported only in simulation. Single-author preprint | [arXiv 2611.33470](https://arxiv.org/abs/2611.33470) |
| Entity-graph correlation raised recall from 0.62 to 0.81 | Supported only in the same simulation | [arXiv 2611.33470](https://arxiv.org/abs/2611.33470) |
| Provenance checks cut successful injections from 8/10 to 0/10 | Supported for ten synthetic cases. Single-author workshop paper | [NDSS WOSOC](https://www.ndss-symposium.org/wp-content/uploads/wosoc26-06.pdf) |
| AI fell for traps 78.5% of the time, humans 37% | Figures supported, but from single-turn questions, not live agents. Models also marked 93.1% of neutral items as exploitable, against 48% for humans. Vendor preprint | [arXiv 2606.21037](https://arxiv.org/abs/2606.21037) |
| Agents score below 20% on repository-scale exploit tasks | Stated in the abstract of a literature review. Full text not read | [arXiv 2612.06948](https://arxiv.org/abs/2612.06948) |
| Agent honeypots give high-confidence but limited coverage | The authors' assessment. They say production evidence is still limited | [arXiv 2610.26664](https://arxiv.org/abs/2610.26664) |
| Standalone deception products struggle commercially | One analyst's opinion, not a study. The site refused access on 2026-12-31, so it is not used on the website | [Anton Chuvakin](https://securityboulevard.com/2026/12/will-deception-fizzle-a-third-time/) |
| The July 2026 MCP revision removed sessions | Supported. Client identity is optional and self-declared | [MCP changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md) |
| The official Python SDK supports that revision | Supported. Proxy support was not found in the pages checked | [PyPI](https://pypi.org/project/mcp/) |
| Most open-source AI attack frameworks ignore deception | About 30 of 45 contain nothing about it. 15 use found credentials without asking a person, and 13 of those show no sign of considering a planted one. Source-code review only: no framework was run, and coding relied largely on LLMs. Preprint, most of the text read. The first author develops Aegis | [arXiv 2612.33242](https://arxiv.org/abs/2612.33242) |
| ARTEX intrusions are fast, noisy and use changing addresses | Supported by an FBI advisory of 13 November 2026. It lists request bursts, sequential record lookups, 500 or more directory-guessing requests, repeated failed attempts, and residential proxies and Tor. Some intrusions reached privileged access in under three hours. It does not mention decoys | [FBI FLASH-20261113-001](https://www.ic3.gov/csa/2026/261113.pdf) |

## Assumption presented as a result

The report gives deception alerts 92.3% precision. That depends on an assumed false-positive rate of 0.0005%, for which we found no source in the readable text. **Do not quote it.** We will measure our own rate.

## Competitors

| Product | What it already offers | Label |
|---|---|---|
| [Acalvio Deception Guardrails](https://www.acalvio.com/press-releases/acalvio-unveils-deception-guardrails-to-secure-ai-agents/) | Decoy MCP servers, RAG systems, AI agents, honey skills and honeytokens | Checked (vendor claim) |
| [Thinkst Canarytokens](https://docs.canarytokens.org/guide/mcp-token) | MCP configuration token that alerts on connection or tool use | Checked |
| [HoneyMCP](https://pypi.org/project/honeymcp/) | Open-source decoy tools for MCP servers; alpha stage | Checked |
| [Zeltser's guide](https://zeltser.com/decoy-mcp-server-honeypot) | Instructions for building a small decoy MCP server | Checked |
| [Aegis (Drix10)](https://aegis.drix10.com/) | Defends web apps against outside AI attackers with decoys and reversible blocking, and is looking for pilot companies. Own test: invoices stolen in 8 of 10 attacks with blocking only, 1 of 20 with decoys added; not independently verified | Checked 2026-12-31 (developer's claims) |
| [Tracebit](https://tracebit.com/blog) | Cloud canaries and research on AI attackers | Search only |
| [Beelzebub](https://github.com/beelzebub-labs/beelzebub) | Open-source honeypot with MCP decoys | Search only |
| [mcpseal](https://pypi.org/project/mcpseal/), [mcp-pin](https://pypi.org/project/mcp-pin/) | Tool-definition pinning | Search only |

**Still needed:** a hands-on comparison of how these products *investigate* an incident. Our main differentiator depends on it.

### Aegis compared with IGRIS

Reviewed 2026-12-27, when Aegis was a plan. **The table below describes that plan.** On 2026-12-31 the site described a product in testing, with results from its own test, and the plan page was gone. We have not compared the new version in detail.

| | Aegis | IGRIS MVP |
|---|---|---|
| Threat | Outside AI attackers | Hijacked internal agents and foreign agents |
| Position | Beside a web backend | Between an agent and its MCP tools, and in front of a web app |
| AI's role | Predicts the next move; later acts within fixed limits | Explains only |
| Response | Temporary, reversible blocks | Revokes a test token; temporary, reversible web blocks |

**What it means:** "proactive AI blue teaming with decoys" is not a unique pitch. Since ADR-013, the MVP also covers foreign agents, so IGRIS overlaps directly with Aegis on the web side. The remaining difference is covering internal and foreign agents with one evidence trail, which is unproven.

**Ideas adopted for the MVP:** fake pages, files and keys; time-limited blocks with undo and a cap; linking addresses, simplified to reused canaries; varied decoys; and the 5 ms speed target, which Aegis has not proven either.

**Left for later:** predicting the next move, as a suggestion only. **Rejected:** an AI that acts by itself.

**Visual reference:** screenshots of the Aegis site are in `Research/aegis-ui`. The console will use a similar design and colour theme (ADR-017), with its own name, logo, text and artwork.

## Unverified areas

- Indian tax, payment, privacy and incident-reporting law
- US and EU legal analysis
- Most individual vulnerabilities and incidents
- Vendor revenue, pricing and acquisitions
- LLM cost calculations and infrastructure benchmarks
- x402 usage figures

Legal topics need a qualified professional, not only better sources.

## Research to do next

1. Re-export the report and review the missing sections.
2. Compare competitors' investigation features.
3. Interview potential users.
4. Check legal requirements before any pilot with real data.
