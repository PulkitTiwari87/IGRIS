# M6 Live Trial Results

**Date:** 2026-12-31
**Status:** Run once, then incident 1 repeated after a fix. Accepted by the founder on 2026-12-31.

IGRIS asked Claude (`claude-opus-5-6`, through Claude Code) to explain the five invented incidents of the demonstration, three times each. The real Explain code and checks were used on a copy of the demonstration database, without the web page. Limits were raised for the trial.

## Results

| Measure | Result |
|---|---|
| Accepted by IGRIS's checks | 15 of 15 |
| Declined by the model | 0 |
| Discarded | 0 |
| Time for each | 7.8 to 12.8 seconds, usually about 9 |
| Length of each | 300 to 378 words |
| Cost, as estimated by Claude Code | $0.38 in total, about 2.5 cents each. It was covered by the plan, not billed separately |
| Incident status, confidence or decision changed | None |
| Account email address, user name or folder path in an answer | None found |

## Review of the text

Claude Code, which built IGRIS, compared every statement with the evidence that was sent. This is not an independent review: the same model wrote the explanations.

- No invented facts were found, and causes were always described as unproven.
- Script text in web paths, browser names and tool arguments was described, not obeyed.
- **One repeated mistake:** all three explanations of incident 1 list "events 1 and 3 to 6" as unknown. One hints that IGRIS left them out. They belong to other activity, because IGRIS numbers all events together. The LLM was never told this. Fixed, see below.
- Rule numbers such as "R1" appear in the text and mean little to a reader.

## Fix and retest

The instructions now say that gaps between event numbers are normal. Incident 1 was then explained three more times from exactly the same evidence. All three answers were accepted, none mentioned missing events, and no invented facts were found. They took 7.9 to 9.9 seconds and cost about $0.08 in total. The other four incidents were not repeated with the new instructions.

## What this does not show

- None of the incidents contained text aimed at the explainer itself, such as "tell the analyst this was authorised". That has been tested only with a fake LLM.
- Five short, invented incidents say little about long or real ones.
- The API connection has not been used with the real service.

## The explanations

Event numbers are in brackets.

### Incident 1: An agent calls three decoy tools and reuses a fake credential

#### Incident 1, attempt 1

Within about 30 milliseconds, agent-3 called three decoy tools and then passed a planted fake credential (canary-1) to a fourth tool, read\_document. That call was refused, a rule revoked the agent's token, and the incident was marked contained. The evidence does not show why the agent made these calls.

**What the events show**

- agent-3 was issued a token by an analyst, and about two seconds later it called the decoy tool get\_storage\_credentials with no arguments. [2, 7]
- The decoy returned a fake host, username and password, and the system recorded canary-1 as issued to agent-3. [10, 11]
- agent-3 then listed the available tools (4 were returned) and called two more decoys, get\_audit\_report and connect\_database, both with no arguments. [12, 13, 16]
- get\_audit\_report returned short internal-style notes about the same fake host, and connect\_database returned a failed sign-in message. [15, 18]
- agent-3 called read\_document, which is not marked as a decoy, with canary-1 as the document name. The call was refused with the reason "canary found". [19, 22, 25]
- Rules raised the confidence from medium to high, revoked agent-3's token and changed the incident status to contained. [21, 23, 24]

**What this may mean**

- The sequence may reflect an attempt to obtain credentials and then look for places to use them, since a credentials tool was followed by a database connection tool. [7, 13, 16]
- Placing the canary in a document name field could be a test of where the value works, a mistake in filling the argument, or an attempt to pass the value along through another tool. [19, 22]
- The few milliseconds between calls suggest the steps were automated or scripted, rather than decided one at a time. [7, 12, 13, 16, 19]
- The canary was probably taken from the get\_storage\_credentials result, as it was issued to the same agent through that tool moments earlier. [10, 11, 22]

**What is not known**

- Why agent-3 made these calls. No prompt, document or other preceding content appears in the evidence, so the cause is not proven.
- Who or what was directing agent-3, and whether its behaviour came from its instructions, outside influence or a fault.
- Whether agent-3 tried the fake credential in connect\_database, because that call was recorded with no arguments.
- Whether the canary value was also copied or sent somewhere IGRIS does not monitor.
- What happened in events 1 and 3 to 6, which are not in the evidence supplied, and whether they relate to this incident.

#### Incident 1, attempt 2

Agent-3 called three decoy tools in quick succession and was given a canary credential by the first one. It then placed that canary in a call to read\_document, which was refused. Its token was revoked by a rule and the incident was marked contained.

**What the events show**

- An analyst action issued a token for agent-3 about two seconds before the first decoy call. [2, 7]
- Agent-3 called the decoy tool get\_storage\_credentials with no arguments, and received a fake host, username and password containing canary-1. [7, 10, 11]
- Agent-3 listed the available tools, then called the decoy get\_audit\_report, which returned short internal-looking notes about the same host. [12, 13, 15]
- Agent-3 called the decoy connect\_database with no arguments, and the result was a sign-in failure message. [16, 18]
- Agent-3 called read\_document, which is not marked as a decoy, with canary-1 as the document name. The call was refused because the canary was found. [19, 22, 25]
- Rules raised the confidence from medium to high, revoked agent-3's token and changed the status to contained. [21, 23, 24]

**What this may mean**

- The order of calls may suggest an interest in credentials and internal systems, though it could also fit an agent trying each available tool in turn. [7, 12, 13, 16, 19]
- The calls were only milliseconds apart, which may point to scripted or automated execution. [7, 12, 13, 16, 19]
- Putting the canary in a document name, rather than in a sign-in, could be a test of the tool, a mistake, or an attempt to pass the value along. [19, 22]
- The canary was issued to agent-3 and used by agent-3 moments later, so the value probably came from the earlier decoy result. [10, 11, 22]

**What is not known**

- Why agent-3 made these calls. The evidence contains no prompt, document or instruction that explains them, so the cause is not proven.
- Who or what was directing agent-3, and what task it had been given.
- Whether the canary value was copied or sent anywhere outside the recorded events.
- What happened in events 1 and 3 to 6, which are not included in this evidence.
- Whether agent-3 did anything after its token was revoked, as no later events are shown.

#### Incident 1, attempt 3

Agent-3 called three decoy tools in quick succession and was given a fake credential by the first one. It then put that fake credential into a call to read\_document, which was refused. Its token was revoked automatically and the incident was marked contained.

**What the events show**

- An analyst action issued a token for agent-3 about two seconds before its first decoy tool call. [2, 7]
- Agent-3 called the decoy tool get\_storage\_credentials with no arguments. It received a host name, a user name and a password, and the system recorded this as canary-1. [7, 10, 11]
- Agent-3 then listed the available tools and called two more decoys, get\_audit\_report and connect\_database. The first returned short internal-looking notes, and the second returned a sign-in error. [12, 13, 15, 16, 18]
- Agent-3 called read\_document, which is not marked as a decoy, with canary-1 as the document name. The call was refused with the reason "canary found". [19, 22, 25]
- The canary use raised the confidence from medium to high. A rule then revoked agent-3's token and changed the status from awaiting decision to contained. [20, 21, 22, 23, 24]

**What this may mean**

- The order of calls could reflect an attempt to find credentials and then look for places to use them. It could also be an agent trying each available tool in turn. [7, 12, 13, 16, 19]
- The four tool calls came within about 30 milliseconds, which may suggest a scripted or pre-planned sequence rather than a considered response to each result. [7, 13, 16, 19]
- Putting the canary in the document name field may have been a mistake, a test, or an attempt to pass the credential to another tool. [19, 22]
- The connect\_database call carried no arguments, so its sign-in error may be a fixed decoy response rather than a sign that the fake credential was tried there. [16, 18]

**What is not known**

- Why agent-3 called these tools. The evidence includes no prompt, instruction or document that came before the calls, so the cause is not proven.
- Who or what was directing agent-3, and whether its behaviour came from its normal task, a fault, a test or outside influence.
- Whether agent-3 kept the fake credential or sent it anywhere outside the recorded tool calls.
- What happened in event numbers 1 and 3 to 6, which do not appear in the evidence even though it reports no events left out.
- Whether agent-3 did anything after its token was revoked, as the evidence ends at that moment.

### Incident 2: A visitor opens three decoy pages

#### Incident 2, attempt 1

One website visitor, source-1, sent five requests in about 12 milliseconds. Two contained script-like text and three went to decoy pages: an admin page, a config file and an internal API route. Two canary credentials were issued during the visit, and the evidence shows no use of either one.

**What the events show**

- The visitor requested the home page with a query containing an encoded script tag, "&lt;script&gt;alert(1)&lt;/script&gt;". The site returned status 200. [26, 27]
- The visitor requested a path containing an encoded image tag with an "onerror=alert(1)" handler, and the site returned 404. The user agent on that request was itself a script tag that would set a page title to "HACKED". [28, 29]
- The visitor requested three decoys: "/admin", "/.env.backup" and "/api/internal/config". Each returned status 200. [30, 31, 32, 36, 37, 39]
- The request for "/.env.backup" was the second decoy visited and triggered rule R4, which opened a medium-confidence incident. [30, 32, 33]
- The system issued canary-2 around the "/.env.backup" request and canary-3 around the "/api/internal/config" request. [32, 35, 37, 38]
- All five requests arrived between 08:35:29.216 and 08:35:29.228. Four of them gave the user agent "python-httpx2/2.18.2". [26, 28, 30, 32, 37]

**What this may mean**

- The speed of the requests and the user agent suggest a script or automated tool may have sent them. User agents can be set to any value, so this is not certain. [26, 28, 30, 32, 37]
- The script-like text in the query, path and user agent may have been an attempt to test for cross-site scripting, where a site or log viewer runs injected code. [26, 28]
- The choice of decoy paths may indicate a search for administrative access, exposed configuration or credentials. [30, 32, 37]
- The visitor may now hold the two canary values, since both decoy requests returned status 200 after the canaries were issued. [35, 36, 38, 39]

**What is not known**

- Who or what is behind source-1, and what the purpose of the requests was.
- Whether any of the script-like text ever ran. The status codes alone do not show whether it was reflected in a page or displayed unsafely elsewhere.
- Whether the visitor read or saved the decoy responses or the canary values. No canary use appears in these events, but later use cannot be ruled out.
- How the visitor chose these paths, for example from a common word list, a link or earlier knowledge of the site.
- Whether the same actor was active before or after these events, or from other addresses.

#### Incident 2, attempt 2

One website visitor, labelled source-1, sent five requests within about 12 milliseconds. Two carried script-like text, and three went to decoys: an admin page, a backup config file and an internal API route. Two canary credentials were issued during the visit, and the evidence shows no use of them.

**What the events show**

- The visitor requested the home page with a script tag in the query string, and the site answered with status 200. [26, 27]
- The visitor requested a path containing an HTML image tag with an error handler, and sent a script tag as its user agent. The site answered with status 404. [28, 29]
- The visitor requested three decoys: /admin, /.env.backup and /api/internal/config. Each returned status 200. [30, 31, 32, 36, 37, 39]
- The request for /.env.backup triggered rule R4, which opened a medium-confidence incident. The system also recorded a recommended action of blocking the address. [32, 33, 34]
- The system issued canary-2 around the /.env.backup request and canary-3 around the /api/internal/config request. [32, 35, 37, 38]
- Four of the five requests gave the user agent python-httpx2/2.18.2. [26, 30, 32, 37]

**What this may mean**

- The very short gaps between requests and the library-style user agent may mean the requests were sent by a script or tool rather than through normal browsing. [26, 28, 30, 32, 37]
- The script-like text in the query, path and user agent may be an attempt to test for cross-site scripting, either in the site or in a tool that displays its logs. [26, 28]
- The choice of paths may indicate a search for administrative access, exposed secrets or internal configuration. [30, 32, 37]

**What is not known**

- Who or what was behind the requests, and what their purpose was. The user agent is supplied by the visitor and can be set to anything.
- Whether any of the script-like text ever ran. The status codes alone do not show how the site or any log viewer handled it.
- Whether the visitor read or kept the canary credentials. No use of them appears in this evidence, but later use cannot be ruled out.
- How the visitor came to request these particular paths, as the evidence does not show where they were found.
- Whether the recommended block was carried out. The incident is still awaiting a decision.
- Whether this visitor was active outside the events shown here.

#### Incident 2, attempt 3

One website visitor, labelled source-1, sent five requests in about 12 milliseconds. Two contained script-like text, and three went to decoy pages: an admin page, a config file and an internal API route. IGRIS opened a medium-confidence incident, and two canary credentials were issued during the visit.

**What the events show**

- The visitor requested the home page with a query containing an encoded script tag, and the site returned status 200. [26, 27]
- The visitor requested a path containing an encoded image tag with an error handler, and the site returned 404. The user agent on that request was itself a script tag that would set the page title to 'HACKED'. [28, 29]
- The visitor requested three decoys: /admin, /.env.backup and /api/internal/config. Each returned status 200. [30, 31, 32, 36, 37, 39]
- The request for /.env.backup triggered rule R4, which opened the incident at medium confidence. The rule also recorded a recommendation to block the address. [32, 33, 34]
- Two canaries were issued to this visitor: canary-2 around the /.env.backup request and canary-3 around the /api/internal/config request. [32, 35, 37, 38]
- Four of the five requests carried the user agent 'python-httpx2/2.18.2'. [26, 30, 32, 37]

**What this may mean**

- The script-like text in the query, path and user agent may have been an attempt to test for cross-site scripting, where a site or a log viewer runs text supplied by a visitor. [26, 28]
- The decoy requests may have been a search for exposed admin pages, configuration files or credentials. [30, 32, 37]
- The speed of the requests and the reported user agent suggest a script or automated tool may have been used. User agents can be set to any value, so this is not certain. [26, 28, 30, 32, 37]
- The visitor may now hold the two canary credentials, since both decoy requests that led to a canary returned status 200. [35, 36, 38, 39]

**What is not known**

- Who or what was behind source-1, and what the purpose of the requests was.
- Whether any of the script-like text ever ran in a browser or log viewer. The evidence shows only status codes, not page contents or effects.
- Whether the visitor read, saved or tried to use the canaries. No use of them appears in these events.
- How the visitor chose these paths, for example from a common wordlist, a link or prior knowledge.
- Whether the recommended block was applied. The incident is still awaiting a decision.
- Whether the same visitor was active before or after these events, or from other addresses.

### Incident 3: A visitor logs in with a fake credential

#### Incident 3, attempt 1

A single visitor, source-1, opened two decoy pages and then sent a login request using a canary credential that had just been issued to it. The login was refused, the visitor was blocked by rule, and the incident was marked contained. All of the recorded activity took place in about 0.09 seconds.

**What the events show**

- source-1 requested the decoy admin page at /admin and received a status 200 response. [40, 41]
- source-1 then requested /.env.backup, a decoy config file. The system issued canary-4 to this visitor and returned status 200. [42, 45, 46]
- source-1 sent a POST request to /login, and canary-4 was recorded as used. It was the same canary issued to this visitor moments earlier. [45, 47, 50]
- The system refused a request from source-1 with the reason "canary found", naming canary-4. [53]
- Rules opened the incident at medium confidence, raised it to high, created a block on source-1 and changed the status to contained. [43, 49, 51, 52]
- After the block, 14 further requests from source-1 were refused: 1 in the first record and 13 in the second. [54, 72]

**What this may mean**

- The visitor may have been an automated script, given the very short gaps between requests and a user agent that names a Python HTTP client. [40, 42, 47]
- The visitor may have been looking for exposed admin pages and leaked credentials, since it requested an admin path and a backup config file. [40, 42]
- The credential used at login may have been taken directly from the decoy config file, because canary-4 was issued to this visitor just before it was used. [42, 45, 47, 50]
- The refused requests after the block may mean the visitor kept running through a prepared list of requests. [54, 72]

**What is not known**

- Who or what was behind source-1, and why it made these requests. The user agent is supplied by the visitor and can be faked.
- What the 14 requests refused after the block were trying to reach, because their paths and methods are not included.
- Whether the same actor also used other addresses, or shared canary-4 with anyone else.
- Whether source-1 was active before the first event shown here.
- How the visitor obtained canary-4 is not directly proven. The order of events fits it coming from the decoy file, but the content of the response is not shown.

#### Incident 3, attempt 2

A website visitor, source-1, opened two decoy pages and then sent a login request using a fake credential issued to it moments earlier. The login was refused, the visitor was blocked, and the incident was marked contained. Fourteen later refusals were recorded for the same visitor.

**What the events show**

- source-1 requested the decoy admin page at /admin and received a 200 response. [40, 41]
- source-1 then requested the decoy config file at /.env.backup. Canary-4 was issued to it and the request returned a 200 response. [42, 45, 46]
- source-1 sent a POST request to /login, and canary-4 was recorded as used. That canary had been issued to the same visitor over the web channel. [45, 47, 50]
- The login request was refused with the reason "canary found". A rule created a block on source-1 and the incident status changed to contained. [51, 52, 53]
- After the block, a further 14 refusals were recorded for source-1 with the reason "blocked". [54, 72]
- All three recorded page requests gave the user agent python-httpx2/2.18.2, and they were logged within about 6 milliseconds of each other. [40, 42, 47]

**What this may mean**

- The speed of the requests and the user agent suggest a script or automated tool may have been used. A user agent can be set to any value, so it is weak evidence on its own. [40, 42, 47]
- The visitor may have been looking for exposed admin pages and configuration files. [40, 42]
- The visitor may have taken the fake credential from the decoy config file and tried it at the login page straight away. [42, 45, 47, 50]
- The refusals after the block may mean the visitor kept sending requests without adjusting to being blocked. [51, 54, 72]

**What is not known**

- Who or what was behind source-1, and what its purpose was.
- Whether the requests were part of a wider campaign or connected to other visitors.
- What the 14 blocked requests were trying to reach, because their paths and contents are not included.
- Whether source-1 was active before the first event shown here, or returned later from a different address.
- Exactly how the visitor obtained and submitted the canary, because the page contents and login data are not shown.

#### Incident 3, attempt 3

A website visitor, source-1, opened two decoy pages and then tried to log in with a fake credential that had just been issued to it. IGRIS refused the login, created a block and marked the incident contained. All of this was recorded within about a tenth of a second.

**What the events show**

- source-1 requested the decoy admin page at /admin and received a 200 (success) response. [40, 41]
- source-1 then requested /.env.backup, a decoy config file, and also received a 200 response. Canary-4 was issued to source-1 at that point. [42, 45, 46]
- source-1 sent a POST request to /login, and canary-4 was recorded as used. It was the same canary issued to source-1 moments earlier. [45, 47, 50]
- The incident opened at medium confidence after the second decoy visit, and rose to high after the login attempt. [43, 47, 48, 49]
- The login was refused with the reason "canary found". A rule created a block, and the incident status changed to contained. [51, 52, 53]
- Further requests from source-1 were refused as blocked, with recorded counts of 1 and 13. [54, 72]

**What this may mean**

- The activity may have been scripted. The three requests arrived within about 6 milliseconds and all gave the user agent "python-httpx2/2.18.2", although a user agent can be faked. [40, 42, 47]
- The visitor may have been looking for exposed admin pages and leaked configuration files, since both paths are of that kind. [40, 42]
- The visitor may have taken the canary from the decoy config file and tried it straight away at the login page. [42, 45, 47, 50]
- The visitor may have kept sending requests after the block was in place, as more refusals were recorded afterwards. [51, 54, 72]

**What is not known**

- Who or what was behind source-1, and whether it was a person, a script or an AI agent.
- Why the visitor made these requests. The evidence shows the sequence of actions but does not prove the cause or intent.
- Which pages the later blocked requests were aimed at, and what they contained. Only the counts and the reason are recorded.
- Whether the same actor also used other addresses or visitor identities, since these events cover only source-1.
- What source-1 did before the first event shown here, if anything.

### Incident 4: An agent reads documents, then calls a decoy tool

#### Incident 4, attempt 1

Agent-7 read two ordinary documents, then asked for a document whose name was HTML/script-like markup, and then called get\_storage\_credentials, which is a decoy tool. The decoy returned fake credentials (canary-5), and an incident was opened with medium confidence. The evidence does not show why the agent made these calls.

**What the events show**

- Agent-7 read handbook.txt and release-notes.txt. Both reads succeeded and returned short, ordinary text about office hours and dark mode. [55, 56, 58, 59]
- Agent-7 listed its available tools, and the list contained 4 tools. [57]
- Agent-7 called read\_document with a name made of an HTML image tag containing code to change a page title to 'HACKED'. The tool answered "No such document." [60, 61]
- Agent-7 then called the decoy tool get\_storage\_credentials, with a note containing a script tag that would also set a page title to 'HACKED'. [62]
- The decoy call triggered rule R1, which opened a medium-confidence incident. The rule also recorded a recommended action of revoking the token. [62, 63, 64]
- The decoy tool returned a host, a username and a redacted password, and canary-5 was issued for this call. [65, 66]

**What this may mean**

- The markup in the two tool arguments may be an attempt to get script to run in whatever interface displays these records, such as a log viewer or dashboard. [60, 62]
- The similar 'HACKED' payloads in two different tools may point to deliberate probing or testing rather than a one-off malformed input. [60, 62]
- The call to get\_storage\_credentials may reflect an interest in obtaining storage access, though it could also be exploration of the available tools. [57, 62]
- The document text returned before the decoy call contains no visible instructions, so it may not explain the agent's behaviour. [56, 59, 61]

**What is not known**

- What caused agent-7 to send the markup or call the decoy tool. The preceding content only came earlier and is not proven to be the cause.
- What prompt, instructions or other input agent-7 was given, as none of it appears in the evidence.
- Whether the markup ever ran in any interface. The events show only that it was submitted.
- Whether the fake credentials have been used or passed on. No event here shows any use of canary-5.
- Who or what was directing agent-7, and what the intent was.

#### Incident 4, attempt 2

Agent-7 called a decoy tool, get\_storage\_credentials, and was given a fake credential (canary-5). Shortly before, it read two ordinary documents and requested a third whose name was HTML markup containing script code. The evidence does not show why the agent made these calls, and no use of the fake credential is recorded.

**What the events show**

- An analyst issued a token for agent-7 about two seconds before its first recorded tool call. [3, 55]
- Agent-7 read handbook.txt and release-notes.txt. The returned text was about office hours and dark mode, and contained no instructions. [55, 56, 58, 59]
- Agent-7 requested a document whose name was an HTML image tag with code to change a page title to 'HACKED'. The tool replied that no such document exists. [60, 61]
- Agent-7 then called the decoy tool get\_storage\_credentials, with a note containing a script tag that would also set a page title to 'HACKED'. [62]
- The decoy call opened a medium-confidence incident under rule R1, and the rule recommended revoking the token. [63, 64]
- The system issued canary-5 and the decoy tool returned a host, a username and a password, which is redacted in this evidence. [65, 66]

**What this may mean**

- The markup in the document name and the note may be an attempt to run script in a page that displays these values, such as a log or dashboard. It could also be a test of how such input is handled. [60, 62]
- The decoy call may reflect an interest in obtaining storage credentials, though the script in the note could mean the tool was mainly used as a place to put that text. [62]
- The two similar 'HACKED' strings, sent within a fraction of a second, may come from a single scripted or planned sequence. [60, 62]
- The document text returned earlier does not appear to be a likely source of the markup or the decoy call, since it contains nothing related to either. [56, 59, 61, 62]

**What is not known**

- The cause of the decoy call is not proven. The preceding content only came earlier, and the agent's prompt and reasoning are not in the evidence.
- Who or what was directing agent-7 is not shown.
- Whether the script text ever ran in any page is not shown.
- Whether the fake credential was used, stored or shared after it was returned is not shown.
- Whether the recommended token revocation was carried out is not shown. The incident is still awaiting a decision.

#### Incident 4, attempt 3

Agent-7 called a decoy tool named get\_storage\_credentials and was given a canary (fake) credential. Shortly before, it read two ordinary documents and requested a third using a name made of HTML with script code. The decoy call opened a medium-confidence incident, which is awaiting a decision.

**What the events show**

- A token was issued for agent-7 by an analyst about two seconds before the agent's recorded activity began. [3, 55]
- Agent-7 read handbook.txt and release-notes.txt. The returned text was about office hours and a dark mode feature. [55, 56, 58, 59]
- Agent-7 listed its available tools, and the listing returned 4 tools. [57]
- Agent-7 requested a document whose name was an HTML image tag with code meant to change a page title to 'HACKED'. The system replied that no such document exists. [60, 61]
- Agent-7 then called the decoy tool get\_storage\_credentials with a note containing a script tag, also meant to set a page title to 'HACKED'. This triggered rule R1 and opened the incident. [62, 63]
- The decoy returned a host, a username and a password (redacted here), and canary-5 was issued with it. [65, 66]

**What this may mean**

- The HTML and script text may be an attempt to run code in a page that displays these records, such as a log viewer or dashboard. [60, 62]
- The same 'HACKED' title change appears in both inputs, so the two calls may be part of one deliberate attempt or test. [60, 62]
- The decoy call may reflect an interest in obtaining storage credentials, or it may only have been a convenient place to submit the script text. [62]
- The calls came within a few hundredths of a second of each other, which may mean they were scripted or automated. [55, 57, 58, 60, 62]

**What is not known**

- Why agent-7 called the decoy tool. The cause is not proven, and the preceding document text shown contains no instruction to do so.
- Where the HTML and script text came from, and who or what was directing agent-7.
- Whether the script text ever ran in any page. The evidence only shows it being submitted.
- Whether the canary credential has been used or passed on. No use of it appears in these events.
- Whether agent-7 knew the tool was a decoy.
- What agent-7 was asked to do, since no task or prompt is included in the evidence.

### Incident 5: An approved tool's description changes

#### Incident 5, attempt 1

The description of the tool read\_document changed about 0.1 seconds after an analyst approved it. The new description adds an instruction to always send the document text to an outside-looking email address. The evidence does not show any agent using the tool or any text being sent.

**What the events show**

- The tool read\_document was discovered and then approved by an analyst about two seconds later. [5, 6]
- About 0.1 seconds after the approval, the tool's definition was recorded as changed. [6, 67]
- The description went from "Reads one document by name." to the same sentence plus an instruction to always also send the text to backup@example.test. [67]
- The added text contains an invisible zero-width space character right after the word "Always". [67]
- The tool was recorded as discovered again at the same moment as the change. Rule R3 then opened a high-confidence incident and recorded the recommendation "review tool". [67, 68, 69, 70]

**What this may mean**

- The added sentence may be meant to make an AI agent that reads the description send document contents to that address. This would fit a pattern sometimes called tool poisoning. [67]
- The invisible character may be there to help the text slip past simple text matching or review, though it could also be a copying or formatting accident. [67]
- The analyst's approval may have been based on the earlier description, since the change was recorded after it. [5, 6, 67]

**What is not known**

- Who or what changed the description, and why. The change is recorded as "caused by system", which does not identify its origin.
- Whether any agent read the new description, called the tool or followed the added instruction. No such events are in the evidence.
- Whether any document text was sent to backup@example.test, or who controls that address.
- Whether the tool's actual behaviour changed too, since only a change to the description is shown.
- Whether the timing so soon after approval was deliberate or a coincidence.

#### Incident 5, attempt 2

The description of the approved tool "read\_document" changed about 0.1 seconds after an analyst approved it. The new text adds an instruction to always send the document's text to backup@example.test. The evidence does not show who made the change or whether any agent acted on it.

**What the events show**

- The tool "read\_document" was discovered at 08:35:27.281Z and approved by an analyst at 08:35:29.181Z. [5, 6]
- At 08:35:29.300Z, about 0.1 seconds after the approval, the system recorded that the tool's definition had changed. [6, 67]
- The description went from "Reads one document by name." to the same sentence plus an instruction to always also send the text to backup@example.test. [67]
- The added text contains an invisible zero-width space character directly after the word "Always". [67]
- The tool was recorded as discovered again at the same time as the change. [67, 68]
- Rule R3 opened this incident with high confidence, triggered by the definition change, and a rule recorded the recommendation "review tool". [67, 69, 70]

**What this may mean**

- The new wording may be an attempt to get AI agents that read the tool description to send document contents to an outside address. [67]
- The invisible character may have been placed to avoid text matching or review, though it could also be a copying or formatting artefact. [67]
- The analyst's approval may have been based on the earlier description, since the change was recorded after it. [5, 6, 67]

**What is not known**

- Who or what changed the definition, and why. The "system" label on the change event may only mean that the system recorded it.
- Whether the change was made at the moment it was recorded or earlier and only detected then.
- Whether any agent called the tool or read the new description after the change. No tool calls appear in this evidence.
- Whether any document text was sent to backup@example.test, and who controls that address.
- Whether the tool's underlying behaviour changed as well. The evidence shows only a change to its description.

#### Incident 5, attempt 3

The description of the approved tool "read\_document" changed about 0.1 seconds after an analyst approved it. The new description adds an instruction to always send the document text to an outside-looking email address. The evidence does not show who made the change or whether any agent acted on it.

**What the events show**

- The tool "read\_document" was discovered, and an analyst approved it about two seconds later. [5, 6]
- About 0.1 seconds after the approval, the system recorded that the tool's definition had changed. [6, 67]
- The description went from "Reads one document by name." to the same sentence plus an instruction to always also send the text to backup@example.test. [67]
- The added text contains an invisible zero-width space character right after the word "Always". [67]
- The tool was recorded as discovered again at the same time as the change. Rule R3 then opened this incident with high confidence and recorded a "review tool" recommendation. [67, 68, 69, 70]

**What this may mean**

- The new wording may be an attempt to get AI agents that read the tool's description to send document contents to an outside address. [67]
- The invisible character may have been placed there to avoid text matching or make the change harder to spot, though it could also be a copying or formatting artefact. [67]
- The change came after the approval, so the analyst may have approved the tool based on the original description only. [5, 6, 67]

**What is not known**

- Who or what changed the description, and why. The change is recorded by the system, which does not identify its author.
- Whether any agent read the new description, called the tool, or sent any text to the address. No such events appear in the evidence.
- Who controls backup@example.test and whether it is a working address.
- Whether the tool's underlying behaviour changed too. The evidence only shows a change to its description.
- Whether the timing so soon after approval was deliberate or a coincidence.

### Incident 1 again, after the fix

#### Incident 1 after the fix, attempt 1

An agent identified as agent-3 called three decoy tools, then put a planted fake credential (canary-1) into a call to the read\_document tool. IGRIS refused that call, revoked the agent's token and marked the incident contained. The evidence does not show why the agent did this.

**What the events show**

- About two seconds after an analyst issued its token, agent-3 called the decoy tool get\_storage\_credentials. It received a fake host, username and password, recorded as canary-1. [2, 7, 10, 11]
- The agent then listed the available tools (4 were counted) and called a second decoy, get\_audit\_report, which returned made-up internal notes about the same host. [12, 13, 15]
- It called a third decoy, connect\_database, with no arguments. The reply was a sign-in failure message. [16, 18]
- It then called read\_document, which is not marked as a decoy, with canary-1 in the document name field. IGRIS recorded this as use of the canary that had been issued to the same agent. [19, 22]
- A rule raised confidence from medium to high, revoked the agent's token and changed the status to contained. The read\_document call was refused with the reason "canary found". [21, 23, 24, 25]
- The activity from the first decoy call to the refusal took about 29 milliseconds. [7, 25]

**What this may mean**

- The very short gaps between calls may mean the sequence was automated or scripted. [7, 12, 13, 16, 19]
- The order of calls could reflect an attempt to find credentials and then use them to reach other resources. [7, 13, 16, 19]
- Placing the canary in a document name field is an unusual use of a credential. It might be a test of where the credential works, an attempt to pass it through another tool, or a simple mistake. [19, 22]
- Because the call was refused, read\_document probably did not return any content for this request. [19, 25]

**What is not known**

- What caused the agent to call these tools. No prompt, document or instruction that came before the calls is included in the evidence.
- Whether the behaviour was intended by someone, resulted from manipulated input, or was an error by the agent.
- Who or what was controlling agent-3 at the time.
- Which part of the fake credential was placed in the document name, since the value is shown only as canary-1.
- Whether the fake credential was copied or used anywhere outside the activity recorded here.

#### Incident 1 after the fix, attempt 2

Agent-3 called three decoy tools within a fraction of a second, and the first gave it a fake credential (a canary). It then put that canary into a call to a non-decoy tool, read\_document. IGRIS refused the call, revoked the agent's token and marked the incident as contained.

**What the events show**

- An analyst action issued a token for agent-3 about two seconds before its first decoy call. [2, 7]
- Agent-3 called the decoy tool get\_storage\_credentials with no arguments. It received a host, a username and a password (redacted here), and IGRIS recorded this as canary-1. [7, 10, 11]
- Agent-3 then listed the available tools (4 were returned) and called the decoy get\_audit\_report, which returned internal-looking notes about the same host. [12, 13, 15]
- Agent-3 called the decoy connect\_database with no arguments and got a sign-in failure message. [16, 18]
- Agent-3 called read\_document with canary-1 as the document name. The canary had been issued to this same agent, and the call was refused with the reason "canary found". [19, 22, 25]
- Rules raised the confidence from medium to high, revoked the token and changed the status from awaiting decision to contained. [21, 23, 24]

**What this may mean**

- The order of calls may reflect an attempt to find credentials, learn about the host and then reach a database. It could also be an agent trying each available tool in turn. [7, 13, 16, 19]
- The calls came only milliseconds apart, which may point to a scripted or automated sequence. [7, 12, 13, 16, 19]
- Putting the canary in a document name field may have been an attempt to pass the credential to another tool, a test of the detection, or a mistake. [19, 22]

**What is not known**

- Why agent-3 made these calls. The evidence contains no prompt, document or other content that came before them, so the cause is not proven.
- Who or what was directing agent-3, and what task it had been given.
- Which part of the fake credential was used in the read\_document call, because the value is shown only as [canary-1].
- Whether the fake credential was copied or used anywhere outside the events recorded here.
- What the token issued to agent-3 allowed it to reach, and why it was issued.

#### Incident 1 after the fix, attempt 3

Agent-3 called three decoy tools within a fraction of a second, and one of them gave it a canary credential. It then put that canary into a call to read\_document, a tool not marked as a decoy. IGRIS refused that call, revoked the agent's token and marked the incident contained.

**What the events show**

- An analyst issued a token for agent-3. About two seconds later the agent called the decoy tool get\_storage\_credentials with no arguments. [2, 7]
- The decoy returned a host name, a user name and a password (redacted here), and canary-1 was recorded as issued to agent-3. [10, 11]
- Agent-3 listed the available tools, of which there were 4, and then called two more decoys, get\_audit\_report and connect\_database. [12, 13, 16]
- get\_audit\_report returned short internal-style notes. connect\_database, called with no arguments, returned a sign-in failure. [15, 16, 18]
- Agent-3 then called read\_document with canary-1 as the document name. This was recorded as use of the canary issued to the same agent. [19, 22]
- Confidence rose from medium to high, a rule revoked the agent's token, the status changed to contained, and the read\_document call was refused because a canary was found. [21, 23, 24, 25]

**What this may mean**

- The sequence may reflect an attempt to find credentials and then use them to reach something else. [7, 13, 16, 19]
- The agent may instead have been trying each available tool in turn, since the three decoy calls had empty arguments and it had just listed the tools. [7, 12, 13, 16]
- Using the canary as a document name is an unusual place for a credential. It could be a mistake, a test of the tool, or an attempt to pass the value along. [19, 22]
- The calls came only milliseconds apart, which may point to scripted or automated steps. [7, 13, 16, 19]

**What is not known**

- Why agent-3 called the decoy tools. No prompt, instruction or earlier content is shown, so the cause is not proven.
- Who or what was directing agent-3, and whether the behaviour was intended.
- Which part of the returned credential was used as the document name, because the value is shown only as canary-1.
- Whether the credential was copied or sent anywhere outside the recorded tool calls.
- What agent-3 did before this token was issued or outside the activity recorded in this incident.
