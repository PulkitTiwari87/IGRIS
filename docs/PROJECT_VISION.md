# IGRIS AI: Project Vision

**Status:** Approved by founder 2026-12-27.
**Date:** 2026-12-27

This document explains why IGRIS exists and where it is going. For what we build first, see [PRODUCT_BRIEF.md](PRODUCT_BRIEF.md).

## The problem

Organisations are giving AI agents access to tools, data and credentials. An agent can be hijacked by a sentence hidden in a document, or can simply overstep. At the same time, attackers use AI agents to probe web applications faster than people can respond.

Existing security tools often see that an API was called, but not which agent called it, what it had just read, or whether the call made sense for its task.

## The vision

IGRIS helps organisations trust the agents they run and defend against the ones they don't, by making hostile agent behaviour visible, explainable and containable.

1. **Visible:** decoys and tool monitoring reveal behaviour no legitimate task requires.
2. **Explainable:** every conclusion links to recorded evidence.
3. **Containable:** response follows explicit policy, with people approving anything serious.

## What makes IGRIS different

Decoy MCP tools and tool-definition pinning already exist in commercial and free products. IGRIS does not claim them as unique.

Our proposed difference is the investigation: one evidence trail that covers both an organisation's own agents and foreign ones, including cases where they are connected. **This is a hypothesis.** We have not confirmed that competitors lack it or that customers will pay for it.

## Principles

| Principle | Meaning |
|---|---|
| Defensive only | IGRIS acts only inside environments whose owner has authorised it |
| Evidence before opinion | Facts, inferences and unknowns are labelled separately |
| Rules decide, AI explains | An LLM never authorises an action |
| Simple until proven otherwise | New technology needs a concrete reason |
| Honest claims | No "zero false positives", and no claim to reliably tell humans from AI |

## Where it could go

| Stage | Direction |
|---|---|
| 1. MVP | Prove detection-to-response for both internal and foreign agents in a lab |
| 2. Pilot | Make it useful to one real team |
| 3. Expansion | Add identities, cloud, and wider coverage of outside attackers |
| 4. Long term | Hosted service and sanitised threat-intelligence sharing |

The full list of capabilities and stages is in the [product brief](PRODUCT_BRIEF.md#coverage-map).

## How it might make money

Conventional business pricing comes first: subscriptions, self-hosted licences and metered API use. x402 is excluded from the MVP and reconsidered only with real demand and legal clearance.

## What IGRIS will not become

- A replacement for SIEM, EDR, XDR or SOAR
- An offensive or hack-back tool
- An employee surveillance product
- A seller of stolen data, customer secrets or raw attack payloads
