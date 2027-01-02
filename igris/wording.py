"""Turns events into plain words for the console, and captured text into harmless HTML.

Everything here returns escaped HTML. Captured text only ever fills a gap in a fixed sentence.
"""

import json
from datetime import datetime
from itertools import groupby
from os.path import commonprefix

from markupsafe import Markup, escape

from igris import store

# Look like nothing, although Python calls them printable: joiners, fillers, blanks and variation selectors.
_BLANK = {0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180B, 0x180C, 0x180D, 0x180F, 0x2800, 0x3164, 0xFFA0}
_BLANK |= {*range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)}

STATUS = {"awaiting_decision": "Waiting for your decision", "contained": "Contained", "dismissed": "Dismissed"}


def is_hidden(character: str) -> bool:
    return not character.isprintable() or ord(character) in _BLANK


def visible(text, lines=False) -> Markup:
    """Escapes text and shows each invisible or direction-changing character as its code, such as U+200B.

    With `lines`, line breaks and tabs stay as they are.
    """
    kept = "\n\t" if lines else ""
    parts = []
    for hidden, group in groupby(str(text), lambda c: c not in kept and is_hidden(c)):
        if hidden:
            parts += [Markup('<span class="code-point">U+{}</span>').format(f"{ord(c):04X}") for c in group]
        else:
            parts.append(escape("".join(group)))
    return Markup("").join(parts)


def pretty(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


def clock(timestamp: str) -> str:
    """The time, with the date in front if it was not today. UTC."""
    day, time = timestamp[:10], timestamp[11:19]
    return time if day == store.timestamp(store.now())[:10] else f"{day} {time}"


def minutes_left(expires_at: str) -> int:
    seconds = (datetime.fromisoformat(expires_at) - store.now()).total_seconds()
    return max(1, -int(-seconds // 60))


def who(event) -> tuple[str, Markup]:
    """(CSS class, name) of the agent, address or tool that an event is about."""
    if event["agent_id"]:
        return "agent", visible(event["agent_id"])
    if event["source"]:
        return "visitor", visible(event["source"])
    if event["tool"]:
        return "agent", visible(event["tool"])
    return "", escape({"auth.failed": "unknown agent"}.get(event["type"], event["actor"]))


# Gaps are filled with values from the event. {tool} is the tool's name; the others come from its data.
_SENTENCES = {
    "auth.failed": "Refused: access token {reason}",
    "token.issued": "Received an access token",
    "token.revoked": "Access token revoked: {reason}",
    "analyst.login": "Logged in to the console",
    "analyst.login_failed": "Failed login to the console",
    "tools.listed": "Listed {count} tools",
    "tool.discovered": "New tool definition seen",
    "tool.changed": "Definition changed; the tool was turned off",
    "tool.approved": "An analyst approved {tool}",
    "tool.rejected": "An analyst rejected {tool}",
    "tool.call": "Called {tool}",
    "tool.result": "Result from {tool}: {status}",
    "tool.refused": "Refused a call to {tool}: {reason}",
    "web.request": "{method} {address}",
    "web.result": "Answered {status}",
    "web.refused": "Refused: {reason}",
    "canary.issued": "Was given {canary_id}",
    "canary.used": "Used {canary_id}, which was given to {issued_to}",
    "incident.opened": "Incident {incident} opened by rule {rule}",
    "incident.updated": "Incident {incident}: {field} is now {new}",
    "action.recommended": "Suggested for incident {incident}: {action}",
    "action.approved": "An analyst approved: {action}",
    "action.rejected": "An analyst rejected: {action}",
    "block.created": "Address blocked until {until}",
    "block.skipped": "Address not blocked: {reason}",
    "block.expired": "Block ended by itself",
    "block.undone": "An analyst ended the block",
    "explanation.requested": "An analyst asked the LLM for an explanation",
    "explanation.created": "Explanation written by {model}",
    "explanation.rejected": "Explanation discarded: {reason}",
    "explanation.failed": "No explanation: {reason}",
}
_AS_CODE = {"tool", "address", "canary_id", "issued_to"}


def sentence(event) -> Markup:
    data = event["data"]
    values = {**data, "tool": event["tool"], "incident": event["incident_id"]}
    values["address"] = str(data.get("path", "?")) + (f"?{data['query']}" if data.get("query") else "")
    values["field"], values["new"] = (str(data.get(key, "?")).replace("_", " ") for key in ("field", "new"))
    values["until"] = clock(str(data.get("expires_at", "")))

    class Gaps(dict):
        def __missing__(self, key):  # an event that was too long keeps only a preview
            value = values.get(key)
            shown = visible("?" if value is None else value)
            return Markup("<code>{}</code>").format(shown) if key in _AS_CODE else shown

    text = Markup(_SENTENCES.get(event["type"], event["type"])).format_map(Gaps())
    count = data.get("count")
    if event["type"] != "tools.listed" and isinstance(count, int) and count > 1:
        text += Markup(" ({} times)").format(count)
    if data.get("from_another_site"):
        text += " (sent by another website)"
    if data.get("rewrite_headers"):
        text += " (with headers that ask for another page or more trust)"
    return text


def tag(event) -> str:
    """The amber label of an event about a decoy or a canary."""
    if event["type"] == "canary.used":
        return "Canary used"
    return "Decoy" if event["is_decoy"] else ""


# --- an incident as steps ---

_STEPS = {
    "tool.call": "It called a tool",
    "tool.result": "It received this text",
    "web.request": "It sent this request",
    "canary.issued": "IGRIS gave out a fake credential",
    "canary.used": "A fake credential was used",
    "token.revoked": "The token was revoked",
    "block.created": "The address was blocked",
    "block.skipped": "The address was not blocked",
    "block.expired": "The block ended",
    "block.undone": "The block was undone",
    "action.approved": "An analyst approved the response",
    "action.rejected": "An analyst dismissed the incident",
    "tool.discovered": "A definition was seen for the first time",
    "tool.changed": "The definition changed",
    "tool.approved": "An analyst approved the definition",
    "tool.rejected": "An analyst rejected the definition",
}
_ALWAYS = set(_STEPS) - {"tool.call", "tool.result", "web.request"}
PRECEDING_SHOWN, STEPS_SHOWN = 3, 30


def story(events: list[dict]) -> tuple[list[dict], int]:
    """The events that tell what happened, as steps, and how many steps were left out of the middle."""
    before = [e for e in events if e["label"] == "preceding content"][-PRECEDING_SHOWN:]
    calls = {e["call_id"] for e in before}
    chosen = [
        e for e in events
        if e["label"] == "trigger" or e in before or e["type"] in _ALWAYS
        or (e["type"] == "tool.call" and e["call_id"] in calls)
        or (e["type"] in ("tool.call", "web.request") and e["is_decoy"])
    ]
    left_out = max(0, len(chosen) - STEPS_SHOWN)
    if left_out:
        half = STEPS_SHOWN // 2
        chosen = chosen[:half] + chosen[-half:]
    return [{"event": e, "title": _title(e), "captured": captured(e)} for e in chosen], left_out


def _title(event) -> str:
    if event["is_decoy"] and event["type"] == "tool.call":
        return "It called a decoy tool"
    if event["is_decoy"] and event["type"] == "web.request":
        return "It visited a decoy page"
    return _STEPS.get(event["type"], "Something else happened")


def captured(event) -> Markup | None:
    """What an agent or visitor sent or received, or an analyst's note."""
    data = event["data"]
    if "preview" in data:
        text = str(data["preview"])
    elif event["type"] == "tool.call":
        text = pretty(data.get("arguments", {}))
    elif event["type"] == "tool.result":
        content = data.get("content")
        if isinstance(content, list) and all(isinstance(c, dict) and isinstance(c.get("text"), str) for c in content):
            text = "\n".join(c["text"] for c in content)
        else:
            text = pretty(content)
        if "structured" in data:
            text += "\n" + pretty(data["structured"])
    elif event["type"] == "web.request":
        text = f"User agent: {data.get('user_agent') or 'none'}"
    else:
        text = str(data.get("note") or "")
    if text and data.get("truncated"):
        text += "\n[shortened when it was saved]"
    return visible(text, lines=True) if text else None


# --- tool definitions ---


def definition_view(definition: dict, earlier: dict | None) -> dict:
    text = pretty(definition)
    return {
        "text": visible(text, lines=True),
        "hidden": sum(is_hidden(c) for c in text if c != "\n"),
        "changes": _changes(earlier, definition) if earlier else [],
    }


def _changes(old: dict, new: dict) -> list[dict]:
    """Each differing part before and after, split into (same start, different middle, same end)."""
    found = []
    for key in sorted(old.keys() | new.keys()):
        before = pretty(old[key]) if key in old else ""
        after = pretty(new[key]) if key in new else ""
        if before == after:
            continue
        start = len(commonprefix([before, after]))
        end = len(commonprefix([before[start:][::-1], after[start:][::-1]]))

        def split(text):
            stop = len(text) - end
            return [visible(part, lines=True) for part in (text[:start], text[start:stop], text[stop:])]

        found.append({"part": visible(key), "before": split(before), "after": split(after)})
    return found
