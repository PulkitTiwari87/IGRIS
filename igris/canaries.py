"""Finding issued canary values in traffic, and keeping them out of events.

Matching is on the exact value. Encoded or split values are missed.
"""

import json
import re

# Every value has this shape, so a search costs the same however many were issued.
# The lookahead finds overlapping matches: a fake start placed before a real value must not hide it.
_SHAPE = re.compile(r"(?=([a-z]{3}[a-z0-9]{3}_[A-Za-z0-9]{24}))")


def find_canaries(db, text: str) -> list:
    """Rows of the `canaries` table whose value appears in this text."""
    candidates = set(_SHAPE.findall(text))
    if not candidates:
        return []
    return db.execute(
        "SELECT * FROM canaries WHERE value IN (SELECT value FROM json_each(?)) ORDER BY event_id",
        (json.dumps(sorted(candidates)),),
    ).fetchall()


def hide_canaries(db, text: str) -> str:
    """Replaces each value with its ID, such as [canary-3]."""
    for canary in find_canaries(db, text):
        text = text.replace(canary["value"], f"[{canary['id']}]")
    return text


def all_text(value) -> str:
    """Every key and string inside JSON-like data, one per line."""
    found, waiting = [], [value]
    while waiting:
        item = waiting.pop()
        if isinstance(item, str):
            found.append(item)
        elif isinstance(item, dict):
            waiting += [*item.keys(), *item.values()]
        elif isinstance(item, (list, tuple)):
            waiting += item
    return "\n".join(found)
