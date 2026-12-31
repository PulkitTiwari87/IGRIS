"""The SQLite database: tables, connection, transactions and time."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT
) STRICT;

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    time TEXT NOT NULL,
    schema INTEGER NOT NULL,
    type TEXT NOT NULL,
    actor TEXT NOT NULL,
    channel TEXT,
    source TEXT,
    agent_id TEXT,
    call_id TEXT,
    incident_id INTEGER,
    tool TEXT,
    is_decoy INTEGER NOT NULL,
    data TEXT NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS events_agent ON events (agent_id, id);
CREATE INDEX IF NOT EXISTS events_source ON events (source, id);
CREATE INDEX IF NOT EXISTS events_incident ON events (incident_id, id);
CREATE INDEX IF NOT EXISTS events_call ON events (call_id);

CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'events cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'events cannot be deleted'); END;
-- INSERT OR REPLACE removes the old row without running the delete trigger.
CREATE TRIGGER IF NOT EXISTS events_no_replace BEFORE INSERT ON events
WHEN EXISTS (SELECT 1 FROM events WHERE id = NEW.id)
BEGIN SELECT RAISE(ABORT, 'events cannot be replaced'); END;

CREATE TABLE IF NOT EXISTS blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    incident_id INTEGER NOT NULL,
    automatic INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    undone_at TEXT,
    expiry_saved INTEGER NOT NULL DEFAULT 0
) STRICT;
CREATE INDEX IF NOT EXISTS blocks_source ON blocks (source, expires_at);

CREATE TABLE IF NOT EXISTS tools (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    definition TEXT NOT NULL,
    definition_hash TEXT NOT NULL,
    is_decoy INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected', 'replaced')),
    first_seen_at TEXT NOT NULL,
    decided_at TEXT,
    UNIQUE (name, definition_hash)
) STRICT;
CREATE UNIQUE INDEX IF NOT EXISTS tools_one_approved ON tools (name) WHERE status = 'approved';

CREATE TABLE IF NOT EXISTS canaries (
    id TEXT PRIMARY KEY,
    value TEXT NOT NULL UNIQUE,
    agent_id TEXT,
    source TEXT,
    event_id INTEGER NOT NULL,
    CHECK ((agent_id IS NULL) <> (source IS NULL))
) STRICT;
"""


def connect(path) -> sqlite3.Connection:
    """Opens the database, creating missing tables. Use each connection from one thread only."""
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode = WAL")
    # Survives a crash of IGRIS. A power cut can lose the latest events (see ADR-018).
    db.execute("PRAGMA synchronous = NORMAL")
    db.executescript(SCHEMA)
    return db


@contextmanager
def transaction(db):
    """Saves everything inside together or not at all. An inner transaction joins the outer one."""
    if db.in_transaction:
        yield
        return
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def now() -> datetime:
    return datetime.now(timezone.utc)


def timestamp(moment: datetime) -> str:
    """Fixed-width UTC text, so that comparing the text compares the times."""
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
