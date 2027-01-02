# M7 README Test

**Status:** prepared, **not done yet**; the founder skipped it for now on 2027-01-01. It needs a person who has never seen IGRIS. The founder runs it.
**Target:** 15 minutes ([NFR-7](PRODUCT_REQUIREMENTS.md))

## Before you start

- **The person:** can use PowerShell a little, and has never seen IGRIS or its code. Nobody who built it, and no AI.
- **The computer:** Windows 11 with Python 3.12, Git and internet, without a copy of IGRIS. If either has to be installed first, time that separately.
- On a computer where IGRIS has run before, stop it first. Only one demonstration can run at a time.
- Push the README first, because the person reads it on GitHub.

## What to say to the person

Give them only the address <https://github.com/PulkitTiwari87/IGRIS> and this text:

> Please follow the README under "Try it" until you can answer two questions. Which agent or visitor did IGRIS stop by itself, and why? Then take one decision that is still open. Say aloud what you think and where you hesitate. We are testing the instructions, not you.

## Rules for you

- Start the clock when they open the page. Stop it when they have answered both questions and taken the decision.
- Do not help or explain. If they are stuck for more than 3 minutes, help them, and write down what you said. The run then counts as **not passed**, but it is still useful.
- Write down where they hesitate, even when they manage.
- Do not write down their name or anything personal.

**Passed:** everything done without help, within 15 minutes.

## Result

| Question | Answer |
|---|---|
| Date and commit | |
| Experience (for example: developer, new to Python) | |
| Were Python 3.12 and Git already there? If not, minutes to install them | |
| Minutes until the demonstration printed its address | |
| Minutes until they were logged in | |
| Minutes in total | |
| Which incident they named, and was the reason right? | |
| Which decision they took | |
| Help given, word for word | |
| Where they hesitated or misunderstood something | |
| Passed? | |

## Rehearsal by Claude

On 2027-01-01 Claude followed the README at commit `40f01fb` in a fresh copy from GitHub, with no stored packages. **This is not the test:** Claude built IGRIS and knows it.

| Step | Time on the founder's computer |
|---|---|
| Copy from GitHub | 2 s |
| Create the Python environment | 10 s |
| Install the packages | 98 s |
| Demonstration ready | 5 s |

Logging in and opening an incident worked in the browser built into the Claude app. Taking a decision was not tried in this rehearsal. Found and corrected in the README:

- It did not say how to get the project folder.
- Two commands, for the console password and for help, failed because they used the wrong Python. IGRIS printed the same wrong password command in two places; those are corrected too.
- The console says "canary" where the README said "fake credential".
