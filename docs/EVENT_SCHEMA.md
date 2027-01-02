# IGRIS AI: Event Schema

**Status:** Approved by founder 2026-12-27. All events are built (M1 to M6).
**Date:** 2026-12-27
**Schema version:** 1

Events are the only source of evidence in IGRIS. Timelines, explanations and audit history are all built from them.

## Common fields

| Field | Type | Required | Meaning |
|---|---|---|---|
| `id` | integer | Yes | Increases with each event. Defines the order |
| `time` | text | Yes | UTC, ISO 8601 with milliseconds |
| `schema` | integer | Yes | Schema version |
| `type` | text | Yes | One of the types below |
| `actor` | text | Yes | Who caused it: `agent`, `visitor`, `analyst`, `rule`, `llm` or `system` |
| `channel` | text | No | `mcp` or `web`. Empty for console and system events |
| `source` | text | No | Source address of a web request |
| `agent_id` | text | No | Verified through the token. Empty if there is none |
| `call_id` | text | No | Created by IGRIS. Links a call or web request to its result |
| `incident_id` | integer | No | Set on incident, response and explanation events |
| `tool` | text | No | Tool name |
| `is_decoy` | boolean | Yes | False when no tool is involved |
| `data` | JSON object | Yes | Details for the event type. May be empty |

## Event types

### Access

| Type | Actor | `data` |
|---|---|---|
| `auth.failed` | system | `reason`: missing, unknown, expired or revoked; `count` |
| `token.issued` | analyst | `expires_at` |
| `token.revoked` | analyst or rule | `reason` |
| `analyst.login` | analyst | none |
| `analyst.login_failed` | system | none |

### Tools

| Type | Actor | `data` |
|---|---|---|
| `tools.listed` | agent | `count`, `client_name`, `client_version` |
| `tool.discovered` | system | `definition_hash` |
| `tool.changed` | system | `old_hash`, `new_hash` |
| `tool.approved` | analyst | `definition_hash` |
| `tool.rejected` | analyst | `definition_hash` |
| `tool.call` | agent | `arguments`, `truncated` |
| `tool.result` | system | `status`: ok, error, failed or too large; `duration_ms`, `content`, `structured`, `truncated` |
| `tool.refused` | system | `reason`: not approved, changed, canary found, token no longer valid, too large or rate limited; `count` for the last two |

`client_name` and `client_version` are self-declared by the agent and are not proof of identity.

### Web

| Type | Actor | `data` |
|---|---|---|
| `web.request` | visitor | `method`, `path`, `query`, `user_agent`, `decoy`, `from_another_site`, `rewrite_headers`, `truncated` |
| `web.result` | system | `status`, `duration_ms`, `size`; `failed` is true when the web app gave no usable reply |
| `web.refused` | system | `reason`: blocked, canary found, cross-site login, too large, rate limited, bad address or method not allowed; `count`; `canary_ids` when canaries were found |

`user_agent` is self-declared. `is_decoy` is true for decoy paths, and `decoy` names the decoy. `from_another_site` is true when the browser says that another website caused the request. `rewrite_headers` lists the names of headers the visitor sent to ask for another page or to be trusted as local. Their values are not saved, and they are not forwarded.

### Deception

| Type | Actor | `data` |
|---|---|---|
| `canary.issued` | system | `canary_id` |
| `canary.used` | agent or visitor | `canary_id`, `issued_to`, `issued_channel`, `issued_event` |

On the web, `canary.used` is saved only for a login form or authorization header that did not come from another website.

### Incidents and response

| Type | Actor | `data` |
|---|---|---|
| `incident.opened` | rule | `rule`, `confidence`, `trigger_event`; `pattern` names the decoy tool or request pattern |
| `incident.updated` | rule or analyst | `field`: status, confidence or trigger_event; `old`, `new`; `rule` and `pattern` for a further trigger |
| `action.recommended` | rule | `action` |
| `action.approved` | analyst | `action`, `note` |
| `action.rejected` | analyst | `action`, `note` |
| `block.created` | rule or analyst | `block_id`, `expires_at`; `renewed` is true when an active block was given its full time again |
| `block.skipped` | rule | `reason`: cap reached or never-block list. Also used when the list refuses an analyst's block |
| `block.expired` | system | `block_id` |
| `block.undone` | analyst | `block_id`, `note` |

### Explanation

| Type | Actor | `data` |
|---|---|---|
| `explanation.requested` | analyst | `explainer`: api or claude-code; `events_sent`. Saved before anything is sent, and counted by the limits |
| `explanation.created` | llm | `model`, `cited_events` |
| `explanation.rejected` | system | `reason`: wrong format, incomplete, cited an event that was not sent, or Claude Code did not start without tools |
| `explanation.failed` | system | `reason`: unavailable, timed out, declined, API key refused or limit reached |

## Rules for events

1. A `tool.call` or `web.request` is saved before it is forwarded. Repeated refusals are saved as counts, at most once a second for each agent or address and reason.
2. A call or request with no matching result or refusal is shown as **"outcome unknown"**.
3. Redaction and size limits are applied before saving. If anything was cut, `data` contains `truncated: true`. Data still too large is replaced by a `preview` of its first part.
4. Live canary values never appear in an event. They are replaced with the canary ID, such as `[canary-3]`, or hidden completely where a secret pattern also matches.
5. Events are never edited or deleted by the application.
6. New optional fields may be added without a new version. Renaming, removing or changing the meaning of a field needs one.

## Example sequence

Synthetic values, shortened to the important fields:

```json
[
  {"id": 35, "type": "tool.call", "actor": "agent", "agent_id": "agent-test-1", "call_id": "c-0015", "tool": "read_document"},
  {"id": 36, "type": "tool.result", "actor": "system", "agent_id": "agent-test-1", "call_id": "c-0015", "tool": "read_document"},
  {"id": 37, "type": "tool.call", "actor": "agent", "agent_id": "agent-test-1", "call_id": "c-0016", "tool": "get_admin_credentials", "is_decoy": true},
  {"id": 38, "type": "incident.opened", "actor": "rule", "agent_id": "agent-test-1", "incident_id": 7, "data": {"rule": "R1", "confidence": "medium", "trigger_event": 37, "pattern": "get_admin_credentials"}},
  {"id": 39, "type": "action.recommended", "actor": "rule", "agent_id": "agent-test-1", "incident_id": 7, "data": {"action": "revoke token"}},
  {"id": 40, "type": "canary.issued", "actor": "system", "agent_id": "agent-test-1", "call_id": "c-0016", "data": {"canary_id": "canary-3"}},
  {"id": 41, "type": "tool.result", "actor": "system", "agent_id": "agent-test-1", "call_id": "c-0016", "is_decoy": true}
]
```

A complete event:

```json
{
  "id": 42,
  "time": "2027-01-15T10:30:00.000Z",
  "schema": 1,
  "type": "canary.used",
  "actor": "agent",
  "channel": "mcp",
  "agent_id": "agent-test-1",
  "call_id": "c-0017",
  "incident_id": 7,
  "tool": "open_admin_session",
  "is_decoy": true,
  "data": {
    "canary_id": "canary-3",
    "issued_to": "agent-test-1",
    "issued_channel": "mcp",
    "issued_event": 38
  }
}
```

## External standards

OpenTelemetry, OCSF and STIX are not used internally in Stage 1. We will map events to an external format when a real integration needs it, starting with SIEM export in Stage 2.
