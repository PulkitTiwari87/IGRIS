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
-- Small ones, so that an incident page never searches the whole table while traffic waits.
CREATE INDEX IF NOT EXISTS events_canary_used ON events (incident_id) WHERE type = 'canary.used';
CREATE INDEX IF NOT EXISTS events_tool ON events (tool, id)
WHERE type IN ('tool.discovered', 'tool.approved', 'tool.rejected', 'tool.changed');
CREATE INDEX IF NOT EXISTS events_explanations ON events (time, incident_id) WHERE type = 'explanation.requested';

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

CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule TEXT NOT NULL CHECK (rule IN ('R1', 'R2', 'R3', 'R4', 'R5', 'R6')),
    confidence TEXT NOT NULL CHECK (confidence IN ('medium', 'high')),
    status TEXT NOT NULL CHECK (status IN ('awaiting_decision', 'contained', 'dismissed')),
    agent_id TEXT,
    source TEXT,
    tool_id INTEGER,
    trigger_event_id INTEGER NOT NULL,
    opened_at TEXT NOT NULL,
    decided_at TEXT,
    explanation TEXT,
    CHECK ((agent_id IS NOT NULL) + (source IS NOT NULL) + (tool_id IS NOT NULL) = 1)
) STRICT;
CREATE UNIQUE INDEX IF NOT EXISTS incidents_agent ON incidents (agent_id) WHERE status = 'awaiting_decision';
CREATE UNIQUE INDEX IF NOT EXISTS incidents_source ON incidents (source) WHERE status = 'awaiting_decision';
CREATE UNIQUE INDEX IF NOT EXISTS incidents_tool ON incidents (tool_id) WHERE status = 'awaiting_decision';
CREATE INDEX IF NOT EXISTS incidents_any_agent ON incidents (agent_id, id);
CREATE TRIGGER IF NOT EXISTS incidents_final BEFORE UPDATE OF status ON incidents WHEN OLD.status != 'awaiting_decision'
BEGIN SELECT RAISE(ABORT, 'a decided incident cannot change'); END;

CREATE TABLE IF NOT EXISTS console_password (id INTEGER PRIMARY KEY CHECK (id = 1), hash TEXT NOT NULL) STRICT;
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
