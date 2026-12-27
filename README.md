# IGRIS AI

IGRIS is a planned defensive security tool against hostile AI agents. It aims to detect both an organisation's own agents being hijacked and foreign agents attacking from outside, show the evidence, and contain them under explicit policy.

> **Status: early build.** The shared foundation (events, tokens, temporary blocks) is built and tested. There is nothing to run as a product yet. See [project status](docs/PROJECT_STATUS.md).

## First demonstration

**Internal agent:** a test agent reads a poisoned document, calls a decoy tool and tries to use a fake credential. IGRIS detects it, builds a timeline, explains the evidence and revokes the agent's test token.

**Foreign agent:** a scripted attacker probes our own test web app, takes a fake credential from a decoy page and tries it from another address. IGRIS links the two addresses and temporarily blocks the one that used it.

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
