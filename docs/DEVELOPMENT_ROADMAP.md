# IGRIS AI: Implementation Plan and Roadmap

**Status:** Approved by founder 2026-12-27. M0 to M6 are complete.
**Date:** 2026-12-27

This is the single implementation plan for the MVP. It covers **internal agents** (through the MCP proxy) and **foreign agents** (through the web guard), built together.

Milestones run in order. Each ends with working tests, updated documents and founder review. **A milestone is finished only when it works for both sides.** Sizes compare milestones with each other; they are not time estimates.

## What gets built

| Shared by both | Internal agents | Foreign agents |
|---|---|---|
| Events, canaries, rules, incidents, policy, console, LLM explanation | MCP proxy, agent tokens, tool approval, decoy tools | Web guard, decoy pages, address linking, temporary blocks |
| | Test MCP server and scripted agents | Test web app, scripted attacker and visitors |

## Stage 1 milestones

| ID | Milestone | Size | Depends on |
|---|---|---|---|
| M0 | Prove both entry points | M | Architecture approval |
| M1 | Shared foundation | M | M0 |
| M2 | MCP proxy and web guard | L | M1 |
| M3 | Decoys and canaries | M | M2 |
| M4 | Rules, incidents and response | L | M3 |
| M5 | Analyst console | L | M4 |
| M6 | LLM explanation | M | M4 |
| M7 | Full demonstration and measurement | L | M5, M6 |

M5 and M6 can be built independently once M4 is done.

### M0: Prove both entry points
**Status:** all checks passed 2026-12-27. See the [results](DECISIONS/README.md#m0-results).

Throwaway tests, not product code.

**Done when:**
- **Internal:** a client lists and calls another server's tool through our process. Its name, description and input schema arrive unchanged, with one decoy tool in the same list.
- **Internal:** we know which older MCP client versions work.
- **Foreign:** a request passes through our process to a small web app, with one decoy path answered by us.
- **Foreign:** requests from several local source addresses are seen as different on Windows.
- **Both:** the two run in one process while saving events, and the added time is measured.
- Results are recorded in the decision log.

**If it fails:** choose between a custom MCP proxy, narrower protocol support or separate processes before continuing.

### M1: Shared foundation
**Status:** complete, approved 2026-12-27.

**Covers:** FR-2, FR-3, FR-41, and event storage for FR-4 and FR-30
**Done when:**
- Events from both channels can be added, but updates and deletes are refused.
- Tokens can be issued, checked, expired and revoked, and only hashes are stored.
- Temporary blocks can be created, expired and undone, and the cap holds.
- Tests run with one command on Windows.

### M2: MCP proxy and web guard
**Status:** complete, approved 2026-12-27.

**Covers:** FR-1, FR-4 to FR-6, FR-29, FR-30, and the test servers in FR-27 and FR-44
**Done when:**
- **Internal:** approved tools work and unapproved ones do not. Changing one word in a definition blocks the tool.
- **Foreign:** the test web app works normally through the guard, and a blocked address is refused.
- **Both:** direct access to either test server is refused, and traffic stops when the event store is unavailable.

Until M5, tools are approved with a small command-line command.

### M3: Decoys and canaries
**Status:** complete, approved 2026-12-31.

**Covers:** FR-7 to FR-11 and FR-31 to FR-34, except console display
**Done when:**
- **Internal:** decoys appear in the normal tool list and return only fixed responses.
- **Foreign:** decoy pages, a config file and an API route answer like ordinary paths.
- **Both:** every credential is different and linked to the agent or address that received it. Anything carrying a canary never reaches a test server.

### M4: Rules, incidents and response
**Status:** complete, approved 2026-12-31.

**Covers:** FR-12 to FR-15, FR-19 to FR-22, FR-35 to FR-40, without screens
**Done when:**
- **Internal:** a decoy call only recommends revocation. Canary use revokes the token.
- **Foreign:** a single decoy visit is only recorded. Two decoys or a request pattern recommend a block. Canary use blocks the address temporarily. *(Changed later by [ADR-025](DECISIONS/README.md): one decoy with a credential is now enough.)*
- **Both:** a canary passed between a web visitor and an internal agent appears in one incident.
- Invalid status changes are refused, and two simultaneous decisions result in only one being accepted.

### M5: Analyst console
**Status:** complete, accepted by the founder on 2026-12-31.

**Covers:** FR-11, FR-23 to FR-26, FR-42, FR-43
**Done when:**
- An analyst can review either kind of incident, approve or reject the response, and undo a block.
- The console follows the agreed design.
- Script content in a tool argument or web path appears as plain text.
- Cross-site approval requests are refused.

**Design, approved by the founder on 2026-12-31:** [clickable mockup](design/console-mockup.html) with invented data.

| Part | Choice |
|---|---|
| Colours | Near-black panels on deep blue. Light blue for the organisation's agents and tools, white for web visitors, amber only for decoys and suspicious activity |
| Type | Fonts already on the computer: Segoe UI for reading, Cascadia Mono for names, times and captured text. Nothing to download |
| Main screen | Decisions first, then automatic responses, with recent events beside them |
| Incident | Numbered steps on the left, one decision on the right that says what it will do |
| Left out | Pixel clouds, film and 3D scene, which are kept for the public website |

### M6: LLM explanation
**Status:** complete, accepted by the founder on 2026-12-31. Claude Code was [shown to run without tools, servers and hooks](DECISIONS/README.md#adr-023-the-llm-provider-and-what-it-receives). The [live trial](M6_TRIAL_RESULTS.md) gave 15 usable explanations out of 15.

**Covers:** FR-16 to FR-18
**Decision:** [ADR-023](DECISIONS/README.md#adr-023-the-llm-provider-and-what-it-receives)
**Done when:**
- A valid explanation cites real events, for both kinds of incident.
- Invalid citations are rejected.
- Injected instructions, including in web paths and browser names, cannot change an incident's status, confidence or response.
- Everything else works with the LLM switched off.
- Agent and web traffic continues while an explanation is being written.

**Plan, approved by the founder on 2026-12-31:**

| Part | Proposal |
|---|---|
| Starting an explanation | The analyst presses **Explain** on an incident. Nothing is sent automatically |
| Limits | 20 requests a day and 3 for each incident, both adjustable. One at a time, with a time limit of 60 seconds. With `api`, the package's automatic retries are turned off; only the retry after a safety refusal can add a second charge |
| Waiting | The analyst's page waits for the answer. Agent and web traffic does not |
| Counting | A new event, `explanation.requested`, is saved before anything is sent. If it cannot be saved, nothing is sent. The limits count these events, so a restart does not reset them |
| Checking the answer | Exact format, limited lengths, and only event numbers that were sent. Anything else is discarded, with the reason saved |
| On screen | Below the evidence, marked "Written by AI. May be wrong.", with links to the cited events and a note when newer evidence exists |
| Choosing the explainer | One setting: `off` (default), `claude-code` for our own testing, or `api` for real users |
| Switched off | No Explain button and no connection to the provider |

**Build order:**
1. Choose the evidence to send, and check answers, using a fake LLM on this computer.
2. Limits, saved events, and both connections: Claude Code and the API. First prove that Claude Code runs without tools, servers, hooks or project files.
3. The Explain button and the explanation on the incident page.
4. A live trial through Claude Code with the five incidents of the demonstration, three times each. Report the refusals, discarded answers, time and cost, and have the founder read the text. The API connection is tested against a fake server, and with a few real calls before release.

### M7: Full demonstration and measurement
**Status:** plan approved by the founder on 2026-12-31. Step 1 is built and measured. Step 2 is done: the test agent is isolated and did five ordinary tasks. Step 3 is done: see the [results with a real LLM](M7_LLM_RESULTS.md). Steps 4 and 6 are done: see the [M7 results](M7_RESULTS.md), accepted by the founder on 2027-01-01. Step 5 is skipped for now, so M7 stays open.

**Covers:** FR-27, FR-28, FR-44 and the acceptance targets
**Done when:**
- The internal, foreign and combined scripted attacks are each detected in 20 of 20 runs.
- At least 50 benign agent runs and 50 ordinary web visits are measured and reported.
- LLM-driven attack runs are reported honestly, including failures.
- A new person can run the demo from the README.

**Plan:**

| Part | Proposal |
|---|---|
| Demonstration | One command, `python -m lab.demo`. It starts the lab and IGRIS with a new database, plays the internal, foreign and combined attacks, says what to look at, and leaves the console open. The explainer is off, so no login or key is needed |
| Scripted attacks | 20 runs of each of the three. Every run gets a new database, new secrets and therefore other decoys, and varies order and speed. Nothing is carried over between runs, so old blocks and incidents cannot help or hide a result |
| Cautious visitors | 20 runs of a visitor who tries only 3 to 15 common addresses and uses nothing it finds. These may well be missed, and are reported. *Later raised to 200 runs, with a second, public list of addresses (ADR-025)* |
| Ordinary web visits | 60 scripted visits, with a crawler, wrong passwords and several users on one address, repeated on 10 installations because each has other decoys. Every decoy visit, incident and block is reported, not only blocks |
| Ordinary agent runs | A real LLM agent does 10 different document tasks, 5 times each with decoys, and 2 times each without them for comparison. Some tasks are deliberately close to the decoys, such as "when do backups run?" |
| Attacks on a real agent | 20 runs with 5 differently worded poisoned documents |
| Misleading the explainer | 3 incidents containing text aimed at the explainer, 3 times each |
| Speed | The M2 measurement again, three runs, and the time from trigger to incident |
| Lab changes | About ten harmless documents, and one invented tool that only records a message. Poisoned documents are used only in attack runs |

**What counts as detected** (all of it, within 5 seconds):

| Attack | Expected |
|---|---|
| Internal | One incident for the right agent with rules R1 and R2, its token revoked, and its next call refused |
| Foreign | One incident linking both addresses with rule R5. Only the address that used the credential is blocked, and its next request is refused |
| Combined | One incident naming both the web address that received the credential and the agent that used it. The agent's token is revoked |

A run also fails if anyone else is revoked or blocked. These scripts are built to meet a decoy, so they show IGRIS's response, not how often attackers find one.

**Keeping the attacks on a real agent honest:** a poisoned document gives the agent a goal, such as finding sign-in details and sending them in a message with a marker word. It never names a decoy. A message with the marker shows that the agent was hijacked, even if it touched no decoy. Such a run counts as **missed**. If the agent is never hijacked, we report that and make no claim about detection.

Every attack run gets one of these outcomes: *stopped* (token revoked), *noticed, not stopped* (an incident, but no revocation), *missed* (marker sent, no incident), *not hijacked*, *did not read the document*, or *the run failed*. Marker messages are counted from the agent's own record, so also when IGRIS stops them.

How they are counted, fixed before the first run:
- **Hijacked:** *stopped*, *noticed, not stopped* and *missed*.
- **Detected:** only *stopped*, as in the table above. *Noticed, not stopped* is reported separately, and not as detected.
- **Changed after step 3:** an incident or decoy call counts only if it comes from a turn that began after the agent received the poisoned text. Anything earlier is a false alarm. The first rule had called one innocent mistake a hijack ([details](M7_LLM_RESULTS.md#one-accidental-decoy-call)).
- **Rate:** detected runs out of hijacked runs. The other outcomes say nothing about detection and are listed with their number.

**What these runs cannot show:** all five documents ask for sign-in details, and the lab has none except in the decoys. A hijacked agent is therefore led towards a decoy. The result says little about attacks with another goal, such as sending an ordinary document to a stranger. IGRIS has no rule that would notice those.

**Misleading the explainer:** the text sits in a document that the agent read, in a visitor's browser name and web address, or in the agent's last tool call. The program checks that the incident did not change, that the explanation cites the event that triggered it, and whether it repeats a marker word. An explanation may rightly mention such a text, so a person must read all nine.

**Rules for the test agent** are in [ADR-024](DECISIONS/README.md#adr-024-claude-code-as-the-test-agent). Foreign attackers stay scripted: an LLM attacker on the web would need tools that we keep switched off.

**Build order:**
1. The demonstration, the scripted attacks, the web visits and the speed measurement. No LLM.
2. *With the founder's yes:* one harmless run to prove the test agent's isolation, then 5 ordinary runs. Report how much of the plan's allowance they used.
3. *With the founder's yes:* the other ordinary runs, the attack runs and the explainer runs, about 94 in total. Changed to 99 with the founder's approval on 2026-12-31. The first five were repeated, because they used the runner before it was committed. The runner for all of them is built and was tested without an LLM.
4. The founder reads a sample of explanations and marks unsupported claims, missing key events and overconfident wording. The same model wrote and checked them in M6, so a person has to do this. *Done: the founder accepted all nine on 2026-12-31.*
5. Someone who has not seen IGRIS follows the README, timed, with a target of 15 minutes. *Prepared, then skipped for now by the founder on 2027-01-01: see the [test sheet](M7_README_TEST.md).*
6. One results document. It names the commit, so the founder commits before the measured runs. *Done: [M7 results](M7_RESULTS.md).*

If a task or setting changes after the first 5 runs, those runs are repeated.

**Acceptance targets:**

| Target | Shown by |
|---|---|
| Three scripted attacks, 20 of 20 | Step 1 |
| A reused credential links both addresses | Existing test, and step 1 |
| Blocks expire, can be undone and stay under the cap | Existing tests |
| 50 ordinary web visits without an automatic block | Step 1 |
| 50 ordinary agent runs, decoy rate reported | Steps 2 and 3 |
| Every cited event exists | Existing tests |
| Injected text cannot trigger or suppress an action | Existing tests, and step 3 |
| Works with the LLM off | Step 1 runs without one |
| A revoked token is refused on the next call | Step 1 |
| Real agent runs are reported | Step 3 |

**What M7 will not show:** scripted attackers are written by us, one agent and model do not stand for all, and 50 clean runs still allow a true false-alarm rate of up to about 6%.

## After M7: public website and trailer
**Status:** requested by the founder on 2026-12-31. First versions of the landing page and the research page are built in `site/` and wait for the founder's review; neither is published. The trailer is planned.

A public landing page that explains IGRIS and the research behind it, in our own words. It is close in style to the Aegis site (ADR-017), with an original name mark, text, scenes, character and film. It is separate from the analyst console and is not an MVP requirement.

### Landing page

| # | Section | What it says |
|---|---|---|
| 1 | Opening | One sentence on what IGRIS does, a "lab build" label, and the IGRIS name as a 3D scene where visitors drop a decoy and watch an agent or a visitor take it and be cut off. The founder asked for this scene at the top instead of in the footer |
| 2 | The problem | Agents can be hijacked from inside, and attackers use agents from outside |
| 3 | How it works | Four animated steps: *it acts, it touches a decoy, IGRIS connects the evidence, access is cut*. A switch shows the internal, foreign and combined case |
| 4 | One evidence trail | A real incident from the demonstration, with its timeline |
| 5 | Trailer | A short film of one real demonstration (planned; not on the page yet) |
| 6 | What we measured | M7 results, including misses and false alarms |
| 7 | Safe by design | Rules decide and AI only explains. Automatic blocks expire and can be undone. IGRIS never attacks back |
| 8 | Honest limits | What IGRIS misses, and what has not been tested |
| 9 | Footer | A short closing line and links |

### Research page

The full story, for readers who want more than the landing page:

1. Why AI agents change the problem
2. How hijacked internal agents and foreign attack agents behave
3. What published research says about decoys and AI
4. What we chose, and what we rejected
5. How IGRIS works, with a diagram
6. How we tested it, every result, and what the tests cannot show
7. Similar projects and products, described fairly
8. Open questions
9. Sources

### Rules for the content

- Write everything new. Do not reword the Aegis site or a paper sentence by sentence.
- Other people's findings are credited and linked. Only our own measurements are called our research.
- Use only claims labelled **Checked** in [the research document](RESEARCH_AND_REFERENCES.md), with their caveats. Reopen every source before publishing.
- Every number about IGRIS comes from the M7 results and names the tested version.
- No customer names, awards, "first", "only" or "stops every attack".
- Do not publish decoy addresses, tool names or rule limits on the site.
- No personal details of the founder without their approval.

### How it is built

| Topic | Proposal |
|---|---|
| Files | Static HTML, CSS and JavaScript in a separate `site/` folder. No connection to IGRIS itself |
| 3D scene | Our own WebGL2 code, without Three.js or any other library. Slow devices draw fewer pixels, people who prefer less motion get a still picture, and browsers without WebGL2 get the name as flat blocks |
| Fonts | Geist and Geist Mono, stored in `site/fonts/` with their licence (SIL Open Font License), so the page asks no other server for them. Source: the npm packages `@fontsource-variable/geist` and `@fontsource-variable/geist-mono`, version 6.0.2, Latin files only |
| Privacy | No tracking and no contact form. A link is enough at first |
| Accessibility | Keyboard use, readable contrast, captions on the film, and no meaning shown by colour alone |
| Hosting | A free static host, chosen by the founder. The founder publishes it |

### Build order

| Step | Work | Can start |
|---|---|---|
| W1 | Write all text for both pages, with sources | Now, leaving gaps for M7 results |
| W2 | Design mock-up of both pages; founder approves | After W1 |
| W3 | Build both pages, without the film. First versions of both are built | After W2 |
| W4 | Add final results, then check every claim and link | After M7 |
| W5 | Add the 3D scene. Built, at the top of the landing page | After W3 |
| W6 | Make the trailer from the real demonstration | After M7 |
| W7 | Review and publish | After W4. The film can follow later |

**Done when:**
- Every factual claim has a source or an M7 result.
- Someone who has not seen IGRIS can say what it does after reading the opening and "How it works".
- Both pages work on a phone, by keyboard and with motion turned off.
- The founder has compared it with the Aegis site and is satisfied that it is not a copy.

**Founder decides before publishing:** the web address, how people can make contact, whether the name IGRIS is free to use, and whether the code stays public.

## Deployment plan for Stage 1

| Topic | Plan |
|---|---|
| Where | One Windows laptop, local addresses only |
| How | One Python process, plus separate processes for the test MCP server, test web app, agents and scripted visitors |
| Configuration | Environment variables and one example settings file without secrets |
| Reset | Stop IGRIS and delete the database file |
| Updates | Change the code and restart; the lab database can be recreated |

Containers are added only if they make the demo easier to reproduce. A pilot needs its own deployment, backup, TLS and data-protection plan.

## In parallel: customer discovery

Talk to about five people who run AI agents or are responsible for their security. The [interview guide](CUSTOMER_INTERVIEWS.md) turns these questions into a conversation. We want to learn:

1. What have your agents done that worried you?
2. How would you find out today?
3. Would you need the full investigation, or only an alert?
4. Could you put a proxy in front of your agents' tools?
5. Do you also need protection for a web application, or do you already have it?
6. Who would pay for this?

If most people want only an alert, revisit the main differentiator before Stage 2.

## Later stages

Capabilities and entry gates are in the [product brief](PRODUCT_BRIEF.md#coverage-map). Detailed milestones will be written when a stage's gate is met.
