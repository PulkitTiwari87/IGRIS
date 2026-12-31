# IGRIS AI: Data Model

**Status:** Approved by founder 2026-12-27. All tables are built.
**Date:** 2026-12-27
**Database:** SQLite, one file

## Relationships

```text
agents ──< events >── incidents
   │                      │
   └──< canaries          └── one agent, or one tool for definition changes

tools ──< events

web source address ──< events, canaries, blocks >── incidents
```

## Tables

### `agents`

| Column | Type | Notes |
|---|---|---|
| `id` | text, primary key | For example `agent-test-1` |
| `token_hash` | text, unique | The token itself is never stored |
| `created_at` | text | UTC |
| `expires_at` | text | UTC |
| `revoked_at` | text, optional | Set once and never cleared |

Issuing a new token for a revoked agent creates a new agent record.

### `tools`

| Column | Type | Notes |
|---|---|---|
| `id` | integer, primary key | |
| `name` | text | |
| `definition` | text | Full JSON definition |
| `definition_hash` | text | SHA-256 of the definition in a fixed key order |
| `is_decoy` | integer | 0 or 1 |
| `status` | text | See below |
| `first_seen_at` | text | UTC |
| `decided_at` | text, optional | UTC |

`name` and `definition_hash` are unique together, so a changed definition creates a new row and keeps the old one. At most one definition per name can be approved. Decoys are approved automatically because they ship with IGRIS. No `tool.approved` event is written for them. A real tool with the same name as a decoy is recorded but cannot be approved or called. At every start IGRIS reads the real tools first, and decoys take other names. A tool that appears later has to wait for a restart. An exact copy of a decoy's definition is ignored without a record.

### `canaries`

| Column | Type | Notes |
|---|---|---|
| `id` | text, primary key | For example `canary-3` |
| `value` | text, unique | Fictional credential, stored for matching |
| `agent_id` | text, optional | Agent that received it |
| `source` | text, optional | Web address that received it |
| `event_id` | integer | The `canary.issued` event |

Exactly one of `agent_id` and `source` is set.

Each decoy answer with a credential adds one row. Only the request rate limit bounds this; search time does not grow with the number of rows.

### `blocks`

| Column | Type | Notes |
|---|---|---|
| `id` | integer, primary key | |
| `source` | text | Blocked address |
| `incident_id` | integer | Why it was blocked |
| `automatic` | integer | 0 or 1; only automatic blocks count towards the cap |
| `created_at` | text | UTC |
| `expires_at` | text | UTC, always set |
| `undone_at` | text, optional | Set once |
| `expiry_saved` | integer | 0 or 1; whether the `block.expired` event has been written |

A new reason to block an address that is already blocked renews that block instead of adding a second one, so an address has at most one active block.

A block is active until `expires_at` or `undone_at`, whichever comes first. Expiry is checked on every request, so it works even if the `block.expired` event is written late.

### `events`

Columns match the [event schema](EVENT_SCHEMA.md). `data` is stored as JSON text. Database triggers refuse updates, deletes and replacing an existing row.

Indexes: `(agent_id, id)`, `(source, id)`, `(incident_id, id)` and `(call_id)`. Two small ones cover only used canaries `(incident_id)` and tool decisions `(tool, id)`.

### `incidents`

| Column | Type | Notes |
|---|---|---|
| `id` | integer, primary key | |
| `rule` | text | First rule that opened it: R1 to R6 |
| `confidence` | text | `medium` or `high`, set by rules |
| `status` | text | See below |
| `agent_id` | text, optional | Set for internal-agent incidents |
| `source` | text, optional | Set for web incidents: the address that triggered it |
| `tool_id` | integer, optional | Set for tool-definition changes |
| `trigger_event_id` | integer | |
| `opened_at` | text | UTC |
| `decided_at` | text, optional | UTC |
| `explanation` | text, optional | Latest valid explanation, as JSON, with its model, time and the newest event it knew about |

### `console_password`

One row at most. `hash` holds a random salt and the scrypt hash of the analyst password. Sessions are kept in memory only.

## Allowed status changes

Any other change is refused.

### Tool definition

| From | To | When |
|---|---|---|
| `pending` | `approved` | Analyst approves |
| `pending` | `rejected` | Analyst rejects |
| `approved` | `replaced` | A different definition is seen for the same tool |

Once replaced, the tool is unavailable until its new definition is approved. If the server returns to an old definition, that definition needs approval again: `replaced` → `pending`.

### Incident

| From | To | When |
|---|---|---|
| New | `awaiting_decision` | R1, R3, R4 or R6; or R5 when the block was skipped |
| New | `contained` | R2, R5 with a block, or R3 when an analyst already rejected that definition |
| `awaiting_decision` | `contained` | Analyst approves the revocation or block, analyst rejects a changed tool, R2 follows R1, or R5 blocks after R4 or R6 |
| `awaiting_decision` | `dismissed` | Analyst rejects the recommendation, or approves the changed tool |

`contained` and `dismissed` are final. Later activity opens a new incident. "Contained" means IGRIS revoked the token, blocked the tool or temporarily blocked the address. If a block is undone, the incident keeps its status and shows the undo. It does not mean all harm was prevented.

An agent or web address has at most one `awaiting_decision` incident. Further triggers are added to it, once for each rule and pattern. The database itself refuses a second waiting incident and any change to a final status. Requests already under way when a token is revoked or an address is blocked are added to that incident. Other addresses and agents linked by a canary are found through the incident's events.

## Changes that must be saved together

| Operation | Saved in one transaction |
|---|---|
| Issue canary | Canary row and `canary.issued` |
| Canary use | `canary.used`, incident, token revocation and their events |
| Web canary use | `canary.used`, incident, block and their events. The cap is checked in the same transaction |
| Undo block | Block and `block.undone` |
| Analyst decision | Incident status, action and their events |
| Tool decision | Tool status, any linked incident and their events |

Two decisions on the same incident can arrive together. The status is checked inside the transaction, so only the first succeeds.

## Keeping and deleting data

Stage 1 uses synthetic data, and deleting the database file resets the lab. Retention periods and personal-data deletion must be designed before any pilot, because they conflict with an add-only event table.

## When to move to PostgreSQL

Move when more than one process must write, when several analysts work at once, or when measured write speed becomes a limit.
