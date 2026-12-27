"""M1: event storage, agent tokens and temporary web blocks."""

import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from igris import store
from igris.blocks import BlockLimits, active_block, create_block, record_expired_blocks, undo_block
from igris.events import MAX_DATA, add_event
from igris.redact import clean
from igris.tokens import AccessDenied, check_token, issue_token, revoke_token

HOUR = timedelta(hours=1)
LIMITS = BlockLimits(never_block=frozenset({"127.0.0.9"}))


@pytest.fixture
def path(tmp_path):
    return tmp_path / "igris.db"


@pytest.fixture
def db(path):
    connection = store.connect(path)
    yield connection
    connection.close()


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        time = datetime(2027, 1, 15, 10, 30, tzinfo=timezone.utc)

        def forward(self, **amount):
            self.time += timedelta(**amount)

    clock = Clock()
    monkeypatch.setattr(store, "now", lambda: clock.time)
    return clock


def events(db, type=None):
    rows = db.execute("SELECT * FROM events ORDER BY id").fetchall()
    return [{**r, "data": json.loads(r["data"])} for r in map(dict, rows) if type in (None, r["type"])]


def break_event_saving(db):
    db.execute("CREATE TRIGGER broken BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT, 'disk full'); END")


# --- events ---


def test_events_from_both_channels_are_saved_in_order(db, clock):
    add_event(db, "tool.call", "agent", channel="mcp", agent_id="a", call_id="c-1", tool="read", data={"arguments": {}})
    add_event(db, "web.request", "visitor", channel="web", source="127.0.0.2", data={"path": "/ünï"}, is_decoy=True)
    first, second = events(db)
    assert first["id"] < second["id"]
    assert (first["channel"], first["tool"], first["is_decoy"]) == ("mcp", "read", 0)
    assert (second["channel"], second["source"], second["is_decoy"]) == ("web", "127.0.0.2", 1)
    assert second["data"] == {"path": "/ünï"}
    assert (second["time"], second["schema"]) == ("2027-01-15T10:30:00.000Z", 1)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE events SET actor = 'agent'",
        "DELETE FROM events",
        "INSERT OR REPLACE INTO events SELECT id, time, schema, type, 'agent', channel, source, agent_id, call_id,"
        " incident_id, tool, is_decoy, '{}' FROM events",
        "INSERT INTO events SELECT * FROM events WHERE true ON CONFLICT (id) DO UPDATE SET actor = 'agent'",
    ],
)
def test_stored_events_cannot_be_changed_or_deleted(db, sql):
    add_event(db, "analyst.login", "analyst")
    before = events(db)
    with pytest.raises(sqlite3.IntegrityError, match="events cannot be"):
        db.execute(sql)
    assert events(db) == before


def test_only_known_events_and_actors_are_accepted(db):
    for type, actor in [("made.up", "system"), ("action.approved", "llm"), ("action.approved", "rule"), ("block.undone", "rule")]:
        with pytest.raises(ValueError):
            add_event(db, type, actor)
    with pytest.raises(ValueError):
        add_event(db, "tool.call", "agent", channel="smtp")
    assert events(db) == []


@pytest.mark.parametrize(
    "secret, text",
    [
        ("hunter2", "password=hunter2&next=1"),
        ("hunter2", '{"db_password": "hunter2"}'),
        ("abc.def-123", "Authorization: Bearer abc.def-123"),
        ("AKIAABCDEFGHIJKLMNOP", "key AKIAABCDEFGHIJKLMNOP here"),
        ("ghp_abcdefghijklmnopqrstuv", "use ghp_abcdefghijklmnopqrstuv"),
        ("s3cr3t", "postgres://user:s3cr3t@localhost/db"),
        ("MIIabc", "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----"),
        ("MIIabc", "-----BEGIN PRIVATE KEY-----\nMIIabc and no end"),
        ("battery", '{"db_password": "correct horse battery"}'),
        ("battery", '{"db_password": "correct \\"horse\\" battery", "n": 1}'),
        ("battery", '{\\"token\\": \\"correct horse battery\\", \\"n\\": 1}'),
        ("battery", "secret='horse battery'"),
        ("battery", 'password="never closed battery'),
        ("dXNlcjpwYXNz", "Authorization: Basic dXNlcjpwYXNz"),
        ("theme-dark", "Cookie: sid=abc; other=theme-dark"),
    ],
)
def test_known_secrets_are_not_stored(db, secret, text):
    add_event(db, "tool.call", "agent", tool=f"t {text}", data={"arguments": {"deep": [{"note": text}], text: 1}})
    assert secret not in "".join(map(str, db.execute("SELECT * FROM events").fetchone()))


def test_values_under_secret_names_are_not_stored(db):
    add_event(db, "tool.call", "agent", data={"arguments": {"apiKey": "zzz1", "Cookie": ["zzz2"], "name": "ok"}})
    assert events(db)[0]["data"]["arguments"] == {"apiKey": "[redacted]", "Cookie": "[redacted]", "name": "ok"}


def test_redaction_keeps_the_surrounding_evidence():
    text, cut = clean('{"password": "a b", "path": "/admin"} then \\"token\\": \\"c d\\", \\"user\\": \\"eve\\"')
    assert "/admin" in text and "eve" in text and not cut
    assert clean("Basic understanding of cookies, tokens and passwords")[0] == (
        "Basic understanding of cookies, tokens and passwords"
    )


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("-inf"), 10**5000, "\ud800", {"\ud800": 1}],
    ids=["nan", "infinity", "huge number", "half character", "half character as a name"],
)
def test_strange_values_cannot_stop_an_event_being_saved(db, value):
    add_event(db, "tool.call", "agent", tool="\ud800", data={"arguments": [value, "kept"]})
    assert events(db)[0]["data"]["arguments"][1] == "kept"


def test_a_secret_across_the_cut_is_still_removed():
    text, cut = clean("x" * 3_990 + " password=hunter2hunter2")
    assert cut and "hunter" not in text


def test_a_secret_split_by_the_first_cut_is_removed():
    # Many secrets shrink the text, so the end of the scanned part becomes the end of the stored part.
    text, cut = clean("password=" + "x" * 63_880 + " http://user:hunter2hunter2" + "z" * 200 + "@host")
    assert cut and "hunter" not in text


def test_large_and_deep_data_is_cut_and_marked(db):
    deep = "end"
    for _ in range(500):
        deep = [deep]
    for value in ("x" * 50_000, ["y" * 4_000] * 90, list(range(5_000)), deep):
        add_event(db, "tool.result", "system", data={"content": value})
    for row in db.execute("SELECT data FROM events"):
        assert len(row["data"]) <= MAX_DATA + 100
        assert json.loads(row["data"])["truncated"] is True


def test_hostile_text_does_not_make_redaction_slow():
    start = time.perf_counter()
    for text in ("a" * 1_000_000, "token" * 200_000, "-----BEGIN PRIVATE KEY-----" * 40_000, "://a:" * 200_000, "eyJ" * 300_000,
                 'token="' * 150_000, 'token=\\"' * 150_000, "token='\\" * 150_000, "cookie: " * 150_000, "authorization: " * 80_000):
        clean(text)
    assert time.perf_counter() - start < 5


# --- tokens ---


def test_a_valid_token_identifies_its_agent(db):
    first, second = issue_token(db, "agent-1", HOUR), issue_token(db, "agent-2", HOUR)
    assert first != second
    assert (check_token(db, first), check_token(db, second)) == ("agent-1", "agent-2")
    assert [e["agent_id"] for e in events(db, "token.issued")] == ["agent-1", "agent-2"]


def test_only_a_hash_of_the_token_is_stored(db, path):
    token = issue_token(db, "agent-1", HOUR)
    files = b"".join(p.read_bytes() for p in path.parent.iterdir() if not p.name.endswith("-shm"))
    assert b"agent-1" in files  # proves the search looks in the right place
    assert token.encode() not in files
    stored = db.execute("SELECT token_hash FROM agents").fetchone()[0]
    with pytest.raises(AccessDenied):
        check_token(db, stored)


def test_bad_tokens_are_refused(db, clock):
    expired = issue_token(db, "expired", HOUR)
    clock.forward(minutes=59, seconds=59)
    assert check_token(db, expired) == "expired"
    clock.forward(seconds=1)
    revoked = issue_token(db, "revoked", HOUR)
    revoke_token(db, "revoked", "analyst", "test")
    cases = [(None, "missing"), ("", "missing"), ("igris_invented", "unknown"), (expired, "expired"), (revoked, "revoked")]
    agents = [None, None, None, "expired", "revoked"]
    for (token, reason), agent_id in zip(cases, agents, strict=True):
        with pytest.raises(AccessDenied) as denied:
            check_token(db, token)
        assert (denied.value.reason, denied.value.agent_id) == (reason, agent_id)


def test_revocation_is_final_and_recorded_once(db):
    token = issue_token(db, "agent-1", HOUR)
    assert revoke_token(db, "agent-1", "rule", "canary used") is True
    assert revoke_token(db, "agent-1", "analyst", "again") is False
    with pytest.raises(ValueError):
        issue_token(db, "agent-1", HOUR)
    with pytest.raises(AccessDenied):
        check_token(db, token)
    assert [e["actor"] for e in events(db, "token.revoked")] == ["rule"]
    with pytest.raises(ValueError):
        revoke_token(db, "nobody", "analyst", "typo")


def test_invalid_agents_are_refused(db):
    for agent_id, lifetime in [("", HOUR), ("Agent 1", HOUR), ("a\n", HOUR), ("a", timedelta(0))]:
        with pytest.raises(ValueError):
            issue_token(db, agent_id, lifetime)
    assert events(db) == []


# --- blocks ---


def block(db, source, automatic=True, limits=LIMITS):
    return create_block(db, source, 7, automatic=automatic, limits=limits)


def test_a_block_covers_one_address_and_expires(db, clock):
    block_id = block(db, "127.0.0.2")
    assert active_block(db, "127.0.0.2") == block_id
    assert active_block(db, "127.0.0.3") is None
    clock.forward(minutes=14, seconds=59)
    assert active_block(db, "127.0.0.2") == block_id
    assert record_expired_blocks(db) == 0
    clock.forward(seconds=1)
    assert active_block(db, "127.0.0.2") is None
    assert (record_expired_blocks(db), record_expired_blocks(db)) == (1, 0)
    assert [(e["type"], e["actor"], e["incident_id"]) for e in events(db)] == [
        ("block.created", "rule", 7), ("block.expired", "system", 7),
    ]


def test_an_undone_block_ends_at_once(db, clock):
    block_id = block(db, "127.0.0.2")
    assert undo_block(db, block_id, "wrong person") is True
    assert active_block(db, "127.0.0.2") is None
    assert undo_block(db, block_id) is False
    clock.forward(hours=1)
    assert record_expired_blocks(db) == 0
    assert events(db, "block.undone")[0]["data"] == {"block_id": block_id, "note": "wrong person"}
    expired = block(db, "127.0.0.3")
    clock.forward(minutes=15)
    assert undo_block(db, expired) is False


def test_a_new_reason_renews_an_active_block(db, clock):
    block_id = block(db, "127.0.0.2")
    clock.forward(minutes=14)
    assert create_block(db, "127.0.0.2", 8, automatic=True, limits=LIMITS) == block_id
    clock.forward(minutes=14)
    assert active_block(db, "127.0.0.2") == block_id
    clock.forward(minutes=1)
    assert active_block(db, "127.0.0.2") is None
    first, second = events(db, "block.created")
    assert (first["incident_id"], second["incident_id"]) == (7, 8)
    assert second["data"]["renewed"] is True and second["data"]["expires_at"] > first["data"]["expires_at"]


def test_the_cap_limits_automatic_blocks_only(db, clock):
    first, *_ = [block(db, f"127.0.1.{n}") for n in range(5)]
    assert block(db, "127.0.1.0") == first  # already blocked: renewed, not counted twice
    assert block(db, "127.0.1.5") is None
    assert events(db, "block.skipped")[0]["data"] == {"reason": "cap reached"}
    assert block(db, "127.0.1.6", automatic=False)  # an analyst may still block
    undo_block(db, first)
    assert block(db, "127.0.1.5")
    clock.forward(minutes=15)
    assert all(block(db, f"127.0.2.{n}") for n in range(5))


def test_the_never_block_list_holds_for_everyone(db):
    for source in ("127.0.0.9", "::ffff:127.0.0.9"):
        for automatic in (True, False):
            assert block(db, source, automatic) is None
        assert active_block(db, source) is None
    assert {e["data"]["reason"] for e in events(db, "block.skipped")} == {"never-block list"}


def test_another_spelling_of_an_address_is_still_blocked(db):
    block(db, "::ffff:127.0.0.2")
    assert active_block(db, "127.0.0.2")
    with pytest.raises(ValueError):
        block(db, "not an address")


def test_limits_cannot_be_set_beyond_the_policy():
    for bad in ({"minutes": 16}, {"minutes": 0}, {"max_automatic": 6}, {"max_automatic": -1}):
        with pytest.raises(ValueError):
            BlockLimits(**bad)


def test_the_cap_holds_when_blocks_arrive_together(db, path):
    def attempt(n):
        connection = store.connect(path)
        try:
            return block(connection, f"127.0.1.{n}")
        finally:
            connection.close()

    with ThreadPoolExecutor(12) as pool:
        made = list(pool.map(attempt, range(12)))
    assert sum(b is not None for b in made) == 5
    assert len(events(db, "block.skipped")) == 7


# --- saved together or not at all ---


def test_nothing_changes_when_its_event_cannot_be_saved(db, clock):
    token = issue_token(db, "agent-1", HOUR)
    block_id = block(db, "127.0.0.2")
    break_event_saving(db)
    for action in (
        lambda: revoke_token(db, "agent-1", "analyst", "x"),
        lambda: issue_token(db, "agent-2", HOUR),
        lambda: block(db, "127.0.0.3"),
        lambda: undo_block(db, block_id),
    ):
        with pytest.raises(sqlite3.IntegrityError, match="disk full"):
            action()
    assert check_token(db, token) == "agent-1"
    assert db.execute("SELECT count(*) FROM agents").fetchone()[0] == 1
    assert active_block(db, "127.0.0.2") == block_id
    assert active_block(db, "127.0.0.3") is None


def test_an_outer_transaction_undoes_everything_inside(db):
    issue_token(db, "agent-1", HOUR)
    with pytest.raises(RuntimeError):
        with store.transaction(db):
            revoke_token(db, "agent-1", "rule", "canary used")
            block(db, "127.0.0.2")
            raise RuntimeError
    assert active_block(db, "127.0.0.2") is None
    assert [e["type"] for e in events(db)] == ["token.issued"]


def test_data_survives_a_restart(db, path):
    token = issue_token(db, "agent-1", HOUR)
    block_id = block(db, "127.0.0.2")
    db.close()
    again = store.connect(path)
    assert check_token(again, token) == "agent-1"
    assert active_block(again, "127.0.0.2") == block_id
    assert len(events(again)) == 2
    again.close()
