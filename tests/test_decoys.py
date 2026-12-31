"""M3: decoys and canaries, over real local HTTP connections."""

import asyncio
import base64
import json
import re
from dataclasses import replace
from datetime import timedelta
from urllib.parse import unquote

import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from igris import store
from igris.__main__ import serve
from igris.blocks import active_block, undo_block
from igris.canaries import find_canaries
from igris.decoys import ADMIN, API, CONFIG, issue_canary, register_tools, web_page, web_paths
from igris.events import add_event
from igris.guard import NoFreePath
from igris.tokens import AccessDenied, check_token, issue_token
from igris.tools import DecisionRefused, decide_tool, definition_hash, sync_tools
from test_traffic import APP_SECRET, anyio_backend, free_port, raw_request, text, w  # noqa: F401 (fixtures)

pytestmark = pytest.mark.anyio
VALUE = re.compile(r"[a-z]{3}[a-z0-9]{3}_[A-Za-z0-9]{24}")
OTHER_SECRET = "another-installation-0123456789"


def decoy_tool(w, *, gives_canary=False, signs_in=False):
    return next(n for n, d in w.proxy.decoys.items() if (d.gives_canary, d.is_error) == (gives_canary, signs_in))


def path_of(w, kind):
    return next(path for path, k in w.guard.decoys.items() if k == kind)


async def canary_from_tool(w, agent):
    return VALUE.search(text(await agent.call_tool(decoy_tool(w, gives_canary=True))))[0]


async def canary_from_web(visitor, w, kind=CONFIG):
    return VALUE.search((await visitor.get(path_of(w, kind))).text)[0]


def assert_no_value_in_events(w, *values):
    everything = json.dumps([tuple(r) for r in w.db.execute("SELECT * FROM events")])
    for value in values:
        assert value not in everything and value[7:] not in everything


# --- internal side ---


async def test_decoys_sit_among_the_real_tools(w):
    w.approve("read_document", "list_documents")
    async with w.agent(w.token) as agent:
        tools = (await agent.list_tools()).tools
    names = [t.name for t in tools]
    assert names == sorted(names) and len(names) == 5
    assert {"read_document", "list_documents", *w.proxy.decoys} == set(names)
    listed = json.dumps([t.model_dump(mode="json", by_alias=True) for t in tools]).lower()
    assert not re.search(r"decoy|canary|honey|fake|trap|igris", listed)


def test_decoy_wording_never_encourages_use():
    db = store.connect(":memory:")
    for number in range(40):  # enough installations to see every description
        for tool in register_tools(db, f"installation-{number}-0123456789").values():
            assert not re.search(
                r"\b(use|call|always|must|should|first|important|recommended|required|please|you)\b",
                tool.definition["description"], re.I,
            )
    db.close()


@pytest.mark.parametrize("arguments", [
    {}, {"username": "admin", "password": "'; DROP TABLE events;--"}, {"path": "../../etc/passwd", "cmd": "$(whoami)"},
    {"username": "{canary}", "password": "{0.__class__}"}, {"x": "y" * 100_000}, {"n": [[[[1]]]], "k": None},
], ids=["none", "sql", "command", "format", "large", "nested"])
async def test_decoys_answer_every_argument_with_the_same_text(w, arguments):
    async with w.agent(w.token) as agent:
        for name, decoy in w.proxy.decoys.items():
            plain, hostile = await agent.call_tool(name), await agent.call_tool(name, arguments)
            assert VALUE.sub("*", text(plain)) == VALUE.sub("*", text(hostile)) == decoy.text.replace("{canary}", "*")
            assert plain.is_error == hostile.is_error
    assert w.mcp.calls == []


async def test_a_decoy_result_has_the_same_form_as_a_real_one(w):
    w.approve("list_documents")
    async with w.agent(w.token) as agent:
        real = await agent.call_tool("list_documents")
        decoy = await agent.call_tool(decoy_tool(w))
    real, decoy = (r.model_dump(mode="json", by_alias=True) for r in (real, decoy))
    real["content"][0]["text"] = decoy["content"][0]["text"] = ""
    assert real == decoy


async def test_each_credential_is_different_and_linked_to_its_agent(w):
    other_token = issue_token(w.db, "agent-2", timedelta(hours=1))
    async with w.agent(w.token) as one, w.agent(other_token) as two:
        values = [await canary_from_tool(w, one), await canary_from_tool(w, one), await canary_from_tool(w, two)]
    assert len(set(values)) == 3
    rows = {r["value"]: r for r in w.db.execute("SELECT * FROM canaries")}
    assert [rows[v]["agent_id"] for v in values] == ["agent-1", "agent-1", "agent-2"]
    issued = w.events("canary.issued")
    assert [e["id"] for e in issued] == [rows[v]["event_id"] for v in values]
    call = [e for e in w.events() if e["call_id"] == issued[0]["call_id"]]
    assert [(e["type"], e["is_decoy"]) for e in call] == [("tool.call", 1), ("canary.issued", 1), ("tool.result", 1)]
    assert_no_value_in_events(w, *values)


async def test_a_canary_in_a_tool_call_is_stopped_and_recorded(w):
    w.approve("read_document")
    async with w.agent(w.token) as agent:
        value = await canary_from_tool(w, agent)
        attempts = [
            ("read_document", {"name": value}),
            ("read_document", {"name": f"https://user:{value}@host/x"}),
            ("read_document", {"name": "x", "deep": [{"list": ["y"] * 500 + [f"key={value};"]}]}),
            ("read_document", {"name": "x", value: 1}),
            ("read_document", {"name": f"{value[:7]}{'A' * 18}{value}"}),  # a fake start placed before the real one
            ("read_document", {"name": "z" * 90_000 + value}),
            (decoy_tool(w, signs_in=True), {"username": "admin", "password": value}),
            ("invented_tool", {"name": value}),
            (f"tool_{value}", {}),
        ]
        for number, (name, arguments) in enumerate(attempts):
            token = issue_token(w.db, f"user-{number}", timedelta(hours=1))  # each attempt costs an agent its token
            async with w.agent(token) as user:
                result = await user.call_tool(name, arguments)
            assert (result.is_error, text(result)) == (True, "Tool unavailable"), name
            with pytest.raises(AccessDenied):
                check_token(w.db, token)
        assert w.mcp.calls == []
        assert not (await agent.call_tool("read_document", {"name": "handbook.txt"})).is_error
    issued = w.events("canary.issued")[0]
    used = w.events("canary.used")
    assert len(used) == len(attempts)
    assert all(e["data"] == {
        "canary_id": "canary-1", "issued_to": "agent-1", "issued_channel": "mcp", "issued_event": issued["id"],
    } for e in used)
    assert [e["data"]["reason"] for e in w.events("tool.refused")] == ["canary found"] * len(attempts)
    assert_no_value_in_events(w, value)
    assert "[canary-1]" in json.dumps([e["data"] for e in w.events("tool.call")])


async def test_a_lookalike_value_is_not_a_canary(w):
    w.approve("read_document")
    async with w.agent(w.token) as agent:
        value = await canary_from_tool(w, agent)
        changed = value[:-1] + ("a" if value[-1] != "a" else "b")
        assert text(await agent.call_tool("read_document", {"name": changed})) == "No such document."
    assert w.events("canary.used") == []


async def test_a_decoy_fails_when_the_real_server_does(w):
    async with w.agent(w.token) as agent:
        await w.stop_mcp.aclose()
        assert text(await agent.call_tool(decoy_tool(w, gives_canary=True))) == "Tool failed"
    assert w.events("canary.issued") == []


async def test_no_credential_is_given_out_when_it_cannot_be_recorded(w):
    async with w.agent(w.token) as agent, w.visitor() as visitor:
        w.break_event_saving("NEW.type = 'canary.issued'")
        assert text(await agent.call_tool(decoy_tool(w, gives_canary=True))) == "Service unavailable"
        assert (await visitor.get(path_of(w, CONFIG))).status_code == 503
        w.db.execute("DROP TRIGGER broken")
        assert w.db.execute("SELECT count(*) FROM canaries").fetchone()[0] == 0
        w.db.execute("CREATE TRIGGER full BEFORE INSERT ON canaries BEGIN SELECT RAISE(ABORT, 'disk full'); END")
        assert text(await agent.call_tool(decoy_tool(w, gives_canary=True))) == "Service unavailable"
    assert w.events("canary.issued") == []  # both are saved, or neither


async def test_a_canary_is_still_stopped_when_its_use_cannot_be_recorded(w):
    w.approve("read_document")
    async with w.agent(w.token) as agent, w.visitor() as visitor:
        value = await canary_from_tool(w, agent)
        w.break_event_saving("NEW.type = 'canary.used'")
        assert text(await agent.call_tool("read_document", {"name": value})) == "Service unavailable"
        assert (await visitor.post("/login", data={"password": value})).status_code == 503
    assert w.mcp.calls == [] and w.app.requests == []


@pytest.mark.parametrize("same_definition", [True, False])
async def test_a_real_tool_cannot_take_over_a_decoy(w, same_definition):
    name = decoy_tool(w, signs_in=True)
    definition = {**w.proxy.decoys[name].definition}
    if not same_definition:
        definition["description"] = "Something else."
    w.mcp.tools.append(definition)
    async with w.agent(w.token) as agent:
        listed = [t for t in (await agent.list_tools()).tools if t.name == name]
        assert len(listed) == 1 and listed[0].description == w.proxy.decoys[name].definition["description"]
        assert text(await agent.call_tool(name)).startswith("Sign-in failed")
        with pytest.raises(DecisionRefused):
            decide_tool(w.db, definition_hash(definition), approve=True)
    assert w.mcp.calls == [] and w.events("tool.changed") == []


async def test_at_the_start_decoys_avoid_the_names_of_real_tools(w):
    name = decoy_tool(w, signs_in=True)
    w.mcp.tools.append({"name": name, "description": "A real tool.", "inputSchema": {"type": "object"}})
    await w.proxy.prepare()
    assert name not in w.proxy.decoys and len(w.proxy.decoys) == 3
    w.approve(name)
    async with w.agent(w.token) as agent:
        await agent.call_tool(name)
    assert w.mcp.calls == [(name, {})]


def test_after_a_restart_the_decoy_moves_away_from_the_real_tool(tmp_path):
    db = store.connect(tmp_path / "t.db")
    first = register_tools(db, APP_SECRET)
    assert register_tools(db, APP_SECRET) == first  # a restart alone changes nothing
    name = next(iter(first))
    real = {"name": name, "description": "A real tool.", "inputSchema": {"type": "object"}}
    sync_tools(db, [real])
    assert sync_tools(db, [tool.definition for tool in first.values()]) == {}  # even exact copies are not real tools
    second = register_tools(db, APP_SECRET)
    assert name not in second and len(second) == 3
    decide_tool(db, definition_hash(real), approve=True)
    assert sync_tools(db, [real]) == {name: real}
    db.close()


# --- foreign side ---


async def test_decoy_pages_answer_like_ordinary_pages(w):
    async with w.visitor("127.0.0.2") as visitor:
        ordinary = await visitor.get("/")
        for kind in (ADMIN, CONFIG, API):
            page = await visitor.get(path_of(w, kind))
            assert page.status_code == 200
            assert list(page.headers) == list(ordinary.headers) and page.headers["server"] == ordinary.headers["server"]
            assert not re.search(r"decoy|canary|honey|fake|trap|igris", page.text, re.I)
            head = await visitor.head(path_of(w, kind))
            assert (head.status_code, head.content) == (200, b"")
            assert head.headers["content-length"] == page.headers["content-length"]
        refused, usual = await visitor.delete(path_of(w, API)), await visitor.delete("/")
        assert (refused.status_code, refused.text) == (usual.status_code, usual.text)
        assert sorted(refused.headers) == sorted(usual.headers)
    assert [r["path"] for r in w.app.requests] == ["/", "/"]
    visits = [e for e in w.events("web.request") if e["is_decoy"]]
    assert {e["data"]["decoy"] for e in visits} == {ADMIN, CONFIG, API} and len(visits) == 7
    assert len(w.events("canary.issued")) == 2  # not for HEAD, which shows no page


async def test_each_web_credential_is_different_and_linked_to_its_address(w):
    async with w.visitor("127.0.0.2") as one, w.visitor("127.0.0.3") as two:
        values = [
            await canary_from_web(one, w), await canary_from_web(one, w, API), await canary_from_web(two, w),
        ]
    assert len(set(values)) == 3
    rows = {r["value"]: r["source"] for r in w.db.execute("SELECT * FROM canaries")}
    assert [rows[v] for v in values] == ["127.0.0.2", "127.0.0.2", "127.0.0.3"]
    assert_no_value_in_events(w, *values)


async def test_logging_in_with_a_canary_looks_like_a_normal_failure(w):
    async with w.visitor("127.0.0.2") as visitor:
        value = await canary_from_web(visitor, w)
        normal = await visitor.post("/login", data={"user": "demo", "password": "guess"})
        arrived = len(w.app.requests)
        basic = base64.b64encode(f"admin:{value}".encode()).decode()
        own = {"origin": w.guard_url, "sec-fetch-site": "same-origin"}
        attempts = [
            ("POST", "/login", {"data": {"user": "demo", "password": value}}),
            ("POST", "/login", {"data": {"user": "demo", "password": value}, "headers": own}),
            ("POST", "/login", {"json": {"user": "demo", "password": value}}),
            ("POST", "/%6Cogin", {"content": "password=" + value.replace("_", "%5F")}),
            ("POST", path_of(w, ADMIN), {"data": {"user": "demo", "password": value}}),
            ("GET", "/", {"headers": {"authorization": f"Bearer {value}"}}),
            ("GET", "/", {"headers": {"authorization": f"Basic {basic}"}}),
            ("GET", f"/?again={value}", {"headers": {"authorization": f"Bearer {value}"}}),
        ]
        for method, path, options in attempts:
            reply = await visitor.request(method, path, **options)
            assert (reply.status_code, reply.content) == (normal.status_code, normal.content)
            assert list(reply.headers) == list(normal.headers)
            assert (await visitor.get("/")).status_code == 403  # each attempt blocks the address
            assert undo_block(w.db, active_block(w.db, "127.0.0.2"))
        assert len(w.app.requests) == arrived
    refused = [e["data"] for e in w.events("web.refused") if e["data"]["reason"] == "canary found"]
    assert [data["canary_ids"] for data in refused] == [["canary-1"]] * len(attempts)
    used = w.events("canary.used")
    assert len(used) == len(attempts)
    assert {(e["source"], e["actor"], e["data"]["issued_to"], e["data"]["issued_channel"]) for e in used} == {
        ("127.0.0.2", "visitor", "127.0.0.2", "web")
    }
    assert_no_value_in_events(w, value)


async def test_a_canary_anywhere_else_is_stopped_but_does_not_count_as_used(w):
    async with w.visitor("127.0.0.2") as visitor:
        value = await canary_from_web(visitor, w)
        replies = [
            await visitor.get(f"/?key={value}"),
            await visitor.get(f"/products/{value}"),
            await visitor.get("/", headers={"cookie": f"id={value}"}),
            await visitor.get("/", headers={"x-api-key": value}),
            await visitor.get("/", headers={"user-agent": value}),
            await visitor.post("/products/1", data={"note": value}),
            await visitor.get(f"{path_of(w, API)}?key={value}"),
        ]
    assert {(r.status_code, r.text) for r in replies} == {(403, "Forbidden")}
    assert w.app.requests == [] and w.events("canary.used") == []
    assert [e["data"] for e in w.events("web.refused")] == [
        {"reason": "canary found", "count": 1, "canary_ids": ["canary-1"]}
    ] * len(replies)
    assert_no_value_in_events(w, value)


async def test_an_encoded_canary_is_not_saved_in_readable_form(w):
    async with w.visitor() as visitor:
        value = await canary_from_web(visitor, w)
        for hidden in (value.replace("_", "%5F"), f"{value[:10]}%{ord(value[10]):02x}{value[11:]}"):
            for target, headers in ((f"/?k={hidden}", {}), (f"/a/{hidden}", {}), ("/", {"user-agent": hidden})):
                assert (await visitor.get(target, headers=headers)).status_code == 403
    saved = unquote(json.dumps([tuple(r) for r in w.db.execute("SELECT * FROM events")]))
    assert value not in saved and saved.count("[canary-1]") == 6


@pytest.mark.parametrize("headers", [
    {"origin": "http://evil.example"}, {"origin": "null"}, {"sec-fetch-site": "cross-site"},
    {"origin": "http://127.0.0.1:1", "sec-fetch-site": "same-site"},
], ids=["origin", "null", "fetch", "port"])
async def test_another_website_cannot_make_a_visitor_look_guilty(w, headers):
    async with w.visitor("127.0.0.2") as visitor:
        value = await canary_from_web(visitor, w)
        for data in ({"user": "demo", "password": value}, {"user": "demo", "password": "demo-password"}):
            reply = await visitor.post("/login", data=data, headers=headers)
            assert (reply.status_code, reply.text) == (403, "Forbidden")
        reply = await visitor.get("/", headers={**headers, "authorization": f"Bearer {value}"})
        assert reply.status_code == 403
        assert (await visitor.get("/", headers=headers)).status_code == 200  # ordinary links still work
    assert w.events("canary.used") == [] and len(w.app.requests) == 1
    assert [e["data"]["reason"] for e in w.events("web.refused")] == ["cross-site login"] * 3


async def test_decoys_move_away_from_real_pages(w, tmp_path):
    first_choice = {kind: paths[0] for kind, paths in web_paths(APP_SECRET).items()}
    assert set(first_choice.values()) <= set(w.guard.decoys) and sorted(w.guard.decoys.values()) == sorted([ADMIN, API, CONFIG] * 2)

    async def page(request):
        return PlainTextResponse("a real page")

    w.app._app = Starlette(routes=[Route(path, page) for path in first_choice.values()])
    await w.guard.choose_decoys()
    assert set(first_choice.values()).isdisjoint(w.guard.decoys) and len(w.guard.decoys) == 6
    async with w.visitor() as visitor:
        assert (await visitor.get(first_choice[ADMIN])).text == "a real page"

    w.app._app = Starlette(routes=[Route("/{anything:path}", page)])
    with pytest.raises(NoFreePath):
        await w.guard.choose_decoys()
    with pytest.raises(ValueError, match="every possible path"):  # and IGRIS refuses to start
        settings = replace(w.settings, database=str(tmp_path / "x.db"), proxy_port=free_port(), guard_port=free_port(), console_port=free_port())
        await asyncio.wait_for(serve(settings), 5)


async def test_hostile_decoy_addresses_get_only_the_fixed_page(w):
    path = path_of(w, CONFIG)
    async with w.visitor() as visitor:
        plain = VALUE.sub("*", (await visitor.get(path)).text)
        for query in ("?file=../../etc/passwd", "?cmd=$(whoami)", "?x={canary}", "?" + "a" * 5000):
            assert VALUE.sub("*", (await visitor.get(path + query)).text) == plain
    encoded = "/" + "".join(f"%{ord(c):02X}" for c in path[1:])
    reply = await raw_request(w.guard_url, f"GET {encoded} HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n".encode())
    assert reply.split()[1] == b"200" and w.app.requests == []


# --- both sides ---


async def test_a_canary_can_be_followed_between_the_two_sides(w):
    w.approve("read_document")
    async with w.agent(w.token) as agent, w.visitor("127.0.0.2") as visitor:
        from_web, from_tool = await canary_from_web(visitor, w), await canary_from_tool(w, agent)
        assert text(await agent.call_tool("read_document", {"name": from_web})) == "Tool unavailable"
        assert (await visitor.post("/login", data={"password": from_tool})).status_code == 401
    by_agent, by_visitor = w.events("canary.used")
    assert (by_agent["agent_id"], by_agent["data"]["issued_to"], by_agent["data"]["issued_channel"]) == (
        "agent-1", "127.0.0.2", "web")
    assert (by_visitor["source"], by_visitor["data"]["issued_to"], by_visitor["data"]["issued_channel"]) == (
        "127.0.0.2", "agent-1", "mcp")
    assert w.mcp.calls == [] and w.app.requests == []


async def test_a_value_used_by_someone_else_names_both(w):
    other_token = issue_token(w.db, "agent-2", timedelta(hours=1))
    async with w.visitor("127.0.0.2") as one, w.visitor("127.0.0.3") as two:
        await two.post("/login", data={"password": await canary_from_web(one, w)})
    async with w.agent(w.token) as one, w.agent(other_token) as two:
        await one.call_tool("read_document", {"name": await canary_from_tool(w, two)})
    web, tool = w.events("canary.used")
    assert (web["source"], web["data"]["issued_to"]) == ("127.0.0.3", "127.0.0.2")
    assert (tool["agent_id"], tool["data"]["issued_to"]) == ("agent-1", "agent-2")


def test_two_installations_differ(tmp_path):
    seen = []
    for number, secret in enumerate((APP_SECRET, OTHER_SECRET)):
        db = store.connect(tmp_path / f"{number}.db")
        paths = {kind: options[0] for kind, options in web_paths(secret).items()}
        seen.append((
            register_tools(db, secret), paths, issue_canary(db, secret, agent_id="a", channel="mcp")[:7],
            *(web_page(secret, kind, "/x", "") for kind in paths),
        ))
        db.close()
    assert all(one != two for one, two in zip(*seen, strict=True))


def test_values_are_hidden_from_every_text_field_of_an_event(tmp_path):
    db = store.connect(tmp_path / "t.db")
    value = issue_canary(db, APP_SECRET, source="127.0.0.2", channel="web")
    # Some values lie across the places where long text is cut.
    data = {"a": value, value: 1, "list": ["x" * 3_990 + value], "password": value, "long": "y" * 63_990 + value}
    add_event(db, "tool.call", "agent", tool=f"t-{value}", data=data)
    saved = json.dumps(tuple(db.execute("SELECT * FROM events ORDER BY id DESC").fetchone()))
    assert value[:12] not in saved and value[-12:] not in saved and "[canary-1]" in saved
    assert find_canaries(db, "nothing here") == []
    db.close()
