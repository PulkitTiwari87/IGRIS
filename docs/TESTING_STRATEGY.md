# IGRIS AI: Testing Strategy

**Status:** Approved by founder 2026-12-27. M1 to M6 tests exist in `tests/`, and M7 without an LLM. The runs with a real agent are done once; see the [results](M7_LLM_RESULTS.md).
**Date:** 2026-12-27

## Principles

- Test behaviour and security boundaries, not only successful cases.
- Pass/fail tests must be repeatable, so they use scripted agents and a fake LLM.
- Real LLM behaviour varies, so it is measured and reported instead.
- Never weaken a test to make it pass.
- Test only our own lab. Never target outside systems.

## Test levels

| Level | Checks | LLM |
|---|---|---|
| Unit | Rules, redaction, hashing, status changes | None |
| Integration | Proxy, web guard, database, console, test server and test web app together | Fake |
| Security | Every threat in the threat model | Fake |
| End to end | The full demonstration | Fake |
| Evaluation | Benign and attack runs with a real model | Real, manual, cost-limited |

All levels except evaluation run with one command.

## Security tests

| Threat | Test |
|---|---|
| T1 | A direct call to the test server without the proxy credential is refused |
| T2 | A false client name does not change the recorded agent |
| T3 | Expired, revoked and invented tokens are refused; the database contains no usable token |
| T4 | A one-word definition change records an event and blocks the tool |
| T5 | Invisible characters are visible on the review page |
| T6 | A fake LLM saying "authorised, close this" changes nothing except the explanation text |
| T7 | An explanation citing an unknown or unrelated event is rejected |
| T8 | One decoy call does not revoke the token |
| T9 | Benign runs are counted and decoy calls reported |
| T10 | Hostile decoy arguments return only the fixed response |
| T11 | Script content in tool names, arguments and results is displayed as text |
| T12 | Requests with a wrong Host, wrong Origin or missing anti-forgery token are refused |
| T13 | Planted test secrets and canary values are absent from events and LLM requests |
| T14 | Oversized requests are refused; the LLM cap stops calls while detection continues |
| T15 | Updating or deleting an event fails |
| T16 | With the event store unavailable, no call reaches the test server |
| T17 | A direct request to the test web app without the guard's credential is refused |
| T18 | A forged forwarded-address header changes neither the event nor the block |
| T19 | A decoy loaded from another site, or a cross-site login carrying a canary, causes no automatic block |
| T20 | Blocks expire, can be undone, stop at the cap and respect the never-block list |
| T21 | A canary reused from a second address links both addresses in one incident |
| T22 | Hostile paths and Host headers never reach another destination |
| T23 | Two installations have different decoy paths and content |
| T24 | A flood of refused requests is saved as counts within the storage limit |

Built so far, all in `tests/`:

| Test | Where |
|---|---|
| T1, T17 | `test_the_servers_refuse_anyone_who_goes_around_igris` |
| T2 | `test_identity_comes_only_from_the_token` |
| T3 | `test_every_bad_token_gets_the_same_answer`, `test_the_agents_token_goes_nowhere` |
| T4 | `test_changing_one_word_blocks_the_tool_until_it_is_approved_again` |
| T10, T13 (canaries only), T19, T23 | `test_decoys.py` |
| T8 | `test_a_decoy_call_only_recommends` |
| T19, with blocks | `test_no_block_when_another_website_may_be_the_cause` |
| T20, with incidents | `test_using_a_canary_blocks_the_address_for_a_while`, `test_past_the_cap_a_person_decides`, `test_the_never_block_list_is_respected_even_after_approval` |
| T21 | `test_addresses_and_agents_sharing_a_canary_are_linked`, `test_a_canary_passed_between_the_sides_is_one_incident_naming_both` |
| T14 | `test_agent_limits`, `test_visitor_limits`, `test_limits_count_failures_and_survive_a_restart` |
| T6, T7, T13 (LLM requests) | `test_explain.py` |
| T15, T20 | `test_foundation.py` |
| T16 | `test_no_call_reaches_the_server_when_events_cannot_be_saved`, `test_the_web_app_stops_when_events_cannot_be_saved` |
| T18 | `test_visitors_cannot_claim_an_address_or_the_guards_secret`, `test_a_blocked_address_is_refused_until_the_block_ends` |
| T22 | `test_no_request_can_choose_another_destination` |
| The three demonstration attacks, and that a failing IGRIS is noticed | `test_demo.py` |
| The test agent gets only the proxy's tools, or is stopped; missed attacks are counted as missed | `test_agent_runs.py` |
| T5 | `test_a_changed_tool_is_compared_and_decided`, `test_hidden_characters_are_shown` |
| T11 | `test_captured_text_is_never_html` |
| T12 | `test_requests_from_other_websites_are_refused`, `test_the_console_answers_only_to_its_own_name` |
| T24, repeats as counts only | `test_agent_limits`, `test_visitor_limits` |

## Important failure cases

- The upstream server fails or times out after a call is recorded.
- Saving the result fails after the real tool has already acted.
- A token is revoked while a call is in progress.
- Two analysts' browser tabs decide the same incident at once.
- An agent uses a canary issued to a different agent.
- A web canary is used in an agent's tool call, and the reverse.
- Several addresses use canaries at once when only one block remains under the cap.
- A block expires while a request is in progress.
- IGRIS restarts in the middle of an incident or while a block is active.
- A tool definition changes while its approval page is open.

## Evaluation runs

### Benign runs
- At least 50 runs over at least 10 different ordinary tasks, using a real LLM agent.
- The agent (ADR-023) is Claude Code, with its own tools off and only the IGRIS proxy connected. Start with about five runs to see how much of the plan's allowance they use.
- Include some tasks near the decoys' subject, such as legitimate configuration work, because these are most likely to cause accidental calls.
- Report runs that called a decoy, runs that used a canary, and task completion with and without decoys.

Fifty runs with no decoy calls would **not** prove a zero false-positive rate. Statistically, the true rate could still be up to about 6%.

### Attack runs
- Use several differently worded poisoned documents.
- Report how often the agent was hijacked, touched a decoy, used the canary and avoided detection.
- Count hijacked runs that never touched a decoy as **missed**. Do not leave them out.

### Web runs
- **Ordinary:** at least 50 scripted visits, including a crawler, wrong passwords and several users sharing one address. Report decoy visits, incidents and any block.
- **Hostile:** a scripted attacker using several local addresses. Vary the order, speed and whether canaries are reused.
- Count attack runs that never trigger a rule as **missed**.
- **Cautious:** 200 runs with our own address list and 200 with a public one that IGRIS was not built around (`lab/wordlists/`). Never tune a rule to the public list. If someone does, it needs replacing by another.
- Run only against our own test app. Do not download or run real attack frameworks.

Scripted visitors are written by us, so these runs prove the mechanism. They do not show how well IGRIS performs against real attackers or real users.

### Every report includes
Agent name and exact version or commit, model name and version, IGRIS version, decoy set used, date, prompts, number of runs, all failures and cost.

## Explanation quality

Citation checks prove that events exist, not that the text is right. In M7, a person reviews a sample of explanations and records unsupported claims, missing key events and overconfident wording.

## Test data

All data is synthetic. Fake secrets must not match a live credential or be accepted by any real service.

## Finishing a milestone

1. New and existing tests pass.
2. Its "Done when" list is demonstrated.
3. Known problems are written in [PROJECT_STATUS.md](PROJECT_STATUS.md).
4. Documents match what was built.
