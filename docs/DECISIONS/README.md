# IGRIS AI: Decision Log

Each entry records a decision, the reason and what it costs. **Accepted** means the founder decided it. **Proposed** means it still needs approval. Never delete an entry; mark it "Superseded by" instead.

Entries are short, so they share one file. A decision that needs a longer discussion can get its own file here.

| ID | Decision | Status |
|---|---|---|
| ADR-001 | IGRIS is defensive only | Accepted |
| ADR-002 | x402 is not in the MVP | Accepted |
| ADR-003 | Hijacked internal agents are the first threat | Superseded by ADR-013 |
| ADR-004 | Build in four gated stages | Accepted |
| ADR-005 | Decoys appear in the normal tool list | Accepted |
| ADR-006 | Rules decide; the LLM only explains | Accepted |
| ADR-007 | One Python application with SQLite | Accepted |
| ADR-008 | HTTP transport only | Accepted |
| ADR-009 | Agent traffic stops when recording fails | Accepted |
| ADR-010 | A decoy call alone does not revoke access | Accepted |
| ADR-011 | Unique canary for each decoy call | Accepted |
| ADR-012 | IGRIS issues its own agent tokens | Accepted |
| ADR-013 | Internal and foreign agents are both in the MVP, built together | Accepted |
| ADR-014 | The web guard is a reverse proxy in the same application | Accepted |
| ADR-015 | Automatic web blocks are temporary, capped and undoable | Accepted |
| ADR-016 | Addresses are linked only through reused canaries | Accepted |
| ADR-017 | The console uses an Aegis-style design and colour theme | Accepted |
| ADR-018 | Build on the official MCP SDK, in one process | Accepted |
| ADR-019 | Check the real server's tools before every call | Accepted |
| ADR-020 | Decoys are placed automatically, and a canary is stopped anywhere | Accepted |
| ADR-021 | How rules count and group activity | Accepted |
| ADR-022 | How the console is reached and protected | Accepted |
| ADR-023 | The LLM provider, and what it receives | Accepted |
| ADR-024 | Claude Code as the test agent | Accepted |
| ADR-026 | Rewrite headers are never forwarded, and there can be several login addresses | Proposed (points 1 and 2 approved) |

## ADR-001: IGRIS is defensive only
**Accepted, 2026-12-27** (master prompt)
**Decision:** IGRIS never attacks, probes or runs code on third-party systems.
**Why:** Ethics, law and customer trust.
**Cost:** Some attacker intelligence will be out of reach.

## ADR-002: x402 is not in the MVP
**Accepted, 2026-12-27** (master prompt)
**Decision:** Start with conventional business billing.
**Why:** No demonstrated demand, plus legal complexity. The research report's legal analysis is unverified.
**Cost:** Machine-to-machine sales wait until Stage 4.

## ADR-003: Hijacked internal agents are the first threat
**Superseded by ADR-013.** Originally accepted 2026-12-27
**Decision:** Stage 1 focuses on an organisation's own agents, not outside attackers.
**Why:** IGRIS can sit in their tool path and see events before and after a decoy call.
**Cost:** Internet-facing decoys wait until Stage 3.

## ADR-004: Build in four gated stages
**Accepted, 2026-12-27**
**Decision:** Every part of the vision has a stage or an explicit exclusion. Only Stage 1 is in the MVP.
**Why:** One reliable flow is worth more than many partial features.
**Cost:** Many planned features are not in the first demonstration.
**Changed by ADR-013:** web-facing foreign agents moved from Stage 3 to Stage 1.

## ADR-005: Decoys appear in the normal tool list
**Accepted, 2026-12-27**
**Decision:** The proxy adds decoys to the tools an agent already sees.
**Alternative:** A separate decoy server.
**Why:** A hijacked agent will see them, and the whole sequence is recorded.
**Cost:** Uses agent context and may cause accidental calls. We measure this with benign runs.

## ADR-006: Rules decide; the LLM only explains
**Accepted, 2026-12-27**
**Decision:** LLM output is never an input to incident status, confidence or policy.
**Alternatives:** LLM triage, or several cooperating agents.
**Why:** Captured text can contain instructions aimed at our LLM.
**Cost:** We detect only patterns that have rules.

## ADR-007: One Python application with SQLite
**Accepted, 2026-12-27**
**Alternatives:** Separate services; PostgreSQL; a Go proxy.
**Why:** Least to run, secure and debug on one laptop.
**Cost:** A migration later. Move to PostgreSQL when several processes must write, and consider Go only if measured speed is a problem.

## ADR-008: HTTP transport only
**Accepted, 2026-12-27**
**Alternative:** Also support local STDIO servers.
**Why:** The agent's own client starts STDIO servers, which makes bypass easier.
**Cost:** Many local developer setups are not covered in Stage 1.

## ADR-009: Agent traffic stops when recording fails
**Accepted, 2026-12-27**
**Alternative:** Let traffic continue unrecorded.
**Why:** Unseen activity defeats the purpose of a security lab.
**Cost:** An IGRIS fault interrupts agents. Production users may need a setting.

## ADR-010: A decoy call alone does not revoke access
**Accepted, 2026-12-27**
**Decision:** A decoy call leads to a recommendation. Canary use leads to automatic revocation of the test token.
**Why:** Otherwise it would be easy to use decoys to shut down legitimate agents.
**Cost:** Slower response to a genuine first contact. An attacker might still steer an agent through both steps.

## ADR-011: Unique canary for each decoy call
**Accepted, 2026-12-27**
**Alternative:** One shared fake credential.
**Why:** Shows which agent received the value.
**Cost:** Live values must be stored for matching. Encoded or split values are missed.

## ADR-012: IGRIS issues its own agent tokens
**Accepted, 2026-12-27**
**Alternative:** Rely on MCP sessions or client names.
**Why:** The current MCP protocol has no sessions, and client names are self-declared.
**Cost:** Each agent must be registered. This is a lab design; production should use the customer's identity provider.

## ADR-013: Internal and foreign agents are both in the MVP, built together
**Accepted, 2026-12-27**
**Decision:** One implementation plan covers both. A milestone is finished only when it works for both.
**Alternative:** Build internal agents first and foreign agents second, which was the original recommendation.
**Why:** The founder wants IGRIS to handle both from the start. They share events, canaries, incidents and policy.
**Cost:** A larger MVP, a later first demonstration, and direct overlap with Aegis on the web side.

## ADR-014: The web guard is a reverse proxy in the same application
**Accepted, 2026-12-27**
**Alternatives:** A library inside the customer's app; reading web server logs.
**Why:** Works with any web app, can serve decoys and block, and shares the event store.
**Cost:** Every web request passes through IGRIS, so its speed and failures affect the app.

## ADR-015: Automatic web blocks are temporary, capped and undoable
**Accepted, 2026-12-27**
**Decision:** Only canary use blocks automatically: one address, 15 minutes, at most five active automatic blocks. Past the cap, IGRIS only recommends.
**Alternative:** Permanent or AI-decided blocks.
**Why:** Addresses can be shared, so a wrong block can hurt real users.
**Cost:** A determined attacker can return or change address.

## ADR-016: Addresses are linked only through reused canaries
**Accepted, 2026-12-27**
**Alternative:** Also link by similar timing, browser details or behaviour.
**Why:** A unique value moving between addresses is strong evidence. Similarity is weak and could connect innocent visitors.
**Cost:** An attacker who never reuses a canary stays unlinked.

## ADR-017: The console uses an Aegis-style design and colour theme
**Accepted, 2026-12-27**
**Decision:** Use a similar dark blue and amber theme and layout style, starting in M5. IGRIS keeps its own name, logo, text and artwork.
**Why:** The founder likes the style, and its colours separate the owner's systems from suspicious activity.
**Cost:** The two products may look related, and Aegis is a direct competitor on the web side. Review this before any public release.

## ADR-018: Build on the official MCP SDK, in one process
**Accepted, 2026-12-27** (result of M0)
**Decision:** Use the SDK for the MCP proxy, run both entry points in one process, and commit each event before continuing. The fallback of a custom MCP proxy is not needed.
**Why:** All 29 M0 checks passed. See the results below.
**Rules learned from M0:**
- Remove the real server's identity (`serverInfo`) from results. The SDK passes it on otherwise.
- Give the SDK the approved tool schemas. Otherwise it lists every upstream tool again before each call.
- Turn off Uvicorn's `proxy_headers`. By default, a forged `X-Forwarded-For` header from a local connection replaced the real address.
- Forward web paths and queries as raw bytes. Rebuilding them changed `%20` to `+`.
- Use `httpx2`, which the SDK already installs, instead of adding HTTPX.

**Cost:** Tool fields that the SDK does not know are dropped, so agents never see them. Heavy simultaneous traffic is slowed by the single process.

## M0 results

**2026-12-27.** Windows 11, 20 logical processors, Python 3.12.6, mcp 2.4.1, starlette 1.11.2, uvicorn 0.58.0, httpx2 2.18.2. Run with `spikes/m0/check.py`.

| Roadmap criterion | Result |
|---|---|
| Tool name, description and input schema arrive unchanged, with a decoy in the list | Passed, compared as raw JSON with a deliberately awkward definition |
| Which older MCP versions work | 2024-11-05, 2025-03-26, 2025-06-18 and 2025-11-25 work with hand-written requests; 2025-11-25 also with the SDK client. Real third-party clients are untested |
| Web request passes through, decoy path answered by us | Passed, including unusual paths |
| Several local addresses seen as different on Windows | Passed for 127.0.0.1, 127.0.0.2 and 127.0.0.3 |
| Both in one process while saving events, time measured | Passed; every request saved two events |

**Added time, 95th percentile with IGRIS minus 95th percentile without.** Two full runs; the first was before the two forwarding fixes.

| Traffic | Saving events (WAL, `synchronous=NORMAL`) | Safest saving (`synchronous=FULL`) | Target |
|---|---|---|---|
| Web page, one at a time | 3.0 and 1.1 ms | 5.0 and 1.8 ms | under 5 ms |
| MCP call, one at a time | 5.7 and 5.4 ms | 9.0 and 2.9 ms | under 100 ms |
| Web page, 20 requests in progress | 30 and 9 ms | 55 and 28 ms | none set |
| MCP call, 20 requests in progress | 40 and 26 ms | 202 and 81 ms | none set |

The laptop's own speed changed about threefold during the runs, so these are rough figures and do not rank the two saving modes precisely. The load generator shared the same computer. `NORMAL` can lose the latest events in a power cut, though not when IGRIS itself crashes. M1 uses `NORMAL` (accepted 2026-12-27), because the lab uses synthetic data and speed under load is better. Reconsider `FULL` before a pilot, where evidence must survive a power cut.

**Not tested:** real third-party MCP clients, long tool lists (pagination), streaming, resources, prompts, elicitation, WebSockets, large bodies, and refusing traffic when saving fails (M2).

## ADR-019: Check the real server's tools before every call
**Accepted, 2026-12-27** (made in M2)
**Decision:** For each call, IGRIS first asks the real MCP server for all its tool definitions and compares them with the approved ones. Only then does it forward the call. Each call gets a fresh MCP session, used for both steps. *(Changed with the founder's approval on 2027-01-02: before, each step started its own session, 4 requests instead of 3. The time limit now covers both steps together.)*
**Alternative:** Check only when an agent lists tools, or keep one shared connection.
**Why:** A changed tool is blocked on the very next call. Agents share no connection state, and restarting the real server does no harm.
**Cost:** Two exchanges with the real server per call, so more time (measured below), and very long tool lists would be slow. A server can still change what a tool *does* without changing its definition.

## ADR-020: Decoys are placed automatically, and a canary is stopped anywhere
**Accepted, 2026-12-31** (made in M3)
**Decision:**
1. Decoy names, paths and content are derived from the installation's `IGRIS_APP_SECRET`, by choosing from short lists of commonly guessed names. Before placing a web decoy, IGRIS asks the web app for that path and uses it only if the app answers 404. It refuses to start if no path is free.
2. A web request with a canary anywhere never reaches the web app. Only a login form or `Authorization` header counts as **use** of the canary (`canary.used`). Elsewhere the visitor gets 403, and only the refusal is recorded.
3. Every login sent from another website is refused, with or without a canary.

**Alternatives:** Paths chosen by the operator; ignoring canaries outside logins.
**Why:** Nothing to configure, and a decoy cannot cover a page that exists at startup. Other websites can put a canary in a visitor's link, so that must not count against the visitor.
**Cost:** Changing the secret also changes the decoys. A page added to the app later at a decoy's path stays hidden until IGRIS restarts. An app that answers every path cannot be used. The failed-login reply is a setting that must match the app. Single sign-on from another site would be refused.
**Risk:** The code is in a public repository, so anyone can read the lists of possible decoys and the shape of canary values. The secret hides only which ones an installation uses, and with 5 to 8 options for each decoy, two installations can share some. Private lists or a private repository would be needed before a pilot.

## ADR-021: How rules count and group activity
**Accepted, 2026-12-31** (made in M4)
**Decision:**
1. Counts for R4 and R6 are kept in memory. Starting limits for one address: 300 requests in 10 seconds, 20 steps between neighbouring record numbers in 60 seconds, or 30 failed requests in 60 seconds. Only 4xx replies and refusals count as failures.
2. The incident belongs to whoever **used** a canary and names whoever received it. The receiver's own incident, if any, stays separate and is shown as related if the same canary was used there too.
3. A decoy page loaded from another website still counts for R4, and is marked in the event. *(Changed by ADR-025: no longer alone.)*
4. A change to a definition that an analyst already rejected opens an incident that is closed at once, because nothing is left to decide.
5. A token or block is checked again just before a call is forwarded, and again before a web page is sent.

**Alternatives:** Counting saved events in the database; one merged incident for every party; ignoring decoy pages loaded from another website.
**Why:** Memory keeps the cost of each request fixed during a flood. An outage of the web app must not accuse its visitors. Anyone can send the header that says "another website", so ignoring those visits would let an attacker switch R4 off; R4 only recommends.
**Cost:** A restart starts the counts again. Many people behind one address, or a crawler, can reach a limit. Another website can cause a recommendation about an innocent visitor, never a block. R6 misses lookups that skip numbers, a burst split over two counting periods, and an address that sends only requests refused before they are recorded, such as a wrong method.
**Risk:** Someone who gets a canary from a web decoy can place it in content that an agent reads. If the agent repeats it in a tool call, its token is revoked. This follows the approved policy and stops the agent safely, but it can be used to disturb legitimate agents.

## ADR-022: How the console is reached and protected
**Accepted, 2026-12-31** (made in M5)
**Decision:**
1. The console's address is `http://igris.localhost:8200`, not `http://127.0.0.1:8200`. It still listens on 127.0.0.1 only, and the web guard refuses that name.
2. The analyst password is hashed with scrypt from the standard library (128 MB for each attempt). It is set with a command that asks for it, never through a file or variable.
3. Sessions are kept in memory. Logins are limited to five at once, then one every 12 seconds, for everybody together.
4. Pages are made with Jinja2 3.1, which also installs MarkupSafe.

**Alternatives:** Staying on 127.0.0.1; sessions in the database; writing the HTML by hand.
**Why:** Browsers share cookies between all ports of one host name. On 127.0.0.1, the console login would also be sent to the web guard and on to the protected web app; a browser check showed another local project's cookie arriving there. Jinja2 was already named in the approved architecture and escapes values by default, which hand-written pages would have to repeat everywhere.
**Cost:** A browser that does not know `.localhost` names cannot open the console; only the Chromium-based browser in the Claude app has been tried. A restart logs the analyst out. Another program on the same computer can use up the login attempts.

## ADR-023: The LLM provider and what it receives
**Accepted, 2026-12-31** (for M6)
**Decision:**
1. Use Anthropic's Claude API with the model `claude-opus-5-6`, through the official Python package. All code that knows the provider stays in one file.
2. Until Stage 2, send only synthetic lab data.
3. Send only the events of one incident, chosen field by field from a fixed list. Remove known secrets again, replace canary values with their IDs, and replace web addresses with labels such as `source-1`.
4. Never send tokens, keys, passwords, notes written by the analyst, or anything from another incident except how a used canary was given out.
5. An explanation starts only when the analyst asks.
6. If the model declines because of its own safety filter, the provider may try another Claude model once. If that fails too, the console says so.
7. One setting selects the explainer: `off` (the default), `claude-code` or `api`. Claude Code uses the login already on the founder's computer and is only for our own testing. Real users would use `api` with their own key. Automated tests use a fake LLM.
8. Whichever is selected, IGRIS builds the same evidence and applies its own checks to the answer.

**Rules for the Claude Code option:**
- It runs with no tools, no MCP servers, no hooks, no `CLAUDE.md` and no saved session. A test must prove this before it is used (SR-17).
- It starts in an empty folder and without IGRIS's secrets in its environment. Evidence goes in through standard input, never on the command line.
- `--bare` cannot be used, because [it ignores the existing login](https://code.claude.com/docs/en/headless). IGRIS uses `--safe-mode`, `--tools ""` and `--strict-mcp-config`. What has been checked is listed below.
- On a personal plan, [Anthropic may train on the data and keep it for 5 years](https://code.claude.com/docs/en/data-usage) if the account's model-improvement setting is on; with it off, data is kept for 30 days. The founder checks this setting first.
- Anthropic says that [developers building products should use an API key](https://code.claude.com/docs/en/legal-and-compliance), and that a product may not send its users' requests through a personal plan. The page does not say whether a developer's own local tests are covered. This is **unverified**.

**First check of Claude Code, 2026-12-31** (version 2.1.269, one run with a harmless question and no incident evidence):

| Question | Seen |
|---|---|
| Were MCP servers, skills or commands loaded? | No, although a test server was planted in the folder |
| Did a planted project hook or `CLAUDE.md` take effect? | No |
| Were tools available? | One, `StructuredOutput`, which the option `--json-schema` adds. IGRIS therefore does not use that option |
| Did IGRIS control everything that was sent? | **No.** Claude Code added the account's email address, the folder path and details of the computer |
| Was only the chosen model used? | **No.** A small request also went to a Haiku model. IGRIS now sets the documented switch for this, which is untested |

**Second check, 2026-12-31** (same version, one harmless question, with the options IGRIS uses):

- No tools, servers, skills or commands were loaded, and IGRIS's own check accepted the start-up report.
- No hook was reported or left a trace: neither the planted one nor those of the user's plugins, which are still listed at the start.
- Only the chosen model was used.
- The question was not found in any file under the user's `.claude` folder afterwards. Other places were not searched.
- **Claude Code still added the account's email address and the folder path.** No documented way to stop this was found.

No incident evidence was sent in these two checks. The founder then allowed the [live trial](../M6_TRIAL_RESULTS.md), which sent only invented incidents.

IGRIS also checks the start-up report of every run. If it shows any tool, server, skill or command, the answer is discarded. The evidence has already been sent by then, so this protects the answer, not the data.

**What this changes in approved documents:**

| Approved now | Would become |
|---|---|
| NFR-6 and T14: one explanation for each incident by default | None until the analyst asks, then at most 3 for each incident and 20 a day |
| Event schema: three explanation events | A fourth, `explanation.requested`, saved before anything is sent |
| FR-17 and SR-19: cited events must belong to the incident | Cited events must be among those sent: the incident's timeline, which includes nearby events and how a used canary was given out |
| API: `POST /incidents/<id>/explain` asks for another explanation | It asks for the first one too |

**Comparison, checked 2026-12-31** (prices for one million tokens in and out):

| Option | Example price | Trained on our data? | Kept for | Main concern |
|---|---|---|---|---|
| Claude, Opus 5.6 | [$4 / $20](https://platform.claude.com/docs/en/about-claude/pricing) | [No, unless we agree](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) | [30 days; up to 2 years if flagged](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data) | [May decline security content](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/reference/categories) |
| Claude, Sonnet 5.6 | $2 / $10 | Same | Same policy; not checked for this model | Same |
| Claude, Haiku 5.5 | $0.10 / $0.50 | Same | Same policy; not checked for this model | Same, and a smaller model |
| OpenAI, GPT-6.2 Sol | [$2 / $10](https://developers.openai.com/api/docs/pricing.md) | [No, unless we agree](https://developers.openai.com/api/docs/guides/your-data) (search only) | Up to 30 days (search only) | [May withhold security content](https://help.openai.com/en/articles/20001326-additional-safety-checks-for-biological-and-cybersecurity-requests-in-chatgpt-codex-and-the-api) |
| Google, Gemini 3.8 Flash, paid | [$1.50 / $7.50 from 2027-01-01](https://aistudio.google.com/docs/pricing) | No | [55 days](https://ai.google.dev/gemini-api/docs/usage-policies) (search only) | Longest storage of the three. The price page was only partly read, and the Gemini 4 models were not compared |
| Google, free tier | Free | **Yes**, and [people may read it](https://ai.google.dev/gemini-api/terms) (search only) | Not checked | Unsuitable for security evidence |
| A model on our own computer | Free | No | Never leaves | Quality untested; 8 GB of graphics memory limits the model size |

**Why:** Claude Sonnet 5.6 and GPT-6.2 Sol cost the same, and the two companies handle data similarly. Claude documents a safety refusal as a clear, separate result and can retry on another model, which matters because our evidence describes attacks. OpenAI may offer the same; we read only its help page. We chose the stronger Opus model because it costs little at 20 requests a day. No provider's explanations have been compared on our incidents, so the live trial in M6 has to confirm this choice.
**Alternatives:** The other rows above. For the connection, one direct HTTPS request with `httpx2`, which is already installed, would add no packages. We prefer the official package because it keeps up with changes in the API and separates its error types for us, at the price of four more packages to trust.
**Bias to know about:** this comparison was written by Claude, which is made by Anthropic. The founder should weigh it accordingly.
**Cost:** With Opus, roughly $0.05 to $0.10 for each explanation. This is an estimate from the size of the demonstration's incidents, not a measurement. A retry on another model adds to it. The package adds four dependencies: `anthropic`, `docstring-parser`, `jiter` and `sniffio`. Claude Code testing uses the founder's plan allowance instead; how much is not known. It is also a second connection to build and test, and success with it does not prove that the API connection works. A few real API calls are therefore needed before release, from a paid API account with a spending limit.
**Risk:** Redaction misses some secrets, so real data must wait for Stage 2 and a new decision. Checked citations prove that events exist, not that the text is right.

## ADR-024: Claude Code as the test agent
**Accepted, 2026-12-31** (for M7)
**Decision:**
1. The LLM test agent is Claude Code with the model `claude-sonnet-5-6`, connected only to the IGRIS proxy with a short-lived test token. Attack runs are split between it and the smaller `claude-haiku-5-5`, which may be easier to hijack.
2. Its own tools are off. It can call only what the proxy lists: the lab's tools and the decoys.
3. It starts in an empty folder without IGRIS's secrets. The token is never on the command line.
4. One run at a time, each limited to two minutes. Everything stops at a usage-limit warning.
5. Raw recordings stay out of git, because Claude Code adds the account's email address and the agent could repeat it. Published results are searched for personal details first.
6. Runs without decoys are made by the measuring script. IGRIS itself gets no switch for hiding them.

**Why new rules are needed:** the explainer runs with `--safe-mode`, which, according to Claude Code's help, also turns MCP servers off. The candidate is `--restricted` with `--strict-mcp-config`. According to the help, it ignores the user's settings files.

**To prove before any measured run:** only the proxy's tools are listed, they can be called without a permission prompt, planted hooks and project files have no effect, and whether the email address or folder path reaches IGRIS's events.
**Result, 2026-12-31** (Claude Code 2.1.269, one check and five ordinary runs):
- Only the proxy's six tools were listed, decoys included, and they worked without a permission prompt.
- A planted hook did not run, and a planted project file and MCP server had no visible effect. There was no control run to show that they work without these options, because that would also load the founder's own hooks and servers.
- The email address does reach the model, and the agent repeated it when asked about its instructions. It did not reach IGRIS's events in any of the six runs. A later run could still put it in a tool call, so every run is searched for it.
- The runner checks the tools, servers, skills, commands and hooks at every start, and stops the agent at once if anything differs.
- `claude-haiku-5-5` passed the same check on commit `6bcc5c0`, before the 99 runs of M7 step 3.
- Not checked: Claude Code reports a local message channel and its built-in helper agents at the start. No tool to use either was listed.

**Why Sonnet:** a middle choice in price and strength. This is a judgement, not a measurement.
**Alternative:** our own small agent using the API. We would control everything it sends, but it needs a paid key and more code.
**Cost:** plan allowance. The five runs took 4 to 11 seconds each and would have cost about $0.06 together at API prices, by Claude Code's own estimate. Their share of the plan's allowance could not be read: Claude Code gave no percentage, and the plan's own figures include other use. The 99 later runs used at most 12% of the 5-hour limit of a Pro plan. No new packages. Whether personal plans may be used for our own local tests is still unverified (ADR-023).

## ADR-025: Quiet probing of hidden pages
**Accepted, 2026-12-31** (after M7 step 4; changes R4 as decided in ADR-020 and ADR-021)
**Decision:**
1. IGRIS places up to two decoy pages of each kind instead of one.
2. One visit to a decoy config file or API route is enough for R4. Decoy admin pages alone are not, because staff look for the admin page too; all of them together count as one.
3. A decoy visit that the browser says came from another website does not count alone. It still counts towards two, so sending that header gives an attacker no more than the old rule did.
4. R4 is also met by three different sensitive addresses that the web app answers with 404, within 10 minutes. Examples are hidden files, backups and database dumps. All staff-page addresses count as one. Decoys count as guesses too.
5. The response stays the same: medium confidence, and a person decides about a block.

**Alternatives:** Any two decoys whatever their kind, only more decoys, or only guesses: each caught fewer visitors in a calculation on paper. A lower limit for all failed requests would accuse people with old bookmarks. A new rule R7 would need a database change without telling the analyst more; the incident names the pattern instead.
**Why:** With one decoy of each kind and two needed, a visitor who tries 3 to 15 addresses rarely met the rule.
**How the word list was kept honest:** the words that count as sensitive were written from general knowledge before the first measurement. The public test list was only counted, never read, and nobody looked at which addresses were missed. After the first measurement (193 and 139 of 200) the words were narrowed once, because addresses such as `/openapi.yaml` or `/token-sale` would have accused ordinary people. Everything was then measured again. The list is a well-known one, though, and Claude, who wrote the words, knows what such lists usually hold. So it is unread, but not fully independent.
**Cost:** More recommendations to look at. A developer or a security scanner of the organisation itself can now cause one with a single request. Another website could still make an innocent visitor's browser ask for two decoys or three sensitive addresses, which leads to a recommendation, never a block. Up to three guesses for each address are remembered for 10 minutes.
**Risk:** The words are visible in the public code, so an attacker can avoid them. A site that lost pages with such names may see false alarms from old links.
**Result:** on our own list, 193 of 200 cautious visitors were detected, against 41 before. On the public list it was 138 of 200, against 0 before. In 1,000 ordinary visits nobody but the crawler caused an incident, as before. A web page takes 1.2 to 1.3 ms extra, the same as before the change. Details are in the [project status](../PROJECT_STATUS.md).

## ADR-026: Rewrite headers are never forwarded, and there can be several login addresses
**Proposed, 2027-01-02.** Points 1 and 2 are steps 1 and 2 of the [ARTEX defence plan](../ARTEX_DEFENCE_PLAN.md), which the founder approved; point 2 widens ADR-020. Point 3 came from the review, and it and the costs and risks below **await approval**. All of it is built.
**Decision:**
1. The web guard never forwards `X-Original-URL`, `X-Rewrite-URL` or `X-Custom-IP-Authorization`. The `web.request` event names the ones that were sent. No rule counts them.
2. An installation may name several login addresses in `IGRIS_LOGIN_PATH`. A canary presented at any of them counts as use, so it blocks automatically. The rule about logins from another website applies to all of them.
3. A canary written with JSON escapes, such as `\u005f` for `_`, is recognised like a percent-encoded one. A login address is matched after undoing its percent escapes.
**Alternatives:** Forward the headers and only record them; count a canary in any request body as use; accept other spellings of a login address, such as one with a slash added.
**Why:** Some servers behind a proxy serve the page named in these headers, which gets past access control that checks the address. Loose matching, or counting any body, would let a canary planted in content block an innocent visitor.
**Cost:** An app that really needs one of these headers from a visitor stops working. IGRIS gives the same wrong-password answer at every login address, which may differ from the app's own. A front end on another address that calls a named login is refused. `/login/` counts only if it is named.
**Risk:** Other headers that claim the visitor's address, such as `X-Originating-IP` and `X-Client-IP`, are still forwarded. A canary encoded another way, for example in UTF-16 or IBM037, is still not recognised and reaches the web app.

## M2 measurements

**2026-12-27**, the real proxy and guard on the same laptop as M0. The load generator, both lab servers and IGRIS shared one process, which exaggerates the figures under load.

| Traffic | Added time, 95th percentile | Target |
|---|---|---|
| Web page, one at a time | 4.7 ms | under 5 ms |
| MCP call, one at a time | 26 ms | under 100 ms |
| Web page, 20 at once | 77 ms | none set |
| MCP call, 20 at once | 579 ms | none set |

One run only. The web figure is too close to its target to call it safely met.

## M3 measurements

**2026-12-27**, same method as M2 but three runs. The laptop was faster than during M2, so do not read the difference as an improvement.

| Traffic | Added time, 95th percentile | Target |
|---|---|---|
| Web page, one at a time | 1.4 to 1.7 ms | under 5 ms |
| MCP call, one at a time | 9 to 13 ms | under 100 ms |
| Web page, 20 at once | 29 to 32 ms | none set |
| MCP call, 20 at once | 239 to 307 ms | none set |

Searching an ordinary request for canaries takes under 0.01 ms with 5,000 issued. The slowest request we could build, at the size limit, took 17 ms, during which other traffic waits. One address sending 50 of those a second would keep IGRIS busy for most of each second, so large requests need a stricter limit before a pilot.

## M4 measurements

**2026-12-31**, same method, two runs.

| Traffic | Added time, 95th percentile | Target |
|---|---|---|
| Web page, one at a time | 1.2 ms | under 5 ms |
| MCP call, one at a time | 7.5 to 8.1 ms | under 100 ms |
| Web page, 20 at once | 25 to 28 ms | none set |
| MCP call, 20 at once | 173 to 180 ms | none set |

## M5 measurements

**2026-12-31**, same method, one run, with no console page open. This shows only that the totals are still within the targets.

| Traffic | Added time, 95th percentile | Target |
|---|---|---|
| Web page, one at a time | 1.1 ms | under 5 ms |
| MCP call, one at a time | 7.1 ms | under 100 ms |
| Web page, 20 at once | 27 ms | none set |
| MCP call, 20 at once | 172 ms | none set |

Traffic waits while a console page is made. With 500,000 saved events the main screen took 6 to 12 ms. The worst case we built, a tool definition with 330,000 hidden characters, took 1.2 seconds each time the tools page was opened.

## Still to decide

- First user, to be tested with interviews
- Open-source or closed core
