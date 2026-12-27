# IGRIS AI: Project Status

**Last updated:** 2026-12-27
**Phase:** E, incremental build (M0)
**Code:** Throwaway M0 proof only

Read this first when joining the project. Update it at the end of every milestone.

## Completed

- Read the available text of the feasibility study and checked its main technical claims
- Independent technical assessment
- First draft of all planning documents
- Review of Aegis, its paper and the FBI advisory on ARTEX
- Internal and foreign agent defence merged into [one implementation plan](DEVELOPMENT_ROADMAP.md)
- Local git repository and IGRIS `CLAUDE.md`
- Milestone M0 checks, awaiting founder review

## Approved by the founder

- Defensive only, with no x402 in the MVP
- Internal and foreign agents both in the MVP, built together (ADR-013)
- Console design and colour theme similar to Aegis (ADR-017)
- Four gated stages, with only Stage 1 in the MVP
- Decoys in the agent's normal tool list
- Stage 1 architecture, requirements, technical specifications and roadmap (ADR-006 to ADR-012, ADR-014 to ADR-016)

## Tested

Milestone M0 only, with throwaway code: 29 of 29 checks passed. See the [results](DECISIONS/README.md#m0-results). No product code or security control exists yet; those descriptions remain plans.

## Known issues

| Issue | Effect | Next action |
|---|---|---|
| The research PDF is missing text | Some threats or recommendations may be missing | Founder re-exports it |
| One process slows down under heavy simultaneous traffic | Fine for the lab, limits a pilot | Measure product code again in M2 |
| Real third-party MCP clients are untested | Some may behave differently | Try one in M2 |
| The MVP is larger with both sides | Later first demonstration | Keep every milestone small and drop "Should" items first |
| Main differentiator is unconfirmed | Could change the product direction | Competitor comparison and interviews |
| Legal claims are unverified | Blocks any pilot with real data | Professional advice before Stage 2 |

## Open decisions

1. Who is the first user?
2. Which LLM provider, and what data may be sent to it? Needed before M6.
3. Is the core open source? Needed before any public release.

## Next tasks

1. Founder reviews the M0 results and ADR-018.
2. Start M1, the shared foundation, once approved.
3. Start customer interviews.
