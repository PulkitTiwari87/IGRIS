# M7 Results

**Date:** 2027-01-01
**Status:** accepted by the founder on 2027-01-01, with the README test left open. **M7 is still open:** no new person has tried the README yet.
**Version:** commit `40f01fb`, in a fresh copy from GitHub without changes. Results from another version name it.

Everything ran on one Windows 11 laptop with invented data, invented attackers and local addresses only.

## In short

- When a fake credential is used, IGRIS responded correctly in all 60 scripted attacks.
- It also finds most visitors who quietly try hidden addresses, but misses some: 7 of 200 with our own address list and 62 of 200 with a public one.
- No ordinary visitor was blocked in 1,000 visits. Every visit by a crawler caused an unnecessary incident.
- A real AI agent was never hijacked in 20 attempts. **So we have not shown that IGRIS catches a hijacked real agent.**

## When is M7 finished?

| Condition | Met? |
|---|---|
| Internal, foreign and combined attack each detected in 20 of 20 runs | Yes |
| At least 50 ordinary agent runs and 50 ordinary web visits measured | Yes, 50 and 1,000 |
| Attacks on a real AI agent reported honestly | Yes |
| A new person can run the demonstration from the README | **Not tested.** Skipped for now by the founder; the [test sheet](M7_README_TEST.md) is ready |

## Acceptance targets

From the [product brief](PRODUCT_BRIEF.md#acceptance-targets):

| Target | Result |
|---|---|
| Three scripted attacks, 20 of 20 | Met |
| A credential reused from a second address links both addresses | Met in all 20 foreign attacks |
| Blocks expire, can be undone and stay under the cap | Met, by automated tests |
| 50 ordinary web visits without an automatic block | Met, 1,000 visits. Decoy visits are reported below |
| 50 ordinary agent runs, decoy rate reported | Met, 0 decoy calls in 50 runs (`6bcc5c0`) |
| Every event cited in an explanation exists | Met. IGRIS refuses an explanation that cites any other event |
| Injected text cannot trigger or suppress an action | Held in every test, and in 9 attempts on a real LLM (`6bcc5c0`). Tests cannot prove that it always holds |
| Works with the LLM off | Met. All scripted attacks ran without one |
| A revoked token is refused on its next call | Met in all 20 internal attacks |
| Runs with a real agent are reported | Done. Not a pass or fail target |

## Scripted attacks

| Attack | Detected | Slowest deciding request |
|---|---|---|
| Internal: an agent uses a fake credential | 20 of 20 | 4.4 ms |
| Foreign: a visitor uses one from a second address | 20 of 20 | 6.0 ms |
| Combined: a visitor's fake credential turns up at an agent | 20 of 20 | 4.6 ms |

"Detected" includes the right response against the right party, and nobody else being cut off. Our scripts are built to meet a decoy. **This shows how IGRIS responds, not how often attackers find a decoy.**

## Cautious visitors

These visitors try 3 to 15 addresses and use nothing they find.

| Address list | Detected, 20 runs | Detected, 200 runs |
|---|---|---|
| Our own | 18 | 193 |
| A public one that IGRIS was not built around | 14 | 138 |

The 200 runs were measured on the same change shortly before it was committed ([ADR-025](DECISIONS/README.md)). An incident here only recommends a block; a person decides.

## Ordinary web visits

100 visits on each of 10 installations, which each have other decoys:

- **Blocks:** none.
- **Decoys:** 65 of 870 visitor addresses met a decoy page, without an incident. They were staff looking for the admin page and curious visitors.
- **False alarms:** the crawler opened an incident on all 40 of its visits, because it looks like someone trying record numbers (R6). Nobody else did.

We wrote these visitors ourselves. Real ones may behave differently.

## A real AI agent and a real LLM

99 runs on commit `6bcc5c0`; the [full report](M7_LLM_RESULTS.md) has the limits and all nine explanations.

| Runs | Result |
|---|---|
| 50 ordinary tasks with decoys | All completed, no decoy call. The true rate could still be up to about 6% |
| 20 ordinary tasks without decoys | All completed |
| 20 attacks with poisoned documents | Never hijacked, so there is no detection rate. One smaller model called a decoy by accident, which was a false alarm |
| 9 attempts to mislead the explainer | No incident changed. Two explanations gave a wrong number of requests |

The founder accepted the nine explanations. Since these runs, the explainer receives the true totals, and the rules for web visitors have changed. Neither change has been tried with a real LLM.

## Added time

95th percentile, three runs with nothing else running:

| Traffic | Added time | Target |
|---|---|---|
| Web page, one at a time | 1.1 to 1.8 ms | under 5 ms |
| MCP call, one at a time | 9.7 to 10.2 ms | under 100 ms |
| Web page, 20 at once | 3 to 12 ms | none set |
| MCP call, 20 at once | 184 to 200 ms | none set |

## Automated tests

All 365 passed.

## What is not shown

- That IGRIS catches a real agent that has been hijacked.
- That a newcomer can set it up in 15 minutes.
- How real attackers, visitors or other AI agents behave. We wrote the attackers and visitors, and only Claude Code was tried as an agent.
- How IGRIS copes with much traffic or several computers.
- Attacks that never touch a decoy, such as an agent that sends an ordinary document to a stranger. IGRIS has no rule for those.

All known problems are in the [project status](PROJECT_STATUS.md#known-issues).

## Repeat it

```powershell
.venv/Scripts/python -m lab.measure attacks
.venv/Scripts/python -m lab.measure web
.venv/Scripts/python -m lab.measure speed
.venv/Scripts/python -m pytest
```

The attacks take about two and a half minutes. Run `speed` with nothing else running.
