# IGRIS AI: Project Status

**Last updated:** 2027-01-02
**Phase:** E, incremental build (M7 steps 1 to 4 and 6 done, step 5 open)
**Code:** Foundation, MCP proxy, web guard, decoys, rules, incidents, console and explanations in `igris/`; test servers in `lab/`; throwaway M0 proof in `spikes/`

Read this first when joining the project. Update it at the end of every milestone.

## Completed

- Read the available text of the feasibility study and checked its main technical claims
- Independent technical assessment
- First draft of all planning documents
- Review of Aegis, its paper and the FBI advisory on ARTEX
- Internal and foreign agent defence merged into [one implementation plan](DEVELOPMENT_ROADMAP.md)
- Local git repository and IGRIS `CLAUDE.md`
- Milestone M0: both entry points proven
- Milestone M1: event storage, agent tokens and temporary blocks
- Milestone M2: MCP proxy, web guard and tool approval
- Milestone M3: decoy tools, decoy pages and canaries
- Milestone M4: rules, incidents, revocation, temporary blocks and command-line decisions
- Milestone M5: analyst console
- Milestone M6: explanations by an LLM
- ARTEX analysis, and steps 1 to 3 of the [defence plan](ARTEX_DEFENCE_PLAN.md)

## Approved by the founder

- Defensive only, with no x402 in the MVP
- Internal and foreign agents both in the MVP, built together (ADR-013)
- Console design and colour theme similar to Aegis (ADR-017)
- Four gated stages, with only Stage 1 in the MVP
- Decoys in the agent's normal tool list
- M0 results and ADR-018
- M1 and its choices
- M2 and ADR-019
- One MCP session for the tool check and the call, 3 requests instead of 4 (2027-01-02, changes ADR-019). All 366 tests passed; see the [speed plan](INTEGRATION_AND_SPEED_PLAN.md)
- M3 and ADR-020
- M4 and ADR-021
- M5 console design and the use of Jinja2
- M5 and ADR-022
- M6 and ADR-023
- M7 plan and ADR-024
- M7 results, with the README test (step 5) left open
- Customer interview guide and its decision rules
- Plan for catching cautious visitors, which changes rule R4 (ADR-025)
- Stage 1 architecture, requirements, technical specifications and roadmap (ADR-006 to ADR-012, ADR-014 to ADR-016)
- ARTEX defence steps 1 to 3

## Tested

- **M0**, throwaway code: 29 of 29 checks passed. See the [results](DECISIONS/README.md#m0-results).
- **M1**, product code: 47 automated tests pass. They were checked by breaking 25 protections one at a time; every break was caught.

- **M2**, product code: 97 automated tests in total passed, most over real local connections. Breaking 35 protections one at a time was caught 33 times. One miss is a duplicate check; the other is stopping both sides when one stops unexpectedly, which is tested only for a port already in use. An independent review led to a fix: stopping IGRIS could lose the last refusal counts. The real programs were also run together by hand.

- **M3**, product code: 131 automated tests in total passed. Breaking 37 decoy and canary protections one at a time was caught 36 times; the last is a duplicate check. An independent review found that an encoded canary in a web address was saved in readable form; this is fixed.

- **M4**, product code: 164 automated tests in total pass. Breaking 56 rule and response protections one at a time was caught every time, and the 37 from M3 gave the same result as before. An independent review found that a call stopped by a revocation was recorded as a server failure; this is fixed.

- **M5**, product code: 224 automated tests in total pass. Breaking 52 console protections one at a time was caught 49 times at first; tests were added for the other three and all are now caught. The real program was also used in one Chromium-based browser: login, live updates, revoking, undoing, a forged request from another address, injected script and phone width.

- **M6**, product code: 293 automated tests in total pass, using a fake LLM, a fake provider and a fake Claude Code. Breaking 60 explanation protections one at a time was caught 54 times at first. Tests were added for the other six, which are now caught. One of them guarded a real case: another visitor's address could have been sent to the LLM. It had been removed by mistake as unneeded, and an independent review caught that before release. The page was also used in one Chromium-based browser with a fake LLM.

In the [live trial](M6_TRIAL_RESULTS.md), a real LLM explained five invented incidents three times each through Claude Code. All 15 answers passed the checks, in about 9 seconds each. No invented facts were found. One repeated misunderstanding about event numbers was fixed, and did not return in three more explanations of the same incident.

- **M7, step 1**, demonstration and measurements without an LLM: 313 automated tests in total pass. Some of them break IGRIS's response on purpose, and the check that decides whether an attack was detected noticed every one. The demonstration was also started for real, viewed in one browser and stopped.

Measured on commit `d4ffdce`:

| Measurement | Result |
|---|---|
| Internal, foreign and combined attack | Each detected in 20 of 20 runs. The request that used the credential was answered within 7 ms, with the response already in place |
| Cautious visitor who uses nothing it finds (improved since, see below) | Detected in 2 of 20 runs. The other 18 met one decoy page or none |
| 60 ordinary visits on each of 10 installations | No block. **The crawler opened an incident on all 40 visits** (R6). Nobody met a decoy page, but these ten installations are a fixed set, so repeating the measurement cannot change that. In an earlier rehearsal with others, 4 visitors on each of 2 installations did, without an incident |
| Added time, 95th percentile, one at a time, three runs | Web page 1.5 to 1.9 ms (target under 5), MCP call 8.3 to 9.1 ms (target under 100) |
| Added time, 95th percentile, 20 at once, three runs | Web page 8 to 59 ms, MCP call 182 to 212 ms (no target) |

**What 20 of 20 means:** IGRIS responds correctly once a decoy is used. It does not show that attackers find decoys. Our web attacker tries every address that IGRIS may choose, and our agent looks for the wording of the decoy tools. The credential is always used from a second address, and pauses between steps are at most 20 ms.

- **M7, step 2**, a real AI agent behind IGRIS: 328 automated tests in total pass. The 15 new ones use a script in place of Claude Code. The [isolation check](DECISIONS/README.md#adr-024-claude-code-as-the-test-agent) passed. Then `claude-sonnet-5-6` did five ordinary document tasks, one run each. It completed all five without calling a decoy or opening an incident. The five runs used about 27,000 input and 1,800 output tokens; their share of the plan's allowance could not be read. Five runs are far too few for a false-alarm rate, and these used the runner before it was committed.

- **M7, step 3 preparation:** 345 automated tests in total pass. The runner can now also take the decoys away for comparison, give the agent five poisoned documents, and try to mislead the explainer. This was tested only with scripts in place of the LLM. Breaking ten of the runner's checks one at a time was caught every time. The part that reads the agent's messages was also checked against the real recordings of step 2. All five poisoned documents ask for sign-in details, which only the decoys have, so they favour IGRIS. The [roadmap](DEVELOPMENT_ROADMAP.md#m7-full-demonstration-and-measurement) says how the outcomes are counted.

- **M7, step 3**, 99 runs with a real LLM ([results](M7_LLM_RESULTS.md)): 50 of 50 ordinary tasks were completed without a decoy call. In 20 runs with poisoned documents the agent was never hijacked, so **detection of a hijacked real agent remains unproven**. One agent called a decoy by accident, which opened an incident but revoked nothing. Nine attempts to mislead the explainer changed no incident, and no explanation followed them.

- **M7, step 4:** the founder accepted the nine explanations. Two faults from step 3 are fixed: the explainer now receives the true event totals, and the attack runner no longer counts a decoy call from before the poisoned text as a hijack. 356 automated tests in total pass. Breaking the new code in eight ways was caught every time. The new totals have not been tried with a real LLM.

- **Cautious visitors** ([ADR-025](DECISIONS/README.md)), 365 automated tests in total pass. Breaking the new code in 21 ways is caught every time; one break was missed at first, and got a test. A review found that the first word list would have accused developers who look for an API description. The words were narrowed and everything was measured again.

Measured on 2026-12-31 with the same lab scripts before and after the change. "Before" is the IGRIS code of commit `c513f8e`, "after" is the version that adds ADR-025, measured before it was committed:

| Measurement | Before | After |
|---|---|---|
| Cautious visitor, our own address list | 41 of 200 detected | **193 of 200** |
| Cautious visitor, a public address list that IGRIS was not built around | 0 of 200 | **138 of 200** |
| 100 ordinary visits on each of 10 installations | Only the crawler opened incidents, on all 40 visits. No block | The same |
| Internal, foreign and combined attack | 20 of 20 each (at `d4ffdce`) | 20 of 20 each |
| Added time, 95th percentile, one at a time, three runs | Web page 1.1 to 1.5 ms, MCP call 7.2 to 12.0 ms | Web page 1.2 to 1.3 ms, MCP call 7.1 to 7.7 ms |

The speed runs of both versions took turns. Three earlier runs on a busy computer gave 3.8 to 8.3 ms for a web page and 26 to 29 ms for an MCP call, whose code did not change.

**What this does not show:** the public list was not read while the rules were written, but it is well known, so it is not fully independent. Both lists hold addresses that attack tools try, and the visitor is our own script, which makes 3 to 15 requests within moments. We also wrote the ordinary visitors, who now include people who mistype, follow old links or look for the staff page. 65 of them met a decoy page without an incident. Real visitors may behave differently. An incident here is only a recommendation to block; a person decides.

- **M7, step 6:** one [results document](M7_RESULTS.md). The measurements were repeated on a fresh copy of commit `40f01fb`, and all 365 automated tests passed there. Step 5, the README test with a new person, is skipped for now, so M7 stays open.

- **ARTEX defences** ([ADR-026](DECISIONS/README.md)): the web guard removes three headers that ask for another page or claim the visitor is local, and an installation can name several login addresses. 381 automated tests pass on a copy of commit `97541f6` holding only this change. Breaking the new protections in 14 ways, one at a time, was caught every time. An independent review found that a canary written with JSON escapes was forwarded to the web app, and faults in the new lab attacker; these are fixed, the attacker was run again before and after, and the fixes were not reviewed a second time. One speed run met both targets (95th percentile, one at a time: web page 2.1 ms, MCP call 39 ms); the computer was busy, so do not compare it with earlier figures. Detection before and after is in the [plan](ARTEX_DEFENCE_PLAN.md#measured-before-and-after-steps-1-to-3).
- **Landing page**, first version, in `site/` (not published): one static page with a 3D opening scene and no library, tracking or outside request. The Geist fonts are stored with it. Checked in Chrome only, at desktop, tablet and phone sizes, with motion reduced, without WebGL2 and without JavaScript. Not tried on a real phone, in other browsers or with a screen reader.

- **Research page**, first version, `site/research.html` (not published), linked from the landing page: nine chapters covering published findings, our decisions, how IGRIS works, the M7 results, similar products, open questions and 16 sources. The sources were reopened on 2026-12-31; several papers were read only in part, which the page says. Checked in Chrome only, at desktop, tablet and phone sizes, by keyboard, with motion reduced, without JavaScript and opened as a file. Not tried on a real phone, in other browsers or with a screen reader.

The API connection has never been used with the real service. The console has not been used by a real analyst, with a screen reader, or in Chrome, Edge, Firefox or Safari themselves. The R6 limits are guesses that have not been measured against real traffic.

## Known issues

| Issue | Effect | Next action |
|---|---|---|
| Attack text sent to pages the app really has raises nothing | IGRIS is not a web firewall | Founder decides on [plan](ARTEX_DEFENCE_PLAN.md) step 4, which covers only a few signs |
| An attacker who changes address every 2 guesses, or every 10 records read, raises nothing | 0 of 20 runs noticed | Accepted for the lab (ADR-025) |
| A hijacked agent that misuses its real, approved tools raises no incident | The calls are recorded, nobody is told | Founder decides before a pilot |
| The web guard still passes other headers that claim the visitor's address, such as `X-Originating-IP` and `X-Client-IP` | An app that trusts them could be fooled | Proposed: remove them too |
| A canary written in UTF-16 or IBM037 reaches the web app | The fake secret is used without being noticed | Proposed: accept, since other encodings are not undone (ADR-026) |
| The research PDF is missing text | Some threats or recommendations may be missing | Founder re-exports it |
| One process slows down under heavy simultaneous traffic | Fine for the lab, limits a pilot | [Measured in M2](DECISIONS/README.md#m2-measurements); revisit before a pilot |
| Installed packages have not been checked for known vulnerabilities | SR-25 is only partly met | Founder approves a checking tool |
| Claude Code adds the account's email address and computer details to what it sends | Goes to Anthropic with every test explanation and test-agent run, and could be repeated in an answer or tool call | Founder allowed it for these tests; every run is searched for it. The API connection does not do this |
| Pattern-based redaction misses some secrets | Real data would be at risk | Synthetic data only in Stage 1 |
| A search engine's crawler looks like someone trying record numbers (R6) once a site has more than about 20 numbered pages | One unnecessary incident for each crawler. Nothing is blocked, because R6 only recommends | Proposed: accept in the lab, adjust to the site before a pilot |
| A visitor who tries only a few addresses, or ones that IGRIS does not know as sensitive, can still be missed, as can one who waits longer than 10 minutes between tries or keeps changing address | 62 of 200 went unnoticed with a public address list | Accepted for the lab (ADR-025). Do not add words from the test list, or it stops being a fair test |
| One request for a decoy config file or API route opens an incident | The organisation's own developers or security scanner can cause one | Look at this before a pilot |
| Decoy lists are visible in the public code | An attacker who studies IGRIS can recognise decoys | Founder decides before a pilot |
| Decoy pages still answer when the web app is down | Could reveal them during an outage | Accepted for the lab |
| Many large requests from one address can slow IGRIS | Affects both sides | Stricter limit before a pilot |
| A canary planted in content can get an agent revoked | A legitimate agent could be interrupted | Accepted in the lab; revisit before a pilot |
| R4 and R6 counts are lost on restart | A slow attacker could be missed once | Accepted for Stage 1 |
| A huge tool definition full of hidden characters delays traffic for about a second when the tools page is opened | A malicious tool server could annoy, not break in | Proposed: accept for the lab, limit definition size before a pilot |
| Claude Code is the only real MCP client tried | Others may behave differently | Try another before a pilot |
| The MVP is larger with both sides | Later first demonstration | Keep every milestone small and drop "Should" items first |
| Main differentiator is unconfirmed | Could change the product direction | Competitor comparison and interviews |
| Legal claims are unverified | Blocks any pilot with real data | Professional advice before Stage 2 |
| The explainer stated a wrong number of requests in 2 of 9 explanations | It now receives the true totals, but could still misstate them; IGRIS does not check numbers. The totals run until now, so an old incident of a busy agent also counts its later activity | Look at this in the next explanations by a real LLM |
| No real agent has been hijacked in our tests | Only scripts show that IGRIS detects a hijacked agent | Founder decides whether to try subtler attacks or another model before a pilot |
| The smaller model called a decoy by accident in 1 of 10 runs | More false alarms than with the larger model are possible | Measure ordinary runs with it |

## Open decisions

1. Who is the first user?
2. Is the core open source? Needed before any public release.
3. The [website plan](DEVELOPMENT_ROADMAP.md#after-m7-public-website-and-trailer): approve it, then choose the web address and contact method before publishing.
4. The [ARTEX defence plan](ARTEX_DEFENCE_PLAN.md): steps 1 to 3 are built. Approve [ADR-026](DECISIONS/README.md) as written, then decide on the rule changes in steps 4 and 5.

## Next tasks

1. Someone who has not seen IGRIS follows the README, timed, with a target of 15 minutes (M7 step 5). Skipped for now by the founder; the [test sheet](M7_README_TEST.md) is ready. M7 cannot be accepted as complete without it.
2. A few real API calls before release, with the founder's own key.
3. Founder holds five customer interviews with the [guide](CUSTOMER_INTERVIEWS.md).
4. Founder reviews both website pages: open `site/index.html` in a browser and follow "Research". Then the trailer.
