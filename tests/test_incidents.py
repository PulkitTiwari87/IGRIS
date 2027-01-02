"""M4: rules, incidents and responses, over real local HTTP connections."""

import asyncio
import json
import re
import sqlite3
import sys
import threading
import time
from datetime import timedelta
from types import SimpleNamespace

import httpx2
import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from igris import store
from igris.__main__ import main
from igris.blocks import BlockLimits, active_block, create_block, undo_block
from igris.decoys import ADMIN, API, CONFIG
from igris.incidents import (
    DecisionRefused, canary_used_by_agent, canary_used_by_visitor, decide_incident, related_incidents, rules_met,
    timeline, web_pattern,
)
from igris.patterns import BURST, FAILURES, GUESSES, LOOKUPS, STAFF_PAGE, PatternLimits, Patterns, sensitive
from igris.tokens import AccessDenied, check_token, issue_token
from igris.tools import decide_tool, definition_hash
from test_decoys import VALUE, canary_from_tool, canary_from_web, decoy_tool, path_of
from test_traffic import anyio_backend, raw_request, start, text, w  # noqa: F401 (fixtures)

pytestmark = pytest.mark.anyio
LIMITS = BlockLimits()


def incidents(w):
    return [dict(row) for row in w.db.execute("SELECT * FROM incidents ORDER BY id")]


def short(w):
    return [(i["rule"], i["confidence"], i["status"], i["agent_id"] or i["source"]) for i in incidents(w)]


def recommended(w):
    return [(e["incident_id"], e["data"]["action"]) for e in w.events("action.recommended")]


def triggers(w):
    return [e["data"]["rule"] for e in w.events("incident.opened", "incident.updated") if "rule" in e["data"]]


def is_revoked(w, token):
    try:
        check_token(w.db, token)
        return False
    except AccessDenied as denied:
        return denied.reason == "revoked"


# --- internal side ---


async def test_a_decoy_call_only_recommends(w):
    w.approve("read_document")
    async with w.agent(w.token) as agent:
        await agent.list_tools()
        assert incidents(w) == []  # listing decoys is normal
        for _ in range(3):
            await agent.call_tool(decoy_tool(w))
        assert short(w) == [("R1", "medium", "awaiting_decision", "agent-1")]
        assert triggers(w) == ["R1"]  # repeats add nothing
        await agent.call_tool(decoy_tool(w, signs_in=True))
        assert triggers(w) == ["R1", "R1"] and len(incidents(w)) == 1
        assert not (await agent.call_tool("read_document", {"name": "handbook.txt"})).is_error
    assert recommended(w) == [(1, "revoke token")]
    assert not is_revoked(w, w.token) and w.events("token.revoked") == []
    call = w.events("tool.call")[0]
    assert incidents(w)[0]["trigger_event_id"] == w.events("incident.opened")[0]["data"]["trigger_event"] == call["id"]


async def test_using_a_canary_revokes_the_token(w, caplog):
    w.approve("read_document")
    async with w.agent(w.token) as agent:
        value = await canary_from_tool(w, agent)
        assert short(w) == [("R1", "medium", "awaiting_decision", "agent-1")]
        assert text(await agent.call_tool("read_document", {"name": value})) == "Tool unavailable"
    assert short(w) == [("R1", "high", "contained", "agent-1")]  # the same incident
    async with httpx2.AsyncClient(headers={"authorization": f"Bearer {w.token}"}, trust_env=False) as http:
        assert (await http.post(w.proxy_url, json={})).status_code == 401
    assert rules_met(w.db, 1) == ["R1", "R2"]
    assert [r.message for r in caplog.records if r.name == "igris"] == [
        "incident 1 opened: a decoy tool was called", "incident 1: contained automatically",
    ]
    revoked, used, refused = (w.events(t)[0] for t in ("token.revoked", "canary.used", "tool.refused"))
    assert (revoked["actor"], revoked["agent_id"], revoked["data"]) == ("rule", "agent-1", {"reason": "canary used"})
    assert revoked["incident_id"] == used["incident_id"] == refused["incident_id"] == 1
    changes = [(e["data"]["field"], e["data"]["new"]) for e in w.events("incident.updated")]
    assert changes == [("trigger_event", w.events("tool.call")[-1]["id"]), ("confidence", "high"), ("status", "contained")]


async def test_only_the_agent_that_used_the_canary_is_revoked(w):
    other = issue_token(w.db, "agent-2", timedelta(hours=1))
    async with w.agent(w.token) as one, w.agent(other) as two:
        await two.call_tool("read_document", {"name": await canary_from_tool(w, one)})
    assert (is_revoked(w, w.token), is_revoked(w, other)) == (False, True)
    assert short(w) == [
        ("R1", "medium", "awaiting_decision", "agent-1"), ("R2", "high", "contained", "agent-2")
    ]


async def test_a_call_already_under_way_is_stopped_after_a_revocation(w):
    w.approve("read_document")
    async with w.agent(w.token) as agent:
        value = await canary_from_tool(w, agent)
        ask, waiting, go = w.proxy.refresh_tools, asyncio.Event(), asyncio.Event()

        async def slowly(*session):
            waiting.set()
            await go.wait()
            return await ask(*session)

        w.proxy.refresh_tools = slowly
        calls = [
            asyncio.create_task(agent.call_tool("read_document", {"name": "handbook.txt"})),
            asyncio.create_task(agent.call_tool(decoy_tool(w, gives_canary=True))),
        ]
        await waiting.wait()
        while len(w.events("tool.call")) < 3:
            await asyncio.sleep(0.005)
        await agent.call_tool("read_document", {"name": value})
        go.set()
        assert [text(r) for r in await asyncio.gather(*calls)] == ["Tool unavailable"] * 2
    assert w.mcp.calls == [] and len(w.events("canary.issued")) == 1
    assert len(incidents(w)) == 1
    reasons = [e["data"]["reason"] for e in w.events("tool.refused")]
    assert reasons == ["canary found"] + ["token no longer valid"] * 2 and len(w.events("tool.result")) == 1


async def test_parallel_canary_uses_make_one_incident(w):
    async with w.agent(w.token) as agent:
        value = await canary_from_tool(w, agent)
        await asyncio.gather(
            *(agent.call_tool("read_document", {"name": value}) for _ in range(10)), return_exceptions=True
        )
    assert short(w) == [("R1", "high", "contained", "agent-1")] and len(w.events("token.revoked")) == 1


def test_activity_during_a_response_belongs_to_the_same_incident(tmp_path):
    """Requests can pass the first check just before the token is revoked or the address blocked."""
    db = store.connect(tmp_path / "t.db")
    issue_token(db, "agent-1", timedelta(hours=1))
    for trigger in (1, 2):
        assert canary_used_by_agent(db, "agent-1", trigger, []) == 1
        assert canary_used_by_visitor(db, "127.0.0.2", trigger, [], LIMITS) == 2
    web_pattern(db, "127.0.0.2", 3, "R6", BURST)
    undo_block(db, 1)
    assert canary_used_by_visitor(db, "127.0.0.2", 4, [], LIMITS) == 3
    assert db.execute("SELECT count(*) FROM incidents").fetchone()[0] == 3
    db.close()


async def test_a_changed_tool_opens_an_incident_that_the_tool_decision_closes(w):
    w.approve("read_document")
    tool = w.mcp.tools[1]
    original = tool["description"]
    async with w.agent(w.token) as agent:
        tool["description"] = "Changed once."
        assert text(await agent.call_tool("read_document", {"name": "handbook.txt"})) == "Tool unavailable"
        await agent.list_tools()
        assert [(i["rule"], i["confidence"], i["status"]) for i in incidents(w)] == [("R3", "high", "awaiting_decision")]
        assert recommended(w) == [(1, "review tool")] and not is_revoked(w, w.token)
        for approve in (True, False):
            with pytest.raises(DecisionRefused, match="tool instead"):
                decide_incident(w.db, 1, approve=approve, note="x", limits=LIMITS)
        w.approve("read_document")
        assert incidents(w)[0]["status"] == "dismissed"

        tool["description"] = "Changed twice."
        await agent.list_tools()
        decide_tool(w.db, definition_hash(tool), approve=False)
        assert [i["status"] for i in incidents(w)] == ["dismissed", "contained"]

        tool["description"] = original  # was replaced, so it needs approval again
        await agent.list_tools()
        w.approve("read_document")
        tool["description"] = "Changed twice."  # already rejected: nothing is left to decide
        await agent.list_tools()
        assert text(await agent.call_tool("read_document", {"name": "handbook.txt"})) == "Tool unavailable"
    assert [i["status"] for i in incidents(w)] == ["dismissed", "contained", "contained"]
    assert w.mcp.calls == []
    assert {"tool.changed", "tool.discovered", "tool.approved"} <= {e["type"] for e in timeline(w.db, 1)}


async def test_an_analyst_decides_about_an_agent(w):
    async with w.agent(w.token) as agent:
        await agent.call_tool(decoy_tool(w))
        with pytest.raises(DecisionRefused, match="note"):
            decide_incident(w.db, 1, approve=False, note=" ", limits=LIMITS)
        decide_incident(w.db, 1, approve=False, note="a test", limits=LIMITS)
        assert not is_revoked(w, w.token)
        await agent.call_tool(decoy_tool(w))  # later activity opens a new incident
        decide_incident(w.db, 2, approve=True, limits=LIMITS)
    assert is_revoked(w, w.token)
    assert [i["status"] for i in incidents(w)] == ["dismissed", "contained"]
    rejected, approved = w.events("action.rejected", "action.approved")
    assert rejected["data"] == {"action": "revoke token", "note": "a test"} and approved["incident_id"] == 2
    assert w.events("token.revoked")[0]["actor"] == "analyst"


# --- foreign side ---


@pytest.mark.parametrize("kind", [CONFIG, API])
async def test_one_decoy_page_with_a_secret_recommends_a_block(w, kind):
    async with w.visitor("127.0.0.2") as visitor:
        for path in [path for path, k in w.guard.decoys.items() if k == kind] * 2:
            assert (await visitor.get(path)).status_code == 200  # a person decides
        assert (await visitor.get("/")).status_code == 200
    assert short(w) == [("R4", "medium", "awaiting_decision", "127.0.0.2")]
    assert recommended(w) == [(1, "block address")] and triggers(w) == ["R4"] and w.events("block.created") == []


async def test_looking_for_the_staff_page_is_only_recorded(w):
    async with w.visitor("127.0.0.2") as visitor:
        for path in [path for path, k in w.guard.decoys.items() if k == ADMIN] * 2 + ["/wp-admin", "/dashboard", "/manager"]:
            await visitor.get(path)
        assert len([e for e in w.events("web.request") if e["is_decoy"]]) == 4 and incidents(w) == []


async def test_one_decoy_spelled_differently_stays_one(w):
    path = path_of(w, CONFIG)
    async with w.visitor("127.0.0.2") as visitor:
        for again in (path, path + "?x=1", f"/%{ord(path[1]):02X}{path[2:]}"):
            assert (await visitor.get(again, headers={"sec-fetch-site": "cross-site"})).status_code == 200
        assert len([e for e in w.events("web.request") if e["is_decoy"]]) == 3 and incidents(w) == []
        for path in ("/openapi.yaml", "/openapi.yml", "/swagger.yaml"):  # a developer looking for the API's description
            await visitor.get(path)
    assert incidents(w) == []


async def test_guessing_three_sensitive_addresses_recommends_a_block(w):
    async with w.visitor("127.0.0.2") as visitor, w.visitor("127.0.0.3") as other:
        for path in ("/.git/config", "/.GIT//config/?x=1", "/%2Egit/config", "/admin.php", "/wp-admin", "/products/99999"):
            assert (await visitor.get(path)).status_code == 404
        await other.get("/backup.zip")  # somebody else's guess does not count
        assert incidents(w) == []
        assert (await visitor.get("/backup.zip")).status_code == 404
        assert (await visitor.get("/")).status_code == 200  # a person decides
    assert short(w) == [("R4", "medium", "awaiting_decision", "127.0.0.2")]
    assert w.events("incident.opened")[0]["data"]["pattern"] == GUESSES
    assert recommended(w) == [(1, "block address")] and w.events("block.created") == []


async def test_a_decoy_admin_page_counts_as_one_of_the_guesses(w):
    async with w.visitor("127.0.0.2") as visitor:
        for path in (path_of(w, ADMIN), "/backup.zip"):
            await visitor.get(path)
        assert incidents(w) == []
        await visitor.get("/.git/config")
    assert short(w) == [("R4", "medium", "awaiting_decision", "127.0.0.2")]


async def test_sensitive_addresses_that_exist_or_are_protected_do_not_count(w):
    async def page(request):
        return PlainTextResponse("ours", status_code=int(request.query_params["status"]))

    w.app._app = Starlette(routes=[Route("/{anything:path}", page)])
    async with w.visitor("127.0.0.2") as visitor:
        for status in (200, 401, 403, 500):
            for path in ("/.git/config", "/backup.zip", "/secrets", "/phpinfo.php"):
                assert (await visitor.get(f"{path}?status={status}")).status_code == status
    assert incidents(w) == []


async def test_using_a_canary_blocks_the_address_for_a_while(w):
    async with w.visitor("127.0.0.2") as visitor, w.visitor("127.0.0.3") as other:
        value = await canary_from_web(visitor, w)
        assert (await visitor.post("/login", data={"password": value})).status_code == 401
        assert (await visitor.get("/")).status_code == 403
        assert (await other.get("/")).status_code == 200
        assert short(w) == [("R4", "high", "contained", "127.0.0.2")] and triggers(w) == ["R4", "R5"]
        block = w.db.execute("SELECT * FROM blocks").fetchone()
        minutes = (store.datetime.fromisoformat(block["expires_at"]) - store.datetime.fromisoformat(block["created_at"]))
        assert (block["automatic"], block["incident_id"], minutes) == (1, 1, timedelta(minutes=15))
        w.db.execute("UPDATE blocks SET expires_at = ?", (store.timestamp(store.now()),))
        assert (await visitor.get("/")).status_code == 200
        await visitor.post("/login", data={"password": value})  # after the block: a new incident and a new block
        assert undo_block(w.db, 2, "shared address")
        assert (await visitor.get("/")).status_code == 200
    assert [i["status"] for i in incidents(w)] == ["contained", "contained"]
    created, used = w.events("block.created")[0], w.events("canary.used")[0]
    assert created["actor"] == "rule" and created["incident_id"] == used["incident_id"] == 1


async def test_two_decoys_then_a_canary_is_one_incident(w):
    async with w.visitor("127.0.0.2") as visitor:
        value = await canary_from_web(visitor, w)
        await visitor.post(path_of(w, ADMIN), data={"password": value})
    assert short(w) == [("R4", "high", "contained", "127.0.0.2")] and triggers(w) == ["R4", "R5"]


async def test_no_block_when_another_website_may_be_the_cause(w):
    async with w.visitor("127.0.0.2") as visitor:
        evil = {"origin": "http://evil.example"}
        value = VALUE.search((await visitor.get(path_of(w, CONFIG), headers=evil)).text)[0]
        await visitor.post("/login", data={"password": value}, headers=evil)
        await visitor.get("/", headers={**evil, "authorization": f"Bearer {value}"})
        await visitor.get(f"/?key={value}")
        assert incidents(w) == [] and w.events("block.created") == []
        # So far one decoy was loaded from another website. A second one counts, because anyone can send this header.
        await visitor.get(path_of(w, API), headers={"sec-fetch-site": "cross-site"})
        assert (await visitor.get("/")).status_code == 200
    assert short(w) == [("R4", "medium", "awaiting_decision", "127.0.0.2")]
    marked = [e["data"].get("from_another_site") for e in w.events("web.request")]
    assert marked == [True, True, True, None, True, None]


async def test_the_never_block_list_is_respected_even_after_approval(tmp_path):
    limits = BlockLimits(never_block=frozenset({"127.0.0.2"}))
    async with start(tmp_path, block_limits=limits) as w, w.visitor("127.0.0.2") as visitor:
        value = await canary_from_web(visitor, w)
        for _ in range(2):
            assert (await visitor.post("/login", data={"password": value})).status_code == 401
        assert (await visitor.get("/")).status_code == 200
        assert short(w) == [("R4", "high", "awaiting_decision", "127.0.0.2")]
        assert recommended(w) == [(1, "block address")] and triggers(w) == ["R4", "R5"]
        with pytest.raises(DecisionRefused, match="never-block"):
            decide_incident(w.db, 1, approve=True, limits=limits)
        assert incidents(w)[0]["status"] == "awaiting_decision" and w.events("action.approved") == []
        assert len(w.events("block.skipped")) == 3
        decide_incident(w.db, 1, approve=False, note="our own scanner", limits=limits)
        assert incidents(w)[0]["status"] == "dismissed"


async def test_past_the_cap_a_person_decides(tmp_path):
    async with start(tmp_path, block_limits=BlockLimits(max_automatic=2)) as w:
        async with w.visitor("127.0.0.9") as visitor:
            value = await canary_from_web(visitor, w)

        async def use(number):
            async with w.visitor(f"127.0.0.{number}") as visitor:
                await visitor.post("/login", data={"password": value})

        await asyncio.gather(*(use(n) for n in (2, 3, 4)))  # at the same time, with room for only two
        receiver, *users = incidents(w)
        assert (receiver["source"], receiver["status"], receiver["rule"]) == ("127.0.0.9", "awaiting_decision", "R4")
        assert sorted(i["status"] for i in users) == ["awaiting_decision", "contained", "contained"]
        waiting = next(i for i in users if i["status"] == "awaiting_decision")
        assert active_block(w.db, waiting["source"]) is None
        assert recommended(w) == [(receiver["id"], "block address"), (waiting["id"], "block address")]
        decide_incident(w.db, waiting["id"], approve=True, limits=w.settings.block_limits)
        assert active_block(w.db, waiting["source"])
        assert active_block(w.db, "127.0.0.9") is None  # received the canary, but did not use it


async def test_requests_already_under_way_are_stopped_by_a_block(w):
    async with w.visitor("127.0.0.2") as visitor:
        forward = w.guard._forward

        async def blocked_meanwhile(*args):
            reply = await forward(*args)
            create_block(w.db, "127.0.0.2", 1, automatic=False, limits=LIMITS)
            return reply

        w.guard._forward = blocked_meanwhile
        assert (await visitor.get("/")).status_code == 403
        w.guard._forward = forward
        undo_block(w.db, 1)
        w.app.requests.clear()

        async def slow_body():
            count = w.guard.patterns._visitors["127.0.0.2"].requests
            before = count[1]
            yield b"a=1"
            async with asyncio.timeout(5):
                while count[1] == before:  # until the guard has let the request in and is reading it
                    await asyncio.sleep(0.005)
            create_block(w.db, "127.0.0.2", 1, automatic=False, limits=LIMITS)
            yield b"&b=2"

        assert (await visitor.post("/login", content=slow_body())).status_code == 403
    assert w.app.requests == []


@pytest.mark.parametrize("paths, pattern", [
    (["/"] * 10, BURST),
    ([f"/products/{n}" for n in (1, 2, 3, 1, 2, 3)] + ["/products/4", "/products/5", "/products/6"], LOOKUPS),
    ([f"/?id={n}&x={n * 7}" for n in range(6)], LOOKUPS),
    ([f"/missing-{'abcdefgh'[n]}" for n in range(5)], FAILURES),
], ids=["burst", "lookups", "query", "failures"])
async def test_a_request_pattern_recommends_a_block(tmp_path, paths, pattern):
    limits = {BURST: PatternLimits(burst=10), LOOKUPS: PatternLimits(lookups=5), FAILURES: PatternLimits(failures=5)}
    async with start(tmp_path, pattern_limits=limits[pattern]) as w, w.visitor("127.0.0.2") as visitor:
        for path in paths[:-1]:
            await visitor.get(path)
        assert incidents(w) == []
        await visitor.get(paths[-1])
        for path in paths:  # reaching the limit again adds nothing
            await visitor.get(path)
        assert short(w) == [("R6", "medium", "awaiting_decision", "127.0.0.2")]
        opened, = w.events("incident.opened")
        assert opened["data"]["pattern"] == pattern and triggers(w) == ["R6"]
        assert recommended(w) == [(1, "block address")] and w.events("block.created") == []
        decide_incident(w.db, 1, approve=True, limits=LIMITS)
        assert (await visitor.get("/")).status_code == 403


async def test_refused_requests_count_as_failures_or_a_burst(tmp_path):
    async with start(tmp_path, pattern_limits=PatternLimits(failures=4)) as w, w.visitor("127.0.0.2") as visitor:
        async with w.visitor("127.0.0.3") as other:
            value = await canary_from_web(other, w)
        await visitor.request("TRACE", "/")
        await visitor.get(f"/?key={value}")
        await visitor.post("/login", data={"password": "guess"})
        assert [i["source"] for i in incidents(w)] == ["127.0.0.3"]
        await visitor.get(f"/?key={value}")
        assert w.events("incident.opened")[1]["data"]["pattern"] == FAILURES
    (tmp_path / "2").mkdir()
    async with start(tmp_path / "2", pattern_limits=PatternLimits(burst=10), burst=5, requests_per_second=0.01) as w:
        async with w.visitor("127.0.0.2") as visitor:
            assert [(await visitor.get("/")).status_code for _ in range(10)] == [200] * 5 + [429] * 5
            w.guard.limiter._buckets.clear()
            await visitor.get("/")
            assert w.events("incident.opened")[0]["data"]["pattern"] == BURST


async def test_an_outage_of_the_web_app_accuses_nobody(tmp_path):
    async with start(tmp_path, pattern_limits=PatternLimits(failures=3)) as w, w.visitor() as visitor:
        await w.stop_app.aclose()
        replies = await asyncio.gather(*(visitor.get("/") for _ in range(6)))
        assert {r.status_code for r in replies} == {502}
        assert incidents(w) == []


async def test_ordinary_visitors_open_no_incident(w):
    async with w.visitor("127.0.0.2") as visitor:
        for _ in range(5):  # a small crawler, going round five times
            seen, todo = set(), ["/"]
            while todo:
                path = todo.pop()
                if path not in seen:
                    seen.add(path)
                    todo += re.findall(r'href="([^"]+)"', (await visitor.get(path)).text)
        for _ in range(8):  # several people behind one address mistype their passwords
            assert (await visitor.post("/login", data={"user": "demo", "password": "oops"})).status_code == 401
        await visitor.get("/favicon.ico")
        reply = await visitor.post("/login", data={"user": "demo", "password": "demo-password"})
        assert reply.status_code == 303 and (await visitor.get("/account")).status_code == 200
        await visitor.get(path_of(w, ADMIN))  # one curious click
    assert incidents(w) == []


def clock(monkeypatch):
    now = SimpleNamespace(at=1000.0)
    monkeypatch.setattr("igris.patterns.time", SimpleNamespace(monotonic=lambda: now.at))
    return now


def test_pattern_counts_end_with_time(monkeypatch):
    now = clock(monkeypatch)
    limits = PatternLimits(burst=3, lookups=3, failures=3)
    p = Patterns(limits)
    for step, wait in (("arrived", 11), ("failed", 61)):
        for _ in range(6):
            getattr(p, step)("a")
            getattr(p, step)("a")
            assert p.exceeded("a") == []
            now.at += wait
    for number in range(10):
        p.visited("a", b"/r/%d" % number, b"", None)
        assert p.exceeded("a") == []
        now.at += 31
    p.visited("a", b"/x", b"", CONFIG, another_site=True)
    now.at += 601
    p.visited("a", b"/y", b"", CONFIG, another_site=True)
    assert p.exceeded("a") == []
    now.at += 599
    p.visited("a", b"/x", b"", CONFIG, another_site=True)
    assert p.exceeded("a") == [("R4", None)] and p.exceeded("a") == []
    for path, wait in ((b"/.git", 0), (b"/.svn", 601), (b"/.svn", 0), (b"/a.sql", 0)):
        now.at += wait
        p.missing("b", path)
        assert p.exceeded("b") == []
    p.missing("b", b"/b.sql")
    assert p.exceeded("b") == [("R4", GUESSES)] and p.exceeded("b") == []


def test_ordinary_mistakes_are_not_sensitive():
    for path in ("/", "/Login", "/loign", "/acount/settings", "/reset-password", "/index.php", "/favicon.ico", "/old", "/news.xml",
                 "/.well-known/security.txt", "/robots.txt", "/openapi.json", "/api/v1/products", "/downloads/pictures.zip",
                 "/products/3.html", "/database-books", "/configure-your-bike", "/a-back-up-plan", "/environment", "/openapi.yaml",
                 "/api/swagger.yml", "/blog/keys-to-success", "/private-events", "/internal-jobs", "/token-sale", "/secret-santa",
                 "/shop/car-keys", "/news/going-private", "/docs/tokens.html"):
        assert sensitive(path.encode()) is None, path
    assert sensitive(b"/admin") == sensitive(b"/WP-Admin/") == sensitive(b"/admin/login") == STAFF_PAGE


def test_hostile_addresses_do_not_slow_the_guess_check():
    began = time.perf_counter()
    for part in (b"a", b"-", b".", b"config-", b"backup.", b"%2e", b"%ff", b"db-secret", b"/."):
        for end in (b"", b"!", b"\n", b".zip!"):
            sensitive(b"/" + part * 200_000 + end)
            sensitive(b"/" + part * (290 // len(part)) + end)
    assert time.perf_counter() - began < 1


def test_record_lookups_are_recognised_however_they_are_written():
    def lookups(*requests, limit=4):
        p = Patterns(PatternLimits(lookups=limit))
        for path, query in requests:
            p.visited("a", path, query, None)
        return p.exceeded("a") == [("R6", LOOKUPS)]

    numbers = range(10, 15)
    assert lookups(*((b"/o/%d" % n, b"") for n in numbers))
    assert lookups(*((b"/o/%d" % n, b"") for n in (14, 13, 12, 11, 10)))
    assert lookups(*((b"/o/%d" % n, b"") for n in (12, 10, 11, 14, 13, 15)))  # parallel requests arrive in disorder
    assert lookups(*((b"/%s/%%3%d%%3%d" % ((b"o", b"%6F")[n % 2], n // 10, n % 10), b"") for n in numbers))
    assert lookups(*((b"/o/%d/v2" % n, b"r=%d" % (n * 37)) for n in numbers))
    assert lookups(*((b"/o", b"a=x&id=%d" % n) for n in numbers))
    assert not lookups(*((b"/o/%d" % (n * 10), b"") for n in numbers))  # far apart
    assert not lookups(*((b"/o/12", b"") for _ in range(50)))
    assert not lookups(*((b"/%s/%d" % (name, n), b"") for name in (b"a", b"b", b"c") for n in (1, 2)))


def test_pattern_memory_is_limited(monkeypatch):
    now = clock(monkeypatch)
    monkeypatch.setattr("igris.patterns.MAX_SOURCES", 100)
    p = Patterns(PatternLimits())
    for n in range(1000):
        p.visited("a", b"/%s/1" % (b"x" * n), b"&".join(b"p%d=1" % i for i in range(1000)), None)
        p.visited("b", b"/r/%d" % (n * 5), b"", None)
        p.arrived(f"other-{n}")
        p.arrived("a")
        p.arrived("b")
        p.missing("c", b"/%d.sql" % n)
        p.exceeded("c")
    assert len(p._visitors) == 100
    assert len(p._visitors["a"].series) <= 50 and all(len(name[0]) <= 200 for name in p._visitors["a"].series)
    assert max(len(s[1]) for s in p._visitors["b"].series.values()) <= 500
    assert len(p._visitors["c"].guesses) < 3
    p.visited("b", b"/x", b"", ADMIN)
    now.at += 61
    p.forget_idle()
    assert set(p._visitors) == {"b", "c"}  # a decoy visit or a guess is remembered for longer
    now.at += 600
    p.forget_idle()
    assert p._visitors == {}
    p.visited("a", b"/" + b"9" * 200_000, b"id=" + b"9" * 200_000, None)  # must not be slow or fail


# --- both sides ---


async def test_a_canary_passed_between_the_sides_is_one_incident_naming_both(w):
    async with w.visitor("127.0.0.2") as visitor, w.agent(w.token) as agent:
        from_web = await canary_from_web(visitor, w)
        await agent.call_tool("read_document", {"name": from_web})
        assert short(w) == [("R4", "medium", "awaiting_decision", "127.0.0.2"), ("R2", "high", "contained", "agent-1")]
        assert (await visitor.get("/")).status_code == 200  # it received the canary but did not use it
    parties = {(e["agent_id"], e["source"]) for e in timeline(w.db, 2)}
    assert {("agent-1", None), (None, "127.0.0.2")} <= parties
    assert {"web.request", "canary.issued", "canary.used", "token.revoked"} <= {e["type"] for e in timeline(w.db, 2)}

    other = issue_token(w.db, "agent-2", timedelta(hours=1))
    async with w.visitor("127.0.0.3") as visitor, w.agent(other) as agent:
        await visitor.post("/login", data={"password": await canary_from_tool(w, agent)})
    assert short(w)[2:] == [("R1", "medium", "awaiting_decision", "agent-2"), ("R5", "high", "contained", "127.0.0.3")]
    assert not is_revoked(w, other)
    events = timeline(w.db, 4)
    assert {"agent-2", None} == {e["agent_id"] for e in events}
    assert {"tool.call", "canary.issued", "canary.used", "block.created"} <= {e["type"] for e in events}


async def test_addresses_and_agents_sharing_a_canary_are_linked(w):
    async with w.visitor("127.0.0.2") as one, w.visitor("127.0.0.3") as two, w.agent(w.token) as agent:
        value, unrelated = await canary_from_web(one, w), await canary_from_web(one, w)
        await two.post("/login", data={"password": value})
        await agent.call_tool("read_document", {"name": value})
        await one.post("/login", data={"password": unrelated})
    assert [i["agent_id"] or i["source"] for i in incidents(w)] == ["127.0.0.2", "127.0.0.3", "agent-1"]
    assert [related_incidents(w.db, n) for n in (1, 2, 3)] == [[], [3], [2]]


async def test_the_timeline_separates_the_trigger_from_what_came_before(w):
    w.approve("read_document")
    other = issue_token(w.db, "agent-2", timedelta(hours=1))
    async with w.agent(w.token) as agent, w.agent(other) as bystander:
        await agent.call_tool("read_document", {"name": "handbook.txt"})
        await bystander.call_tool("read_document", {"name": "handbook.txt"})
        await agent.call_tool(decoy_tool(w))
        await agent.call_tool("read_document", {"name": "nothing.txt"})
    events = timeline(w.db, 1)
    assert [e["id"] for e in events] == sorted(e["id"] for e in events)
    assert {e["agent_id"] for e in events} == {"agent-1"}
    labels = [(e["type"], e["label"]) for e in events if e["label"]]
    assert labels == [("tool.result", "preceding content"), ("tool.call", "trigger")]
    assert events[-1]["data"]["content"][0]["text"] == "No such document."
    decide_incident(w.db, 1, approve=False, note="a test", limits=LIMITS)
    async with w.agent(w.token) as agent:
        await agent.call_tool(decoy_tool(w))
    labels = [(e["tool"], e["label"]) for e in timeline(w.db, 2) if e["label"]]
    assert labels == [("read_document", "preceding content")] * 2 + [(decoy_tool(w), "trigger")]  # not the old decoy


async def test_traffic_stops_when_an_incident_cannot_be_saved(w):
    w.approve("read_document")
    async with w.agent(w.token) as agent, w.visitor("127.0.0.2") as visitor:
        await visitor.get(path_of(w, ADMIN))
        from_tool, from_web = await canary_from_tool(w, agent), await canary_from_web(visitor, w)
        before = [tuple(r) for r in w.db.execute("SELECT * FROM incidents")]
        saved = len(w.events("canary.used"))
        w.break_event_saving("NEW.type IN ('incident.opened', 'incident.updated')")
        assert text(await agent.call_tool("read_document", {"name": from_tool})) == "Service unavailable"
        assert (await visitor.post("/login", data={"password": from_web})).status_code == 503
        assert text(await agent.call_tool(decoy_tool(w, signs_in=True))) == "Service unavailable"
    # Everything belonging to one step is saved, or none of it.
    assert [tuple(r) for r in w.db.execute("SELECT * FROM incidents")] == before
    assert len(w.events("canary.used")) == saved and w.events("token.revoked", "block.created") == []
    assert not is_revoked(w, w.token) and w.mcp.calls == [] and w.app.requests == []


@pytest.mark.parametrize("web", [False, True], ids=["agent", "address"])
async def test_of_two_simultaneous_decisions_only_one_counts(w, tmp_path, web):
    async with w.agent(w.token) as agent, w.visitor("127.0.0.2") as visitor:
        if web:
            await visitor.get(path_of(w, ADMIN))
            await visitor.get(path_of(w, CONFIG))
        else:
            await agent.call_tool(decoy_tool(w))
    results, ready = [], threading.Barrier(8)

    def decide(approve):
        db = store.connect(tmp_path / "igris.db")  # like a second program
        ready.wait()
        try:
            decide_incident(db, 1, approve=approve, note="x", limits=LIMITS)
            results.append(approve)
        except DecisionRefused as refused:
            assert "already" in str(refused)
        finally:
            db.close()

    threads = [threading.Thread(target=decide, args=(n % 2 == 0,)) for n in range(8)]
    for thread in threads:
        thread.start()
    await asyncio.to_thread(lambda: [thread.join() for thread in threads])
    approved = results == [True]
    assert len(results) == 1 and incidents(w)[0]["status"] == ("contained" if approved else "dismissed")
    assert len(w.events("action.approved", "action.rejected")) == 1
    acted = bool(active_block(w.db, "127.0.0.2")) if web else is_revoked(w, w.token)
    assert acted == approved


async def test_a_decided_incident_never_changes_again(w):
    async with w.agent(w.token) as agent:
        await agent.call_tool("read_document", {"name": await canary_from_tool(w, agent)})
    for approve in (True, False):
        with pytest.raises(DecisionRefused, match="already contained"):
            decide_incident(w.db, 1, approve=approve, note="x", limits=LIMITS)
    with pytest.raises(DecisionRefused, match="no incident 99"):
        decide_incident(w.db, 99, approve=True, limits=LIMITS)
    for status in ("dismissed", "awaiting_decision"):
        with pytest.raises(sqlite3.IntegrityError):
            w.db.execute("UPDATE incidents SET status = ?", (status,))


async def test_the_command_line_shows_and_decides_incidents(w, tmp_path, monkeypatch, capsys):
    async with w.agent(w.token) as agent, w.visitor("127.0.0.2") as visitor:
        await agent.call_tool(decoy_tool(w), {"x": "\x1b[2J\u202e<script>"})
        await visitor.post("/login", data={"password": await canary_from_web(visitor, w)})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("IGRIS_MCP_TOKEN", w.settings.mcp_token)
    monkeypatch.setenv("IGRIS_APP_SECRET", w.settings.app_secret)
    monkeypatch.setenv("IGRIS_DATABASE", str(tmp_path / "igris.db"))

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["igris", *args])
        main()
        return capsys.readouterr().out

    listed = run("incidents")
    assert "agent-1  a decoy tool was called (R1)\n" in listed
    assert "127.0.0.2  hidden pages were probed (R4), then a canary was used to log in to the web app (R5)" in listed and "block 1: 127.0.0.2" in listed
    shown = run("incident", "1")
    assert "[trigger] [decoy]" in shown and "\\u001b[2J\\u202e" in shown
    assert "\x1b" not in shown and "\u202e" not in shown
    with pytest.raises(SystemExit, match="needs a note"):
        run("incident", "1", "--reject")
    assert run("incident", "1", "--approve").strip() == "contained" and is_revoked(w, w.token)
    with pytest.raises(SystemExit, match="already contained"):
        run("incident", "1", "--approve")
    assert run("unblock", "1", "--note", "ours").strip() == "block ended"
    assert run("unblock", "1").strip() == "that block is not active" and "block 1" not in run("incidents")
    assert json.loads(w.db.execute("SELECT data FROM events WHERE type = 'block.undone'").fetchone()[0])["note"] == "ours"
