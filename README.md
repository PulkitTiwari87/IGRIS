# IGRIS AI

IGRIS is a planned defensive security tool against hostile AI agents. It aims to detect both an organisation's own agents being hijacked and foreign agents attacking from outside, show the evidence, and contain them under explicit policy.

> **Status: early build.** The MCP proxy and web guard record and control traffic in the lab, and serve decoys with unique fake credentials. Fixed rules open incidents, revoke test tokens and block addresses temporarily after a fake credential is used. An analyst console shows both sides and takes decisions. An LLM can explain an incident when the analyst asks, tried so far only on invented ones. See [project status](docs/PROJECT_STATUS.md).

## Try it

You need Windows 11, [Python 3.12](https://www.python.org/downloads/windows/) and [Git](https://git-scm.com/downloads/win). `python --version` in PowerShell should show 3.12. Then run these commands one after another. Installing takes a few minutes.

```powershell
git clone https://github.com/PulkitTiwari87/IGRIS.git
cd IGRIS
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m lab.demo
```

The last command starts IGRIS and its small test lab, plays three attacks, and prints a web address and a password. Open the address in your browser to see what IGRIS recorded and to take any open decision. The console calls a fake credential a "canary". Press Ctrl+C in PowerShell to stop; everything is then deleted.

It uses invented data and addresses on your own computer only. It needs no account, key or settings file.

## First demonstration

**Internal agent:** a test agent reads a poisoned document, calls a decoy tool and tries to use a fake credential. IGRIS detects it, builds a timeline, explains the evidence and revokes the agent's test token.

**Foreign agent:** a scripted attacker probes our own test web app, takes a fake credential from a decoy page and tries it from another address. IGRIS links the two addresses and temporarily blocks the one that used it.

**Both together:** a fake credential given to a website visitor turns up in an agent's tool call. IGRIS shows both in one incident and revokes the agent's test token.

The demonstration does not use an LLM, so the explanation step is left out.

## Run the lab yourself

To connect your own test agent or change settings. For synthetic data on one computer only. Run each command from the project folder, in PowerShell.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Put two random secrets in `.env`, as the file explains. Then start each of these in its own terminal:

```powershell
.venv/Scripts/python -m lab.mcp_server
.venv/Scripts/python -m lab.web_app
.venv/Scripts/python -m igris serve
```

- **Web guard:** open `http://127.0.0.1:8300`. Opening the web app directly on port 8001 is refused.
- **MCP proxy:** agents connect to `http://127.0.0.1:8100/mcp` with a token created in the console.
- **Tools:** they stay hidden until approved in the console.
- **Decoys:** three decoy tools are always listed among the approved ones, and `serve` prints the decoy pages it placed, normally six. Any request carrying a fake credential from a decoy is stopped.
- **Console:** set a password once with `.venv/Scripts/python -m igris password`, then open `http://igris.localhost:8200`. Review incidents, approve tools, create agents and undo blocks there.

The same decisions work from the command line. See `.venv/Scripts/python -m igris --help`.

In the lab, every visitor has the address 127.0.0.1, so using a web decoy's credential blocks you as well for 15 minutes. End it on the console's Blocks page, or set `IGRIS_NEVER_BLOCK=127.0.0.1` in `.env`.

Run all tests with `.venv/Scripts/python -m pytest`. Repeat the measurements with `.venv/Scripts/python -m lab.measure attacks`, `web`, `speed` or `artex`.

## Documents

| Start here | Purpose |
|---|---|
| [Project status](docs/PROJECT_STATUS.md) | What is done, open and next |
| [M7 results](docs/M7_RESULTS.md) | What was measured, and what is not shown |
| [M6 trial results](docs/M6_TRIAL_RESULTS.md) | The 15 explanations written by a real LLM |
| [Product brief](docs/PRODUCT_BRIEF.md) | The product on a few pages, with the stage of every capability |
| [Project vision](docs/PROJECT_VISION.md) | Why IGRIS exists and where it is going |

| Product and planning | Purpose |
|---|---|
| [Product requirements](docs/PRODUCT_REQUIREMENTS.md) | Users and numbered MVP requirements |
| [Implementation plan](docs/DEVELOPMENT_ROADMAP.md) | One plan for both sides: milestones, deployment plan and customer discovery |
| [Customer interviews](docs/CUSTOMER_INTERVIEWS.md) | Questions for possible users, and how we decide afterwards |
| [Decision log](docs/DECISIONS/README.md) | What was decided and why |
| [Research and references](docs/RESEARCH_AND_REFERENCES.md) | Evidence, competitors and unverified claims |

| Technical design | Purpose |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Components and data flow |
| [Threat model](docs/THREAT_MODEL.md) | What could go wrong and planned controls |
| [Security model](docs/SECURITY_MODEL.md) | Permissions and security requirements |
| [Event schema](docs/EVENT_SCHEMA.md) | Evidence format |
| [Data model](docs/DATA_MODEL.md) | Tables and allowed status changes |
| [API specification](docs/API_SPECIFICATION.md) | Proxy, web guard and console interfaces |
| [Testing strategy](docs/TESTING_STRATEGY.md) | Tests and evaluation runs |

## Boundaries

IGRIS is defensive only. It must be used only in environments whose owner has authorised it. Stage 1 is a lab demonstration for synthetic data, not a production security product.
