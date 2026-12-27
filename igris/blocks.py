"""Temporary blocks on web source addresses. Every block expires and can be undone."""

import ipaddress
from dataclasses import dataclass
from datetime import timedelta

from igris import store
from igris.events import add_event


def normalise(source: str) -> str:
    """One spelling per address, so that ::ffff:127.0.0.1 cannot dodge a rule about 127.0.0.1."""
    address = ipaddress.ip_address(source)
    return str(getattr(address, "ipv4_mapped", None) or address)


@dataclass(frozen=True)
class BlockLimits:
    """Settings chosen by the operator. The maximums come from SR-29."""

    minutes: int = 15
    max_automatic: int = 5
    never_block: frozenset[str] = frozenset()

    def __post_init__(self):
        if not 1 <= self.minutes <= 15:
            raise ValueError("blocks must last between 1 and 15 minutes")
        if not 0 <= self.max_automatic <= 5:
            raise ValueError("at most five automatic blocks may be active")
        object.__setattr__(self, "never_block", frozenset(map(normalise, self.never_block)))


_ACTIVE = "undone_at IS NULL AND expires_at > ?"


def active_block(db, source: str) -> int | None:
    """The ID of the block now in force for this address, if any."""
    row = db.execute(
        f"SELECT id FROM blocks WHERE source = ? AND {_ACTIVE} LIMIT 1",
        (normalise(source), store.timestamp(store.now())),
    ).fetchone()
    return row["id"] if row else None


def create_block(db, source: str, incident_id: int, *, automatic: bool, limits: BlockLimits) -> int | None:
    """Blocks an address and returns the block's ID, or records why not and returns None.

    If the address is already blocked, that block is renewed for the full time.
    """
    source = normalise(source)
    about = {"channel": "web", "source": source, "incident_id": incident_id}
    with store.transaction(db):
        # Read the time after getting the write lock, so that waiting cannot make it stale.
        created = store.now()
        start, end = store.timestamp(created), store.timestamp(created + timedelta(minutes=limits.minutes))
        if source in limits.never_block:
            # Recorded as the rule's doing even for an analyst: the never-block list refused it.
            add_event(db, "block.skipped", "rule", **about, data={"reason": "never-block list"})
            return None
        actor = "rule" if automatic else "analyst"
        if existing := active_block(db, source):
            db.execute("UPDATE blocks SET expires_at = ? WHERE id = ?", (end, existing))
            add_event(
                db, "block.created", actor, **about, data={"block_id": existing, "expires_at": end, "renewed": True}
            )
            return existing
        if automatic:
            active = db.execute(f"SELECT count(*) FROM blocks WHERE automatic = 1 AND {_ACTIVE}", (start,)).fetchone()[0]
            if active >= limits.max_automatic:
                add_event(db, "block.skipped", "rule", **about, data={"reason": "cap reached"})
                return None
        block_id = db.execute(
            "INSERT INTO blocks (source, incident_id, automatic, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
            (source, incident_id, int(automatic), start, end),
        ).lastrowid
        add_event(db, "block.created", actor, **about, data={"block_id": block_id, "expires_at": end})
    return block_id


def undo_block(db, block_id: int, note: str = "") -> bool:
    """Ends an active block now. Returns False if it had already ended."""
    with store.transaction(db):
        current = store.timestamp(store.now())
        block = db.execute(f"SELECT * FROM blocks WHERE id = ? AND {_ACTIVE}", (block_id, current)).fetchone()
        if block is None:
            return False
        db.execute("UPDATE blocks SET undone_at = ? WHERE id = ?", (current, block_id))
        add_event(
            db, "block.undone", "analyst", channel="web", source=block["source"], incident_id=block["incident_id"],
            data={"block_id": block_id, "note": note},
        )
    return True


def record_expired_blocks(db) -> int:
    """Adds the missing block.expired events. Blocks end on time even if this runs late."""
    with store.transaction(db):
        ended = db.execute(
            "SELECT * FROM blocks WHERE undone_at IS NULL AND expiry_saved = 0 AND expires_at <= ?",
            (store.timestamp(store.now()),),
        ).fetchall()
        for block in ended:
            db.execute("UPDATE blocks SET expiry_saved = 1 WHERE id = ?", (block["id"],))
            add_event(
                db, "block.expired", "system", channel="web", source=block["source"],
                incident_id=block["incident_id"], data={"block_id": block["id"]},
            )
    return len(ended)
