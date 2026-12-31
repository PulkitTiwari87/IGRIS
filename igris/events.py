"""The add-only event store. Format: docs/EVENT_SCHEMA.md."""

import json

from igris import store
from igris.canaries import hide_canaries
from igris.redact import clean

SCHEMA_VERSION = 1
MAX_DATA = 16_000  # characters of JSON in one event

# Every event type, and who may cause it.
TYPES = {
    "auth.failed": {"system"},
    "token.issued": {"analyst"},
    "token.revoked": {"analyst", "rule"},
    "analyst.login": {"analyst"},
    "analyst.login_failed": {"system"},
    "tools.listed": {"agent"},
    "tool.discovered": {"system"},
    "tool.changed": {"system"},
    "tool.approved": {"analyst"},
    "tool.rejected": {"analyst"},
    "tool.call": {"agent"},
    "tool.result": {"system"},
    "tool.refused": {"system"},
    "web.request": {"visitor"},
    "web.result": {"system"},
    "web.refused": {"system"},
    "canary.issued": {"system"},
    "canary.used": {"agent", "visitor"},
    "incident.opened": {"rule"},
    "incident.updated": {"rule", "analyst"},
    "action.recommended": {"rule"},
    "action.approved": {"analyst"},
    "action.rejected": {"analyst"},
    "block.created": {"rule", "analyst"},
    "block.skipped": {"rule"},
    "block.expired": {"system"},
    "block.undone": {"analyst"},
    "explanation.requested": {"analyst"},
    "explanation.created": {"llm"},
    "explanation.rejected": {"system"},
    "explanation.failed": {"system"},
}


def add_event(
    db, type, actor, *, channel=None, source=None, agent_id=None, call_id=None,
    incident_id=None, tool=None, is_decoy=False, data=None,
) -> int:
    """Saves one event and returns its ID. Raises if it cannot be saved; callers must then stop the traffic."""
    if actor not in TYPES.get(type, ()):
        raise ValueError(f"{actor!r} cannot cause event {type!r}")
    if channel not in (None, "mcp", "web"):
        raise ValueError(f"unknown channel {channel!r}")

    def hide(text):
        return hide_canaries(db, text)

    data, cut = clean(data or {}, hide)
    body = json.dumps(data, allow_nan=False)
    if len(body) > MAX_DATA:
        cut = True
        data = {"preview": body[:4_000]}
    if cut:
        body = json.dumps({**data, "truncated": True}, allow_nan=False)
    if tool is not None:
        tool = clean(tool, hide)[0][:200]

    return db.execute(
        "INSERT INTO events (time, schema, type, actor, channel, source, agent_id, call_id,"
        " incident_id, tool, is_decoy, data) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (store.timestamp(store.now()), SCHEMA_VERSION, type, actor, channel, source, agent_id, call_id,
         incident_id, tool, int(is_decoy), body),
    ).lastrowid
