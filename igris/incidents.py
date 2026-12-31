"""Incidents: opened by fixed rules, decided by rules or an analyst. Rules: docs/ARCHITECTURE.md.

Nothing here reads LLM output, and captured text never influences a decision.
"""

import json
import logging
from datetime import datetime, timedelta

from igris import store
from igris.blocks import BlockLimits, active_block, create_block
from igris.events import add_event
from igris.tokens import revoke_token

log = logging.getLogger("igris")

RULES = {
    "R1": "a decoy tool was called",
    "R2": "a canary was used in a tool call",
    "R3": "an approved tool's definition changed",
    "R4": "two different decoy pages were visited",
    "R5": "a canary was used to log in to the web app",
    "R6": "automated hostile behaviour",
}
REVOKE, BLOCK, REVIEW = "revoke token", "block address", "review tool"

SHOWN_BEFORE, SHOWN_AFTER = 50, 200  # events of the agent or address around the first trigger
PRECEDING = timedelta(minutes=10)


class DecisionRefused(Exception):
    """This incident or tool cannot be decided this way, or no longer."""


# --- rules ---


def decoy_called(db, agent_id: str, trigger: int, tool: str):
    """R1. Never revokes anything by itself."""
    _raise(db, "R1", trigger, agent_id=agent_id, pattern=tool)


def canary_used_by_agent(db, agent_id: str, trigger: int, canaries, **about) -> int:
    """R2. Revokes the token of the agent that used the canary, and of nobody else."""
    with store.transaction(db):
        incident_id = _raise(db, "R2", trigger, agent_id=agent_id)
        _record_use(db, canaries, "agent", agent_id=agent_id, incident_id=incident_id, **about)
        revoke_token(db, agent_id, "rule", "canary used", incident_id)
        _finish(db, incident_id, "contained", "rule")
    return incident_id


def canary_used_by_visitor(db, source: str, trigger: int, canaries, limits: BlockLimits, **about) -> int:
    """R5. Blocks the address that used the canary for a while, if the limits allow it."""
    with store.transaction(db):
        incident_id = _raise(db, "R5", trigger, source=source)
        _record_use(db, canaries, "visitor", source=source, incident_id=incident_id, **about)
        if create_block(db, source, incident_id, automatic=True, limits=limits):
            _finish(db, incident_id, "contained", "rule")
        else:
            _recommend(db, incident_id, BLOCK, source=source)
    return incident_id


def _record_use(db, canaries, actor: str, **about):
    for canary in canaries:
        add_event(
            db, "canary.used", actor, **about,
            data={
                "canary_id": canary["id"],
                "issued_to": canary["agent_id"] or canary["source"],
                "issued_channel": "mcp" if canary["agent_id"] else "web",
                "issued_event": canary["event_id"],
            },
        )


def web_pattern(db, source: str, trigger: int, rule: str, pattern: str | None):
    """R4 and R6. Only recommend a block."""
    _raise(db, rule, trigger, source=source, pattern=pattern)


def tool_changed(db, name: str, tool_id: int, trigger: int, *, already_rejected: bool):
    """R3. The tool is already unavailable. `tool_id` is the new definition."""
    incident_id = _raise(db, "R3", trigger, tool_id=tool_id, tool=name)
    if already_rejected:  # an analyst has refused exactly this definition before, so nothing is left to decide
        _finish(db, incident_id, "contained", "rule")


def tool_decided(db, name: str, approved: bool):
    """The analyst's decision about a changed tool also decides its incident."""
    incident = db.execute(
        "SELECT i.id FROM incidents i JOIN tools t ON t.id = i.tool_id"
        " WHERE t.name = ? AND i.status = 'awaiting_decision'", (name,),
    ).fetchone()
    if incident:
        _finish(db, incident["id"], "dismissed" if approved else "contained", "analyst")


def _raise(db, rule, trigger, *, agent_id=None, source=None, tool_id=None, tool=None, pattern=None) -> int:
    """Opens an incident, or adds the trigger to the one this agent or address already has."""
    confidence = "medium" if rule in ("R1", "R4", "R6") else "high"
    about = {"channel": "web" if source else "mcp", "agent_id": agent_id, "source": source, "tool": tool}
    detail = {"pattern": pattern} if pattern else {}
    with store.transaction(db):
        current = _current(db, agent_id, source)
        if current is None:
            incident_id = db.execute(
                "INSERT INTO incidents (rule, confidence, status, agent_id, source, tool_id, trigger_event_id, opened_at)"
                " VALUES (?, ?, 'awaiting_decision', ?, ?, ?, ?, ?)",
                (rule, confidence, agent_id, source, tool_id, trigger, store.timestamp(store.now())),
            ).lastrowid
            about["incident_id"] = incident_id
            add_event(
                db, "incident.opened", "rule", **about,
                data={"rule": rule, "confidence": confidence, "trigger_event": trigger, **detail},
            )
            log.warning("incident %s opened: %s", incident_id, RULES[rule])  # no captured text here
            if action := {"R1": REVOKE, "R3": REVIEW, "R4": BLOCK, "R6": BLOCK}.get(rule):
                _recommend(db, incident_id, action, agent_id=agent_id, source=source, tool=tool)
            return incident_id

        about["incident_id"] = current["id"]
        # The same rule and pattern is added once only, so that a flood cannot fill the incident.
        if not _has_trigger(db, current["id"], rule, pattern):
            add_event(
                db, "incident.updated", "rule", **about,
                data={"field": "trigger_event", "old": current["trigger_event_id"], "new": trigger, "rule": rule, **detail},
            )
        if confidence == "high" and current["confidence"] != "high":
            db.execute("UPDATE incidents SET confidence = 'high' WHERE id = ?", (current["id"],))
            add_event(
                db, "incident.updated", "rule", **about, data={"field": "confidence", "old": "medium", "new": "high"}
            )
        return current["id"]


def _current(db, agent_id, source):
    """The incident that new activity belongs to: one that is waiting, or one whose response is still in force.

    The second case covers requests that were already under way when the token was revoked or the address blocked.
    """
    if agent_id:
        return db.execute(
            "SELECT * FROM incidents WHERE agent_id = ? AND status != 'dismissed'"
            " ORDER BY status = 'awaiting_decision' DESC, id DESC LIMIT 1", (agent_id,),
        ).fetchone()
    if source:
        waiting = db.execute(
            "SELECT * FROM incidents WHERE source = ? AND status = 'awaiting_decision'", (source,)
        ).fetchone()
        if waiting:
            return waiting
        return db.execute(
            "SELECT i.* FROM incidents i JOIN blocks b ON b.incident_id = i.id WHERE b.id = ?",
            (active_block(db, source),),
        ).fetchone()
    return None


def _has_trigger(db, incident_id, rule, pattern) -> bool:
    return db.execute(
        "SELECT 1 FROM events WHERE incident_id = ? AND type IN ('incident.opened', 'incident.updated')"
        " AND json_extract(data, '$.rule') = ? AND json_extract(data, '$.pattern') IS ? LIMIT 1",
        (incident_id, rule, pattern),
    ).fetchone() is not None


def _recommend(db, incident_id, action, *, source=None, **about):
    """Saves a recommendation, once for each incident."""
    if not db.execute(
        "SELECT 1 FROM events WHERE incident_id = ? AND type = 'action.recommended' LIMIT 1", (incident_id,)
    ).fetchone():
        about |= {"incident_id": incident_id, "channel": "web" if source else "mcp", "source": source}
        add_event(db, "action.recommended", "rule", **about, data={"action": action})


def _finish(db, incident_id, status, actor) -> bool:
    """Moves a waiting incident to a final status. Returns False if it was already final."""
    changed = db.execute(
        "UPDATE incidents SET status = ?, decided_at = ? WHERE id = ? AND status = 'awaiting_decision'",
        (status, store.timestamp(store.now()), incident_id),
    ).rowcount
    if changed:
        add_event(
            db, "incident.updated", actor, incident_id=incident_id,
            data={"field": "status", "old": "awaiting_decision", "new": status},
        )
        if actor == "rule":
            log.warning("incident %s: %s automatically", incident_id, status)
    return bool(changed)


# --- decisions by an analyst ---


def decide_incident(db, incident_id: int, *, approve: bool, note: str = "", limits: BlockLimits):
    """Carries out or rejects the recommendation. Of two simultaneous decisions, only the first succeeds."""
    if not approve and not note.strip():
        raise DecisionRefused("a rejection needs a note")
    with store.transaction(db):  # holds the write lock, so nothing can change between the check and the action
        incident = find_incident(db, incident_id)
        if incident["status"] != "awaiting_decision":
            raise DecisionRefused(f"incident {incident_id} is already {incident['status']}")
        if incident["tool_id"]:
            raise DecisionRefused("approve or reject the changed tool instead")
        agent_id, source = incident["agent_id"], incident["source"]
        done = True
        if approve and agent_id:
            revoke_token(db, agent_id, "analyst", "incident approved", incident_id)
        elif approve:
            done = create_block(db, source, incident_id, automatic=False, limits=limits) is not None
        if done:
            add_event(
                db, "action.approved" if approve else "action.rejected", "analyst",
                channel="web" if source else "mcp", agent_id=agent_id, source=source, incident_id=incident_id,
                data={"action": BLOCK if source else REVOKE, "note": note},
            )
            _finish(db, incident_id, "contained" if approve else "dismissed", "analyst")
    if not done:  # outside the transaction, so that the block.skipped event stays
        raise DecisionRefused("this address is on the never-block list, so the incident is still waiting")


# --- reading ---


def find_incident(db, incident_id: int):
    incident = db.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
    if incident is None:
        raise DecisionRefused(f"there is no incident {incident_id}")
    return incident


def timeline(db, incident_id: int) -> list[dict]:
    """The incident's evidence in recorded order. Each event has a `label`: trigger, preceding content or empty.

    "Preceding content" is what the agent received shortly before. It is not claimed to be the cause.
    """
    incident = find_incident(db, incident_id)
    first = incident["trigger_event_id"]
    rows = {}

    def take(where, *values):
        for row in db.execute(f"SELECT * FROM events WHERE {where}", values):
            rows[row["id"]] = {**dict(row), "data": json.loads(row["data"]), "label": ""}

    take("id = ?", first)
    take("incident_id = ? ORDER BY id LIMIT 500", incident_id)
    triggers = {first}
    for event in list(rows.values()):
        if event["type"] == "incident.updated" and event["data"].get("field") == "trigger_event":
            triggers.add(event["data"]["new"])
        if event["type"] == "canary.used":  # how the canary was given out, perhaps to somebody else
            issued = event["data"]["issued_event"]
            take("id = ? OR call_id = (SELECT call_id FROM events WHERE id = ?)", issued, issued)
    for trigger in triggers:
        take("id = ?", trigger)
    if incident["tool_id"]:
        name = rows[first]["tool"]
        take("tool = ? AND type IN ('tool.discovered', 'tool.approved', 'tool.rejected', 'tool.changed') LIMIT 100", name)
    else:
        column = "agent_id" if incident["agent_id"] else "source"
        party = incident[column]
        take(f"{column} = ? AND id < ? ORDER BY id DESC LIMIT {SHOWN_BEFORE}", party, first)
        take(f"{column} = ? AND id > ? ORDER BY id LIMIT {SHOWN_AFTER}", party, first)

    since = store.timestamp(datetime.fromisoformat(rows[first]["time"]) - PRECEDING)
    for event in rows.values():
        if event["id"] in triggers:
            event["label"] = "trigger"
        elif (
            incident["agent_id"] and event["type"] == "tool.result" and event["agent_id"] == incident["agent_id"]
            and event["id"] < first and event["time"] >= since and not event["is_decoy"]
        ):
            event["label"] = "preceding content"
    return [rows[key] for key in sorted(rows)]


def rules_met(db, incident_id: int) -> list[str]:
    """Every rule behind this incident, in the order they were met."""
    rows = db.execute(
        "SELECT json_extract(data, '$.rule') FROM events WHERE incident_id = ?"
        " AND type IN ('incident.opened', 'incident.updated') ORDER BY id", (incident_id,),
    )
    return list(dict.fromkeys(row[0] for row in rows if row[0]))


def related_incidents(db, incident_id: int) -> list[int]:
    """Other incidents in which one of the same canaries was used."""
    used = "SELECT json_extract(data, '$.canary_id') FROM events WHERE type = 'canary.used' AND incident_id = ?"
    return [row[0] for row in db.execute(
        "SELECT DISTINCT incident_id FROM events WHERE type = 'canary.used' AND incident_id != ?"
        f" AND json_extract(data, '$.canary_id') IN ({used}) ORDER BY incident_id", (incident_id, incident_id),
    )]
