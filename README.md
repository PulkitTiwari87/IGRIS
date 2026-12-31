# IGRIS AI

IGRIS is a planned defensive security tool against hostile AI agents. It aims to detect both an organisation's own agents being hijacked and foreign agents attacking from outside, show the evidence, and contain them under explicit policy.

> **Status: early build.** The MCP proxy and web guard record and control traffic in the lab, and serve decoys with unique fake credentials. Fixed rules open incidents, revoke test tokens and block addresses temporarily after a fake credential is used. The console and explanations are not built yet. See [project status](docs/PROJECT_STATUS.md).

## First demonstration

**Internal agent:** a test agent reads a poisoned document, calls a decoy tool and tries to use a fake credential. IGRIS detects it, builds a timeline, explains the evidence and revokes the agent's test token.

**Foreign agent:** a scripted attacker probes our own test web app, takes a fake credential from a decoy page and tries it from another address. IGRIS links the two addresses and temporarily blocks the one that used it.

## Run the lab

For synthetic data on one computer only. Run each command from the project folder, in PowerShell.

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
- **MCP proxy:** agents connect to `http://127.0.0.1:8100/mcp` with a token from `python -m igris token <agent-name>`.
- **Tools:** they stay hidden until approved. Use `python -m igris tools --full`, then `python -m igris approve <hash>`.

- **Decoys:** three decoy tools are always listed among the approved ones, and `serve` prints the three decoy pages it placed. Any request carrying a fake credential from a decoy is stopped.

- **Incidents:** decide them from the command line until the console is built:

```text
python -m igris incidents                       # incidents and active blocks
python -m igris incident 1                      # timeline of incident 1
python -m igris incident 1 --approve            # revoke the token or block the address
python -m igris incident 1 --reject --note "why"
python -m igris unblock 1 --note "why"          # end block 1 now
```

In the lab, every visitor has the address 127.0.0.1, so using a web decoy's credential blocks you as well for 15 minutes. End it with `unblock`, or set `IGRIS_NEVER_BLOCK=127.0.0.1` in `.env`.

Run all tests with `.venv/Scripts/python -m pytest`.

## Documents

| Start here | Purpose |
|---|---|
| [Project status](docs/PROJECT_STATUS.md) | What is done, open and next |
| [Product brief](docs/PRODUCT_BRIEF.md) | The product on a few pages, with the stage of every capability |
| [Project vision](docs/PROJECT_VISION.md) | Why IGRIS exists and where it is going |

| Product and planning | Purpose |
|---|---|
| [Product requirements](docs/PRODUCT_REQUIREMENTS.md) | Users and numbered MVP requirements |
| [Implementation plan](docs/DEVELOPMENT_ROADMAP.md) | One plan for both sides: milestones, deployment plan and customer discovery |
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
