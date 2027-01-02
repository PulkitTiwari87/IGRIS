# IGRIS AI: ARTEX Analysis and Defence Plan

**Status:** Steps 1 to 3 are built and tested. Their decision record, [ADR-026](DECISIONS/README.md), awaits approval. Steps 4 to 6 are proposed, not built. M7 is still open.
**Date:** 2027-01-02

## In short

- ARTEX is an AI agent that finds and exploits weaknesses by itself. The FBI reports real intrusions with it.
- IGRIS today raises an incident for sustained address guessing and record walking from one address, and blocks whoever uses a fake secret to log in.
- It raises **nothing** for attack content sent to pages the app really has.
- The web guard passed through three headers that ARTEX uses to get past access control. **It now removes them.** No bypass was ever shown: the lab app ignores them.
- ARTEX can also go after an organisation's own AI agents. IGRIS has not been shown to catch a real agent hijacked that way.
- IGRIS is a lab build. **It is not ready to protect an organisation's real data.**

## What was read

The repository `BaaRai/ARTEX`: main at `4f5d950b9` and release `v0.7.3.1`. It had 13,439 commits, 356 branches and 2,476 pull request references. The history was searched by keyword. The files on the agent loop, attack testers, disguise, honeypot detection and bot checks were read in part, with a few playbooks. Large parts (`server/`, `db/`, `sandbox/`, `web/`) were mostly not read. **Nothing from it was run.**

The repository presents an authorised testing tool. The evidence that it is used for attacks comes from the advisory below, not from the code.

## How ARTEX works

```mermaid
flowchart LR
    O[Operator: goal and scope] --> P[Planner, an LLM]
    P -->|intents| W[Workers, LLMs in parallel]
    W --> S[Sandbox: shell tools and built-in testers]
    S --> X[Recording proxy]
    X --> T[Target]
    T --> X
    X -->|requests and answers| G[(PostgreSQL: asset graph and exploration graph)]
    W -->|facts and findings| G
    G --> P
```

| Part | What it does |
|---|---|
| Panel | Web interface and API in one Go program, with PostgreSQL |
| Planner and workers | The planner reads the two graphs and hands small tasks to several workers |
| Two graphs | What exists on the target, and what was tried with what result |
| Tools | Shell programs (such as nmap and ffuf) and built-in testers for SQL injection, race conditions, request smuggling, firewall bypass, hidden parameters, GraphQL and sign-in tokens, with its own callback server |
| Recording proxy | Keeps requests and answers as evidence, and can slow the traffic down |
| Playbooks | Written instructions the workers load for a kind of target |
| Model | Any outside LLM provider, or a local one |
| Approval and scope controls | Set by whoever runs it. They do not protect a victim |

It also analyses source code, binaries, Android apps, and exported cloud and directory data.

### What a defender should know

| Behaviour | Where it exists |
|---|---|
| Firewall tricks: unusual text encodings, split chunks, multipart and repeated parameters | Released |
| Many requests in one packet to win a race; request smuggling | Released |
| Recognises decoy pages by headers unlike the real app's, and generated honeypots by slowness, text addressed to AI, or inconsistent answers | Released |
| Treats what a target returns as data, and is told not to follow instructions in it | Released |
| Can pace itself at 2, 5 or 20 requests a second; off by default | Released |
| Can send traffic through an outgoing proxy chosen from a list, and set the User-Agent | Released |
| Rewrites addresses and headers to get past access control (`X-Original-URL`, `..;/` and others) | Main only |
| Guesses hidden parameters; recognises a Cloudflare Turnstile page | Main only |
| Browser-like TLS disguise, Tor address rotation, honeypot-spotting and stealth playbooks | Unmerged pull requests only |

So blocking by User-Agent, TLS fingerprint or address alone is weak, and planting instructions for the agent is not something to rely on.

## Seen in real intrusions

From the [FBI FLASH-20261113-001](https://www.ic3.gov/csa/2026/261113.pdf) of 13 November 2026:

- Used by several groups since at least August 2026, against finance, government, technology, defence, health, telecom and other sectors.
- South Korean financial institutions lost personal data of about 67,000 people. In a supply chain attack, sign-ins were attempted to more than 2,250 customer tenants.
- Some intrusions reached privileged access in under three hours.
- The traffic is noisy: many requests, records walked in order, 500 or more guessed directories, residential proxies and Tor.
- The original author removed the project in October 2026. Copies continue it; the repository above is one.

## What IGRIS did before steps 1 to 3

Tested on one computer with the IGRIS lab servers and invented data. The requests are our own imitation, in [`spikes/artex/probe.py`](../spikes/artex/probe.py). Running it now shows the three headers removed.

```text
.venv/Scripts/python spikes/artex/probe.py
```

| What the attacker does | What IGRIS did | Verdict |
|---|---|---|
| Fetches one decoy config file | R4 incident, block recommended | Seen |
| Takes a fake secret and logs in with it, or sends it as `Authorization`, from another address | That address is blocked at once (R5) | Stopped |
| Uses the fake secret at a second login address, as JSON | Refused, but no incident for that address | Gap |
| Sends injection strings, an unusual encoding and a rewrite header to real pages | No incident | Not seen |
| Reads 25 records in a row, or makes 35 wrong logins, from one address | R6 incident, block recommended | Seen |
| Guesses 3 sensitive addresses that do not exist | R4 incident, block recommended | Seen |
| Sends `X-Original-URL`, `X-Rewrite-URL`, `X-Custom-IP-Authorization` | **Passed to the web app unchanged** | Open gap |
| Sends `X-Forwarded-For` or `X-Real-IP` | Replaced or removed | Safe |
| Sends four request-smuggling shapes | One rebuilt cleanly, three refused with 400. The refused ones leave no record | Not passed on, not recorded |
| Spells a decoy address differently | No decoy served | No incident from one try |
| Tries 40 bad tokens on the MCP proxy | All refused, no incident | Not alerted |
| Reads the same decoy twice | A different secret each time | Can give it away |
| Puts the fake secret in an address query | 403, where a made-up string gets 200 | Can give it away |
| Judges our decoys with its released header rule | All looked real, even when real pages sent more headers | Not called traps by this rule |

The last row is our own rewrite of ARTEX's rule, not ARTEX itself. It passes because IGRIS copies the headers of the app's "not found" answer, and the rule trusts what looks like it. ARTEX's detector for generated honeypots was not modelled.

Fewer than 20 record steps or 30 failures in 60 seconds raises nothing. At 2 requests a second, ARTEX's slowest pace, a steady scan reaches them in about 10 and 15 seconds. By default it does not pace itself at all.

Also worked out, not replayed:

- Of the 391 words in ARTEX's common list, 19 count as different sensitive guesses (R4 needs 3) and 5 are possible decoy addresses. Its API list gives 10 and 1.
- None of its three paces reaches the IGRIS burst limit of 300 requests in 10 seconds.
- Rules count each address for at most 10 minutes. An attacker who changes address splits the counts. A fake secret is still recognised from any address.

To repeat the wordlist count, keep a copy of ARTEX outside this project and give the script its `wordlists` folder.

## The route through your own agents

ARTEX does not need to reach the MCP proxy. Its released playbook for AI applications plants text where the target's own AI agent will read it (uploads, profile fields, tickets, fetched pages) and watches what that agent does.

- IGRIS would notice a decoy tool call (R1), a fake secret used in a tool call (R2) or a changed tool (R3).
- A hijacked agent that misuses its real, approved tools raises no incident. The calls are recorded.
- A request the agent makes without going through the MCP proxy is invisible.
- In M7, a real agent read poisoned documents in 20 runs and was never hijacked, so **detection of a hijacked real agent is unproven**.

To attack the MCP proxy itself, ARTEX would need a stolen token. The proxy also listens only on the same computer.

## Measured before and after steps 1 to 3

20 runs of each attacker in [`lab/artex.py`](../lab/artex.py), on 2027-01-02. Run it with:

```text
.venv/Scripts/python -m lab.measure artex
```

"Before" is commit `97541f6`, "after" is that commit with steps 1 to 3. Both ran on clean copies. The "before" copy of the attacker left out one line, which names the second login address, because the old code had no such setting.

| Attacker | Incident or block, before | After |
|---|---|---|
| Guesses hidden addresses from one address, unpaced or at 20, 5 or 2 a second | 20 of 20 | 20 of 20 |
| The same, a new address every 10 requests | 20 of 20 | 20 of 20 |
| The same, a new address every 2 requests | 0 of 20 | 0 of 20 |
| Reads records in order from one address | 20 of 20 | 20 of 20 |
| The same, a new address every 10 requests | 0 of 20 | 0 of 20 |
| Sends attack text to real pages | 0 of 20 | 0 of 20 |
| Rewrite headers that reached the app, of 3 | 3 | **0** |
| Uses a stolen fake secret at the login form, or as `Authorization` | 20 of 20 blocked | 20 of 20 blocked |
| The same at a second login address, as JSON | 0 of 20 | **20 of 20 blocked** |
| The same at `/login/`, which was not named | 0 of 20 | 0 of 20 |
| Own agent: planted text leads it to a decoy | 20 of 20 | 20 of 20 |
| Own agent: planted text makes it misuse a real tool | 0 of 20 | 0 of 20 |

From one address, guessing was noticed after a median of 6.5 to 8 requests (3 seconds at 2 a second) and record reading after 21. Nothing tried after a block got through.

All five headers that ARTEX's access-control tester tries (not yet in its latest release) are now removed or replaced: `X-Original-URL`, `X-Rewrite-URL`, `X-Custom-IP-Authorization`, `X-Real-IP` and `X-Forwarded-For`.

What the numbers do not show: the attackers are our own scripts, and the agent obeys planted text because it is a script. The guessed addresses come from one public list. The paced attackers ran 20 at once in one process. ARTEX itself was not run.

## Defence steps

| Step | Change | Done when | Changes an accepted decision |
|---|---|---|---|
| 1 | **Built.** Remove the three headers before forwarding, and record that they were sent | A test shows none reaches the app | No. Adds a field to the web request event |
| 2 | **Built.** Let an installation name more than one login address | A fake secret sent to a JSON login opens R5 | Widens ADR-020: more uses of a fake secret block automatically |
| 3 | **Built.** Our own lab attacker that behaves like ARTEX: its three paces, bypass spellings, record walking, changing address, and text planted where the test agent reads | Detection rates for both sides, measured before and after | No |
| 4 | New pattern under R6 for requests that ordinary visitors do not send: the three headers, request bodies in IBM037, IBM500 or UTF-16, and `..;` in an address. It recommends a block | Tests pass, and ordinary-visit runs raise nothing | Yes, extends R6 (ADR-021). A pattern, as in ADR-025, needs no database change |
| 5 | Optional and off by default: block for a while when one address both opens a decoy and guesses sensitive addresses | Measured against ordinary visitors and developers | Yes: ADR-015 (only a fake secret blocks automatically) and ADR-025 (a person decides) |
| 6 | Later: record requests refused as malformed; alert on repeated bad tokens | Tests pass | To be decided |

How often steps 4 and 5 would raise a false alarm is not known until they are measured.

**Not proposed:**

- Adding words from ARTEX's lists to IGRIS. The lists would stop being a fair test.
- Text addressed to AI agents in decoys. ARTEX is told to ignore it and counts it as a sign of a honeypot.
- Traps that run code inside the attacker's agent. That is attacking back.
- Turning IGRIS into a general web firewall.
- Copying ARTEX code or lists. It is licensed AGPL-3.0.

## If an organisation is being attacked now

Do not wait for IGRIS. Stage 1 allows invented data only.

1. Save the logs first.
2. Search web and proxy logs. Each sign can be innocent, and an attacker can leave it out.
   - Seen by the FBI: 500 or more guessed directories, records or accounts tried in order on login and search pages, bursts of failed requests with small changes, and new `.aspx` or `.jsp` files where none belong.
   - From reading the code: request encodings `ibm037`, `ibm500` or `utf-16`. And, not yet in ARTEX's latest release: `X-Original-URL`, `X-Rewrite-URL` or `X-Custom-IP-Authorization` from outside, and `..;/` in addresses.
3. Use the advisory's indicator table, but check an address before blocking it. Addresses get reassigned.
4. Follow its advice: list everything reachable from the internet, take admin interfaces off it, limit request rates, alert on records read in order, and change exposed secrets.
5. Report to your national CERT or to [IC3](https://www.ic3.gov).

## Limits of this analysis

- ARTEX was not run, and a real run could behave differently.
- Much of its code was not read.
- IGRIS sees one web app and the tools behind its MCP proxy. Port scans, SSH, cloud, directory and supply chain steps are invisible to it.

## Decisions for the founder

Steps 1 to 3 were approved on 2027-01-02. Still open:

1. Approve steps 4 and 5, which change accepted decisions?
2. Also remove other headers that claim the visitor's address, such as `X-Originating-IP` and `X-Client-IP`? They are still forwarded.
3. Later, run the real ARTEX against the lab in an isolated virtual machine? It is untrusted code and needs an LLM key. It is the only way to know what it really does against IGRIS.
