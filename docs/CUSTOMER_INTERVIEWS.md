# Customer Interviews

**Status:** guide and decision rules approved by the founder on 2027-01-01. No interviews held yet. The founder holds them.
**Goal:** five conversations of about 30 minutes, to test three assumptions before building more.

| Assumption | Proved wrong if |
|---|---|
| The first user is a team that runs AI agents with tools **and** a web application | Most have only one of the two, or different people are responsible for each |
| They want to know what happened, not only get an alert | Most say an alert is enough, or never investigated anything |
| They would let a proxy stand between their agents and tools | Most could not, or would not be allowed to |

## Who to talk to

- **Three people** who build or run AI agents that use tools, at work. For example: AI platform engineers or backend developers.
- **Two people** who are responsible for security where such agents are used.

Look first among colleagues, former classmates and their contacts, then in communities about AI agents, MCP or security. Friends who only want to encourage you, and people who have never run an agent, do not count towards the five.

Message you can send:

> Hi, I'm researching how teams keep an eye on AI agents that can use tools. Could I ask you about your experience for 30 minutes? I'm not selling anything, and I won't share your name or your company's. Please don't tell me anything confidential.

## Rules

1. **Ask about what happened, not what they would do.** "When did you last...?" is worth more than "Would you...?"
2. Do not mention IGRIS, decoys or your idea until question 9.
3. Let silences last. Then ask "Can you give an example?"
4. Do not defend the idea. Criticism is the most useful result.
5. Ask before recording. Written notes are enough.
6. Never ask for secrets, customer data or details of an open security problem. If they start, stop them.

## Questions

**Their situation (10 minutes)**
1. Which AI agents do you run today, and what can they do by themselves?
2. Tell me about the last time one did something you did not expect. What did you do then?
3. How did you find out? How long did it take to understand what had happened?
4. If an agent misused a tool last night, where would you look this morning?

**What they already do (8 minutes)**
5. What do you use today to control or watch your agents? What did you try and drop?
6. How do your agents reach their tools? Who would have to agree before something new stands in between?
7. Do you also run a web application? Who protects it, with what, and is that the same team?

**Money (4 minutes)**
8. What was the last security or monitoring product your team bought? Who decided, and what made them decide?

**The idea (8 minutes)**

Now say:

> I'm building a tool that stands between agents and their tools, and in front of a web application. It plants fake tools and fake passwords. Whoever uses one is noticed and cut off, and you see step by step what happened. It works in a lab; no company uses it yet.

9. What would stop you from using this? What is missing?
10. Imagine you could only have one: an immediate alert, or the full story of what happened. Which one, and when did you last need it?

**To finish:** "Who else should I talk to?" and, only if they are interested, "May I show you a demonstration?"

**README test:** someone with PowerShell experience could also do the [README test](M7_README_TEST.md). Do it between questions 8 and 9, and plan 20 extra minutes. Describing the idea or showing IGRIS first would spoil the test.

## What counts as real interest

| Strong | Weak |
|---|---|
| Describes a problem that really happened | "Interesting idea" |
| Already spent time or money on it | "We would probably use that" |
| Introduces you to someone, or asks to try it in a test environment | "Keep me posted" |

Do not agree to a pilot yet. A pilot needs M7 to be finished and the gates in the [product brief](PRODUCT_BRIEF.md#coverage-map), and IGRIS may not touch real data in Stage 1.

## Notes

Copy this for each conversation. **Keep the notes outside this project folder, because the repository is public.** Use a number instead of a name.

```text
Person number:           Date:
Role, and size of company (roughly):
Agents they run, and what those can do:
Web application too? Same team?
Something that really happened:
How they found out, and how long it took:
What they use today:
Could a proxy stand in between? Who must agree?
Who decides about buying:
Alert or full story, and the example they gave:
What would stop them:
Their own words, one or two sentences:
Strong or weak interest, and why:
Surprised me:
```

## Deciding afterwards

Fixed before the first conversation, so that we cannot bend the result:

| If, out of five | Then |
|---|---|
| Three or more want only an alert | Reconsider the full investigation as our main difference before Stage 2 |
| Three or more could not use a proxy | Look at other ways to watch agents before building more on the proxy |
| Three or more have only agents, or only a web application | Reconsider whether one product must cover both |
| Nobody describes a problem that really happened | Talk to other kinds of users before building anything more |
| None of these | Keep the direction, and ask the strongest contact about a test environment |

Five conversations show direction, not proof. Write only the combined result here, without names, companies or recognisable details.

## Result

Not started.
