"""Tool definitions: what was seen, and exactly which definition a person approved."""

import hashlib
import json

from igris import store
from igris.events import add_event
from igris.incidents import DecisionRefused, tool_changed, tool_decided


def definition_hash(definition: dict) -> str:
    text = json.dumps(definition, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def sync_tools(db, definitions: list[dict]) -> dict[str, dict]:
    """Records new and changed definitions. Returns those offered now that are also approved, by name.
    A real tool with a decoy's name is recorded but never returned.

    If a server offers two different tools with one name, neither can stay approved.
    """
    with store.transaction(db):
        for definition in definitions:
            _sync_one(db, definition["name"], definition)
        approved = db.execute("SELECT name, definition_hash FROM tools WHERE status = 'approved' AND is_decoy = 0").fetchall()
    allowed = {(row["name"], row["definition_hash"]) for row in approved}
    return {d["name"]: d for d in definitions if (d["name"], definition_hash(d)) in allowed}


def _sync_one(db, name, definition):
    new_hash = definition_hash(definition)
    current = db.execute("SELECT * FROM tools WHERE name = ? AND status = 'approved'", (name,)).fetchone()
    changed = None
    if current:
        if current["definition_hash"] == new_hash:
            return
        if not current["is_decoy"]:
            db.execute("UPDATE tools SET status = 'replaced' WHERE id = ?", (current["id"],))
            changed = add_event(
                db, "tool.changed", "system", channel="mcp", tool=name,
                data={"old_hash": current["definition_hash"], "new_hash": new_hash},
            )
    known = db.execute("SELECT * FROM tools WHERE name = ? AND definition_hash = ?", (name, new_hash)).fetchone()
    if known is None:
        db.execute(
            "INSERT INTO tools (name, definition, definition_hash, status, first_seen_at) VALUES (?, ?, ?, 'pending', ?)",
            (name, json.dumps(definition), new_hash, store.timestamp(store.now())),
        )
        add_event(db, "tool.discovered", "system", channel="mcp", tool=name, data={"definition_hash": new_hash})
    elif known["status"] == "replaced":
        # The server went back to an old definition. It needs approval again.
        db.execute("UPDATE tools SET status = 'pending', decided_at = NULL WHERE id = ?", (known["id"],))
    if changed:
        new = db.execute("SELECT * FROM tools WHERE name = ? AND definition_hash = ?", (name, new_hash)).fetchone()
        tool_changed(db, name, new["id"], changed, already_rejected=new["status"] == "rejected")


def decide_tool(db, chosen_hash: str, *, approve: bool) -> str:
    """Approves or rejects exactly the definition with this hash. Returns the tool's name."""
    status, event = ("approved", "tool.approved") if approve else ("rejected", "tool.rejected")
    with store.transaction(db):
        tool = db.execute(
            "SELECT * FROM tools WHERE definition_hash = ? AND status = 'pending'", (chosen_hash,)
        ).fetchone()
        if tool is None:
            raise DecisionRefused("no definition with this hash is waiting for a decision")
        other = db.execute(
            "SELECT is_decoy FROM tools WHERE name = ? AND status = 'approved'", (tool["name"],)
        ).fetchone()
        if approve and other:
            raise DecisionRefused(
                "a decoy has this name; restart IGRIS to move the decoy, then approve the tool"
                if other["is_decoy"] else "another definition of this tool is already approved"
            )
        db.execute(
            "UPDATE tools SET status = ?, decided_at = ? WHERE id = ?",
            (status, store.timestamp(store.now()), tool["id"]),
        )
        add_event(db, event, "analyst", tool=tool["name"], data={"definition_hash": chosen_hash})
        tool_decided(db, tool["name"], approve)
    return tool["name"]


def approved_schema(db, name: str) -> dict | None:
    row = db.execute("SELECT definition FROM tools WHERE name = ? AND status = 'approved'", (name,)).fetchone()
    return json.loads(row["definition"]).get("inputSchema") if row else None


def refusal_reason(db, name: str) -> str:
    replaced = db.execute("SELECT 1 FROM tools WHERE name = ? AND status = 'replaced' AND is_decoy = 0", (name,)).fetchone()
    return "changed" if replaced else "not approved"
