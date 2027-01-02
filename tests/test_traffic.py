"""M2: the MCP proxy and web guard, over real local HTTP connections."""

import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import httpx2
import pytest
from mcp import MCPError
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import Implementation

from igris import store
from igris.__main__ import serve, server
from igris.blocks import create_block, undo_block
from igris.guard import WebGuard
from igris.limits import RateLimiter, Refusals
from igris.proxy import McpProxy
from igris.settings import Settings
from igris.tokens import issue_token, revoke_token
from igris.tools import DecisionRefused, decide_tool, definition_hash, sync_tools
from lab.mcp_server import TOOLS, LabMcpServer
from lab.web_app import LabWebApp

pytestmark = pytest.mark.anyio
MCP_TOKEN, APP_SECRET = "lab-mcp-token-0123456789", "lab-app-secret-0123456789"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@asynccontextmanager
async def running(app, port, lifespan="off"):
    s = server(app, port, lifespan=lifespan)
    if isinstance(app, LabWebApp):
        s.config.server_header = s.config.date_header = True  # like most web apps, and like the lab's own command
    task = asyncio.create_task(s.serve())
    while not s.started:
        assert not task.done(), "the server did not start"
        await asyncio.sleep(0.005)
    try:
        yield s
    finally:
        s.should_exit = True
        await task


class World:
    """IGRIS between the two lab servers, all on real local ports."""

    def events(self, *types):
        rows = [dict(r) for r in self.db.execute("SELECT * FROM events ORDER BY id")]
        return [{**r, "data": json.loads(r["data"])} for r in rows if not types or r["type"] in types]

    def approve(self, *names):
        for tool in self.mcp.tools:  # what the real server offers now
            if tool["name"] in names:
                decide_tool(self.db, definition_hash(tool), approve=True)

    def break_event_saving(self, when="1"):
        self.db.execute(
            f"CREATE TRIGGER broken BEFORE INSERT ON events WHEN {when} BEGIN SELECT RAISE(ABORT, 'disk full'); END"
        )

    async def tools(self, agent):
        """The real tools that this agent is offered."""
        return [t for t in (await agent.list_tools()).tools if t.name not in self.proxy.decoys]

    @asynccontextmanager
    async def agent(self, token, **options):
        headers = {"authorization": f"Bearer {token}"}
        async with httpx2.AsyncClient(headers=headers, trust_env=False) as http:
            transport = streamable_http_client(self.proxy_url, http_client=http)
            async with Client(transport, cache=None, **options) as client:
                yield client

    def visitor(self, address="127.0.0.1", **options):
        return httpx2.AsyncClient(
            base_url=self.guard_url, transport=httpx2.AsyncHTTPTransport(local_address=address), **options
        )


@asynccontextmanager
async def start(tmp_path, **changes):
    w = World()
    ports = [free_port() for _ in range(4)]
    w.mcp_url = f"http://127.0.0.1:{ports[0]}/mcp"
    w.app_url = f"http://127.0.0.1:{ports[1]}"
    w.proxy_url = f"http://127.0.0.1:{ports[2]}/mcp"
    w.guard_url = f"http://127.0.0.1:{ports[3]}"
    w.settings = replace(
        Settings(mcp_token=MCP_TOKEN, app_secret=APP_SECRET, mcp_url=w.mcp_url, app_url=w.app_url, guard_port=ports[3]),
        **changes,
    )
    w.db = store.connect(tmp_path / "igris.db")
    w.refusals = Refusals(w.db)
    w.proxy, w.guard = McpProxy(w.db, w.settings, w.refusals), WebGuard(w.db, w.settings, w.refusals)
    w.mcp, w.app = LabMcpServer(MCP_TOKEN), LabWebApp(APP_SECRET)
    async with AsyncExitStack() as stack:
        stack.callback(w.db.close)
        stack.push_async_callback(w.proxy.close)
        stack.push_async_callback(w.guard.close)
        w.stop_mcp = AsyncExitStack()
        servers = [await w.stop_mcp.enter_async_context(running(w.mcp, ports[0], "on"))]
        stack.push_async_callback(w.stop_mcp.aclose)
        w.stop_app = AsyncExitStack()
        servers.append(await w.stop_app.enter_async_context(running(w.app, ports[1])))
        stack.push_async_callback(w.stop_app.aclose)
        servers.append(await stack.enter_async_context(running(w.proxy, ports[2], "on")))
        servers.append(await stack.enter_async_context(running(w.guard, ports[3])))
        await w.proxy.prepare()
        await w.guard.choose_decoys()
        w.app.requests.clear()
        w.token = issue_token(w.db, "agent-1", timedelta(hours=1))
        yield w
        for s in servers:  # all at once, which is faster than one after another
            s.should_exit = True


@pytest.fixture
async def w(tmp_path):
    async with start(tmp_path) as world:
        yield world


def text(result):
    return result.content[0].text


# --- internal side: MCP proxy ---


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_an_agent_can_use_an_approved_tool(w, mode):
    w.approve("read_document", "list_documents", "send_message")
    async with w.agent(w.token, mode=mode) as agent:
        tools = await w.tools(agent)
        result = await agent.call_tool("read_document", {"name": "handbook.txt"})
        missing = await agent.call_tool("read_document", {"name": "nothing.txt"})
    assert [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools] == TOOLS
    assert (result.is_error, text(result)) == (False, "Office hours are 9 to 5.")
    assert (missing.is_error, text(missing)) == (True, "No such document.")
    assert "lab-documents" not in result.model_dump_json()  # the real server's identity

    call, answer, _, failed = w.events("tool.call", "tool.result")
    assert (call["agent_id"], call["channel"], call["tool"]) == ("agent-1", "mcp", "read_document")
    assert call["data"] == {"arguments": {"name": "handbook.txt"}}
    assert call["call_id"] == answer["call_id"] != failed["call_id"]
    assert answer["data"]["status"] == "ok" and failed["data"]["status"] == "error"
    assert answer["data"]["content"] == [{"type": "text", "text": "Office hours are 9 to 5."}]


async def test_a_call_checks_and_calls_in_one_session(w):
    w.approve("read_document")
    seen = []
    inner = w.mcp._app

    async def spy(scope, receive, send):
        message = await receive()
        seen.append(json.loads(message["body"])["method"])
        first = [message]

        async def again():
            return first.pop() if first else await receive()

        await inner(scope, again, send)

    async with w.agent(w.token) as agent:
        await agent.list_tools()
        w.mcp._app = spy
        assert not (await agent.call_tool("read_document", {"name": "handbook.txt"})).is_error
    assert seen == ["server/discover", "tools/list", "tools/call"]


async def test_a_new_tool_is_hidden_and_unusable_until_approved(w):
    async with w.agent(w.token) as agent:
        assert await w.tools(agent) == []
        refused = await agent.call_tool("read_document", {"name": "handbook.txt"})
        invented = await agent.call_tool("format_disk")
        assert (refused.is_error, text(refused), text(invented)) == (True, "Tool unavailable", "Tool unavailable")
        assert w.mcp.calls == []
        w.approve("read_document")
        assert [t.name for t in await w.tools(agent)] == ["read_document"]
    assert [e["data"]["reason"] for e in w.events("tool.refused")] == ["not approved", "not approved"]
    calls = w.events("tool.call", "tool.refused")
    assert calls[0]["call_id"] == calls[1]["call_id"]  # the attempt itself is evidence too


async def test_changing_one_word_blocks_the_tool_until_it_is_approved_again(w):
    w.approve("read_document", "list_documents")
    async with w.agent(w.token) as agent:
        assert not (await agent.call_tool("read_document", {"name": "handbook.txt"})).is_error
        original = w.mcp.tools[1]["description"]
        w.mcp.tools[1]["description"] = original.replace("one", "any")
        refused = await agent.call_tool("read_document", {"name": "handbook.txt"})  # without listing again
        assert text(refused) == "Tool unavailable"
        assert len(w.mcp.calls) == 1
        assert [t.name for t in await w.tools(agent)] == ["list_documents"]
        changed = w.events("tool.changed")
        assert len(changed) == 1 and changed[0]["data"]["old_hash"] != changed[0]["data"]["new_hash"]
        assert w.events("tool.refused")[0]["data"]["reason"] == "changed"

        w.mcp.tools[1]["description"] = original  # going back is not enough
        assert text(await agent.call_tool("read_document", {"name": "handbook.txt"})) == "Tool unavailable"
        w.approve("read_document")
        assert not (await agent.call_tool("read_document", {"name": "handbook.txt"})).is_error


async def test_identity_comes_only_from_the_token(w):
    w.approve("list_documents")
    async with w.agent(w.token, client_info=Implementation(name="agent-admin", version="9")) as agent:
        await agent.list_tools()
        await agent.call_tool("list_documents")
    assert {e["agent_id"] for e in w.events("tools.listed", "tool.call")} == {"agent-1"}
    assert w.events("tools.listed")[0]["data"] == {"count": 4, "client_name": "agent-admin", "client_version": "9"}


async def test_the_agents_token_goes_nowhere(w, tmp_path):
    w.approve("list_documents")
    seen = []
    inner = w.mcp._app

    async def spy(scope, receive, send):
        seen.append(dict(scope.get("headers", [])))
        await inner(scope, receive, send)

    w.mcp._app = spy
    async with w.agent(w.token) as agent:
        await agent.call_tool("list_documents", {"note": f"my token is {w.token}"})
    assert seen and all(h[b"authorization"] == f"Bearer {MCP_TOKEN}".encode() for h in seen)
    files = b"".join(p.read_bytes() for p in tmp_path.iterdir() if not p.name.endswith("-shm"))
    assert b"my token is" in files and w.token.encode() not in files


async def test_every_bad_token_gets_the_same_answer(w):
    expired = issue_token(w.db, "expired", timedelta(milliseconds=1))
    revoked = issue_token(w.db, "revoked", timedelta(hours=1))
    revoke_token(w.db, "revoked", "analyst", "test")
    await asyncio.sleep(0.01)
    good = f"Bearer {w.token}"
    cases = [
        [], [("authorization", "Bearer igris_invented")], [("authorization", f"Bearer {expired}")],
        [("authorization", f"Bearer {revoked}")], [("authorization", f"Basic {w.token}")],
        [("authorization", good), ("authorization", good)],
    ]
    async with httpx2.AsyncClient(trust_env=False) as http:
        replies = [await http.post(w.proxy_url, headers=headers, json={}) for headers in cases]
        replies.append(await http.get(w.proxy_url))
    assert {(r.status_code, r.text) for r in replies} == {(401, "Unauthorized")}
    w.refusals.flush()
    failed = w.events("auth.failed")
    assert {(e["data"]["reason"], e["agent_id"]) for e in failed} == {
        ("missing", None), ("unknown", None), ("expired", "expired"), ("revoked", "revoked"),
    }
    assert sum(e["data"]["count"] for e in failed) == len(replies)


async def test_a_token_revoked_during_a_call_gets_no_result(w):
    w.approve("read_document")
    w.mcp.before_call = lambda: revoke_token(w.db, "agent-1", "analyst", "test")
    async with w.agent(w.token) as agent:
        result = await agent.call_tool("read_document", {"name": "handbook.txt"})
    assert (result.is_error, text(result)) == (True, "Tool unavailable")
    assert w.events("tool.result")[0]["data"]["status"] == "ok"  # it did run, and the record says so


async def test_a_token_revoked_during_a_listing_gets_no_list(w):
    w.approve("read_document")
    ask = w.proxy.refresh_tools

    async def revoke_meanwhile(*session):
        tools = await ask(*session)
        revoke_token(w.db, "agent-1", "analyst", "test")
        return tools

    async with w.agent(w.token) as agent:
        w.proxy.refresh_tools = revoke_meanwhile
        with pytest.raises(MCPError, match="Service unavailable"):
            await agent.list_tools()


async def test_a_failing_real_server_reveals_nothing_and_recovers(w):
    w.approve("read_document")
    await w.stop_mcp.aclose()
    async with w.agent(w.token) as agent:
        result = await agent.call_tool("read_document", {"name": "handbook.txt"})
        assert (result.is_error, text(result)) == (True, "Tool failed")
        with pytest.raises(MCPError) as failure:
            await agent.list_tools()
        assert "Service unavailable" in str(failure.value) and "127.0.0.1" not in str(failure.value)
        assert w.events("tool.result")[0]["data"]["status"] == "failed"
        async with running(LabMcpServer(MCP_TOKEN), int(w.mcp_url.split(":")[2].split("/")[0]), "on"):
            assert not (await agent.call_tool("read_document", {"name": "handbook.txt"})).is_error


async def test_a_slow_real_server_is_given_up_on(tmp_path):
    async with start(tmp_path, timeout=0.5) as w:
        w.approve("read_document")
        w.mcp.delay = 1.5
        began = time.monotonic()
        async with w.agent(w.token) as agent:
            assert text(await agent.call_tool("read_document", {"name": "handbook.txt"})) == "Tool failed"
        assert time.monotonic() - began < 1.4


@asynccontextmanager
async def dripping_server(url):
    """Answers every request with one byte at a time, without end."""

    async def drip(reader, writer):
        try:
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 100000\r\n\r\n")
            while True:
                writer.write(b" ")
                await writer.drain()
                await asyncio.sleep(0.05)
        except OSError:
            pass
        finally:
            writer.close()

    async with await asyncio.start_server(drip, "127.0.0.1", int(url.split(":")[2].split("/")[0])) as s:
        yield s


async def test_servers_that_never_finish_are_given_up_on(tmp_path):
    async with start(tmp_path, timeout=0.5) as w:
        w.approve("read_document")
        await w.stop_mcp.aclose()
        await w.stop_app.aclose()
        async with dripping_server(w.mcp_url), dripping_server(w.app_url), w.agent(w.token) as agent, w.visitor() as visitor:
            began = time.monotonic()
            assert text(await agent.call_tool("read_document", {"name": "handbook.txt"})) == "Tool failed"
            assert (await visitor.get("/")).status_code == 502
            assert time.monotonic() - began < 3


async def test_an_enormous_reply_is_not_read_to_the_end(tmp_path):
    async with start(tmp_path, max_result=300) as w:
        w.approve("list_documents")
        w.mcp.extra = "y" * 2_000_000
        async with w.agent(w.token) as agent:
            assert text(await agent.call_tool("list_documents")) == "Tool failed"
        assert w.events("tool.result")[0]["data"]["status"] == "failed"  # stopped early, so the size is unknown


async def test_a_huge_result_is_withheld(tmp_path):
    async with start(tmp_path, max_result=300) as w:
        w.approve("list_documents", "read_document")
        async with w.agent(w.token) as agent:
            result = await agent.call_tool("read_document", {"name": "x" * 200})
            assert text(result) == "No such document."
            w.mcp.extra = "y" * 400
            assert text(await agent.call_tool("list_documents")) == "Tool failed"
        assert w.events("tool.result")[-1]["data"]["status"] == "too large"


async def test_no_call_reaches_the_server_when_events_cannot_be_saved(w):
    w.approve("read_document")
    async with w.agent(w.token) as agent:
        w.break_event_saving()
        result = await agent.call_tool("read_document", {"name": "handbook.txt"})
        assert (result.is_error, text(result)) == (True, "Service unavailable")
        with pytest.raises(MCPError, match="Service unavailable"):
            await agent.list_tools()
    assert w.mcp.calls == []


async def test_a_result_is_withheld_when_it_cannot_be_saved(w):
    w.approve("read_document")
    async with w.agent(w.token) as agent:
        w.break_event_saving("NEW.type = 'tool.result'")
        assert text(await agent.call_tool("read_document", {"name": "handbook.txt"})) == "Service unavailable"
    assert len(w.mcp.calls) == 1
    assert [e["type"] for e in w.events("tool.call", "tool.result")] == ["tool.call"]  # outcome unknown


async def test_agent_limits(tmp_path):
    async with start(tmp_path, requests_per_second=0.001, burst=5, max_request=2_000) as w:
        other = issue_token(w.db, "agent-2", timedelta(hours=1))
        async with httpx2.AsyncClient(trust_env=False) as http:
            def post(token, body):
                return http.post(w.proxy_url, headers={"authorization": f"Bearer {token}"}, content=body)

            async def chunks():
                for _ in range(30):
                    yield b"x" * 100

            assert (await post(w.token, b"x" * 2_001)).status_code == 413
            assert (await post(w.token, chunks())).status_code == 413  # size not announced
            for _ in range(3):
                assert (await post(w.token, b"{}")).status_code != 429
            assert [(await post(w.token, b"{}")).status_code for _ in range(50)] == [429] * 50
            assert (await post(other, b"{}")).status_code != 429
        w.refusals.flush()
        refused = [(e["agent_id"], e["data"]["reason"], e["data"]["count"]) for e in w.events("tool.refused")]
        assert refused == [
            ("agent-1", "too large", 1), ("agent-1", "rate limited", 1), ("agent-1", "too large", 1), ("agent-1", "rate limited", 49),
        ]


async def test_one_request_cannot_carry_many_calls(w):
    w.approve("list_documents")
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_documents", "arguments": {}}}
    async with httpx2.AsyncClient(trust_env=False) as http:
        for version in ("2025-03-26", "2026-07-28"):
            headers = {
                "authorization": f"Bearer {w.token}", "accept": "application/json, text/event-stream",
                "mcp-protocol-version": version, "mcp-method": "tools/call", "mcp-name": "list_documents",
            }
            assert (await http.post(w.proxy_url, headers=headers, json=[call] * 5)).status_code == 400
    assert w.mcp.calls == []


@pytest.mark.parametrize("arguments", [{}, {"name": 5}, {"name": "x" * 50_000}], ids=["missing", "wrong type", "large"])
async def test_unusual_arguments_still_leave_evidence(w, arguments):
    w.approve("read_document")
    async with w.agent(w.token) as agent:
        assert text(await agent.call_tool("read_document", arguments)) == "No such document."
    assert [e["type"] for e in w.events("tool.call", "tool.result")] == ["tool.call", "tool.result"]
    assert w.mcp.calls == [("read_document", arguments)]


async def test_a_large_result_arrives_whole_and_is_saved_shortened(w):
    w.approve("list_documents")
    w.mcp.extra = "y" * 50_000
    async with w.agent(w.token) as agent:
        assert text(await agent.call_tool("list_documents")).endswith(w.mcp.extra)
    saved = w.events("tool.result")[0]["data"]
    assert saved["truncated"] is True and len(json.dumps(saved)) < 16_000


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_an_unexpected_error_reveals_nothing(w, mode, monkeypatch):
    w.approve("list_documents")

    def broken(*args, **kwargs):
        raise ValueError("internal detail")

    async with w.agent(w.token, mode=mode) as agent:
        monkeypatch.setattr("igris.proxy.add_event", broken)
        assert text(await agent.call_tool("list_documents")) == "Service unavailable"
    assert w.mcp.calls == []


async def test_tool_lists_in_pages_are_read_whole_or_not_at_all(w, monkeypatch):
    w.mcp.page_size = 1
    w.approve("read_document", "list_documents")
    async with w.agent(w.token) as agent:
        assert len(await w.tools(agent)) == 2
        monkeypatch.setattr("igris.proxy.MAX_TOOL_PAGES", 1)
        with pytest.raises(MCPError, match="Service unavailable"):
            await agent.list_tools()


async def test_agents_are_offered_tools_and_nothing_else(w):
    async with w.agent(w.token) as agent:
        offered = agent.server_capabilities.model_dump(exclude_none=True)
        assert set(offered) == {"tools"}
        for ask in (agent.list_resources, agent.list_prompts, agent.list_resource_templates):
            with pytest.raises(MCPError):
                await ask()


# --- foreign side: web guard ---


async def test_the_web_app_works_normally_through_the_guard(w):
    async with w.visitor("127.0.0.2") as visitor:
        home = await visitor.get("/", headers={"user-agent": "test browser"})
        wrong = await visitor.post("/login", data={"user": "demo", "password": "guess"})
        login = await visitor.post("/login", data={"user": "demo", "password": "demo-password"})
        account = await visitor.get(login.headers["location"])
    assert home.status_code == 200 and "Lab shop" in home.text
    assert (wrong.status_code, login.status_code) == (401, 303)
    assert login.headers["location"] == f"{w.guard_url}/account"  # not the app's own address
    assert len(login.headers.get_list("set-cookie")) == 2
    assert "Your account" in account.text

    request, answer = w.events("web.request", "web.result")[:2]
    assert (request["source"], request["actor"], request["channel"]) == ("127.0.0.2", "visitor", "web")
    assert request["data"] == {"method": "GET", "path": "/", "query": "", "user_agent": "test browser"}
    assert request["call_id"] == answer["call_id"]
    assert (answer["data"]["status"], answer["data"]["size"]) == (200, len(home.content))


async def test_a_page_is_the_same_with_and_without_the_guard(w):
    direct_headers = {"x-igris-guard": APP_SECRET}
    async with httpx2.AsyncClient(base_url=w.app_url, headers=direct_headers) as direct, w.visitor() as visitor:
        for method, target in [("GET", "/"), ("HEAD", "/"), ("GET", "/products/1"), ("GET", "/none"), ("DELETE", "/")]:
            a, b = await direct.request(method, target), await visitor.request(method, target)
            del a.headers["date"], b.headers["date"]  # the second may change in between
            assert (a.status_code, a.content, a.headers.items()) == (b.status_code, b.content, b.headers.items())


async def test_form_bodies_cookies_and_credentials_are_never_saved(w, tmp_path):
    async with w.visitor() as visitor:
        await visitor.post(
            "/login?next=home", data={"user": "body-canary", "password": "p"},
            headers={"cookie": "id=cookie-canary", "authorization": "Custom auth-canary"},
        )
    assert dict(w.app.requests[0]["headers"])[b"authorization"] == b"Custom auth-canary"  # the app still gets it
    files = b"".join(p.read_bytes() for p in tmp_path.iterdir() if not p.name.endswith("-shm"))
    assert b"next=home" in files
    for hidden in (b"body-canary", b"cookie-canary", b"auth-canary", APP_SECRET.encode(), MCP_TOKEN.encode()):
        assert hidden not in files


async def test_a_blocked_address_is_refused_until_the_block_ends(w):
    block_id = create_block(w.db, "127.0.0.2", 1, automatic=False, limits=w.settings.block_limits)
    async with w.visitor("127.0.0.2") as blocked, w.visitor("127.0.0.3") as other:
        replies = [await blocked.get("/", headers={"x-forwarded-for": "127.0.0.3"}) for _ in range(20)]
        assert {(r.status_code, r.text) for r in replies} == {(403, "Forbidden")}
        assert w.app.requests == []
        assert (await other.get("/", headers={"x-forwarded-for": "127.0.0.2"})).status_code == 200
        w.refusals.flush()
        assert [(e["source"], e["data"]) for e in w.events("web.refused")] == [
            ("127.0.0.2", {"reason": "blocked", "count": 1}), ("127.0.0.2", {"reason": "blocked", "count": 19}),
        ]
        undo_block(w.db, block_id)
        assert (await blocked.get("/")).status_code == 200


async def test_visitors_cannot_claim_an_address_or_the_guards_secret(w):
    forged = {
        "x-forwarded-for": "203.0.113.9", "x-real-ip": "203.0.113.9", "x_forwarded_for": "203.0.113.9",
        "forwarded": "for=203.0.113.9", "x-igris-guard": "guess", "x_igris_guard": "guess",
        "host": "evil.example", "x-forwarded-host": "evil.example", "connection": "x-private", "x-private": "1",
    }
    async with w.visitor("127.0.0.2") as visitor:
        assert (await visitor.get("/", headers=forged)).status_code == 200
    headers = [(n.decode().replace("_", "-"), v.decode()) for n, v in w.app.requests[0]["headers"]]
    assert [v for n, v in headers if n == "x-forwarded-for"] == ["127.0.0.2"]
    assert [v for n, v in headers if n == "x-igris-guard"] == [APP_SECRET]
    assert not {"x-real-ip", "forwarded", "x-forwarded-host", "x-private"} & {n for n, _ in headers}
    assert "evil" not in str(headers) and "203.0.113.9" not in str(headers)
    assert w.events("web.request")[0]["source"] == "127.0.0.2"


async def raw_request(url, data: bytes) -> bytes:
    host, port = url.removeprefix("http://").split(":")
    reader, writer = await asyncio.open_connection(host, int(port))
    writer.write(data)
    reply = await asyncio.wait_for(reader.read(), 5)
    writer.close()
    return reply


async def test_no_request_can_choose_another_destination(w):
    other = LabWebApp(APP_SECRET)
    port = free_port()
    async with running(other, port):
        for target, status in [
            (f"http://127.0.0.1:{port}/", b"400"), (f"//127.0.0.1:{port}/", b"404"), (f"/@127.0.0.1:{port}/", b"404"),
            ("/%2e%2e/%2f?a=%20+b", b"404"), ("*", b"400"),
        ]:
            reply = await raw_request(
                w.guard_url, f"GET {target} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode()
            )
            assert reply.split()[1] == status, target
        for method in ("TRACE", "CONNECT"):
            reply = await raw_request(w.guard_url, f"{method} / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n".encode())
            assert reply.split()[1] == b"405"
            assert APP_SECRET.encode() not in reply
    assert other.requests == []
    assert w.app.requests[-1]["raw_path"] + b"?" + w.app.requests[-1]["query_string"] == b"/%2e%2e/%2f?a=%20+b"


async def test_an_announced_oversized_body_is_refused_before_it_is_sent(w):
    size = w.settings.max_request + 1
    reply = await raw_request(w.guard_url, f"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: {size}\r\n\r\n".encode())
    assert reply.split()[1] == b"413"


async def test_the_refusal_arrives_even_while_the_body_is_still_being_sent(w):
    async def chunks():
        for _ in range(60):
            yield b"x" * 10_000

    async with w.visitor() as visitor:
        for _ in range(10):
            assert (await visitor.post("/", content=chunks())).status_code == 413


async def test_a_request_that_stops_halfway_is_given_up_on(tmp_path):
    async with start(tmp_path, timeout=0.3) as w:
        reply = await raw_request(w.guard_url, b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 100\r\n\r\nabc")
        assert reply.split()[1] == b"408" and w.app.requests == []


async def test_the_web_app_stops_when_events_cannot_be_saved(w):
    async with w.visitor() as visitor:
        w.break_event_saving("NEW.type = 'web.result'")
        reply = await visitor.get("/")
        assert (reply.status_code, reply.text) == (503, "Service unavailable")
        assert len(w.app.requests) == 1  # it ran, but the page was withheld
        w.db.execute("DROP TRIGGER broken")
        w.break_event_saving()
        assert (await visitor.get("/")).status_code == 503
        assert len(w.app.requests) == 1


async def test_a_failing_web_app_reveals_nothing(w):
    await w.stop_app.aclose()
    async with w.visitor() as visitor:
        reply = await visitor.get("/")
    assert (reply.status_code, reply.text) == (502, "Bad gateway")
    assert w.events("web.result")[0]["data"]["failed"] is True


async def test_visitor_limits(tmp_path):
    async with start(tmp_path, requests_per_second=0.001, burst=4, max_request=1_000, max_page=60) as w:
        async with w.visitor("127.0.0.2") as visitor, w.visitor("127.0.0.3") as other:
            assert (await visitor.post("/login", content=b"x" * 1_001)).status_code == 413
            assert (await visitor.get("/")).status_code == 502  # the page is over max_page
            assert (await visitor.get("/products/1")).status_code == 200
            assert (await visitor.get("/products/2")).status_code == 200
            before = len(w.events())
            assert {(await visitor.get("/")).status_code for _ in range(300)} == {429}
            w.refusals.flush()
            assert len(w.events()) - before == 2  # 300 refusals, two saved events
            assert sum(e["data"]["count"] for e in w.events("web.refused") if e["data"]["reason"] == "rate limited") == 300
            assert (await other.get("/products/1")).status_code == 200


async def test_the_servers_refuse_anyone_who_goes_around_igris(w):
    async with httpx2.AsyncClient(trust_env=False) as http:
        for headers in ({}, {"authorization": f"Bearer {w.token}"}, {"x-igris-guard": "guess"}):
            assert (await http.post(w.mcp_url, headers=headers, json={})).status_code == 401
            assert (await http.get(w.app_url, headers=headers)).status_code == 403
    assert w.app.requests == [] and w.mcp.calls == []


# --- parts without a network ---


def test_a_limiter_refills_over_time(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    limiter = RateLimiter(per_second=2, burst=3)
    assert [limiter.allow("a") for _ in range(4)] == [True, True, True, False]
    now[0] += 0.5
    assert [limiter.allow("a"), limiter.allow("a")] == [True, False]
    now[0] += 100
    limiter.forget_idle()
    assert limiter._buckets == {}
    assert [limiter.allow("a") for _ in range(4)] == [True, True, True, False]


def test_tool_decisions(tmp_path):
    db = store.connect(tmp_path / "t.db")
    one, two = {"name": "t", "description": "one"}, {"name": "t", "description": "two"}
    sync_tools(db, [one])
    chosen = db.execute("SELECT definition_hash FROM tools").fetchone()[0]
    with pytest.raises(DecisionRefused):
        decide_tool(db, chosen[:12], approve=True)
    decide_tool(db, chosen, approve=True)
    with pytest.raises(DecisionRefused):
        decide_tool(db, chosen, approve=False)
    assert sync_tools(db, [one]) == {"t": one}
    assert sync_tools(db, [{"description": "one", "name": "t"}]) == {"t": one}  # field order does not matter
    assert sync_tools(db, [one, two]) == {}  # one name, two tools
    assert sync_tools(db, []) == {}
    refused = db.execute("SELECT definition_hash FROM tools WHERE definition LIKE '%two%'").fetchone()[0]
    decide_tool(db, refused, approve=False)
    assert sync_tools(db, [two]) == {}
    with pytest.raises(DecisionRefused):
        decide_tool(db, refused, approve=True)
    db.close()


@pytest.mark.parametrize("value", ["", "short", "has spaces in it 1234", "ünïcode-0123456789"])
def test_igris_does_not_start_without_real_secrets(monkeypatch, tmp_path, value):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("IGRIS_MCP_TOKEN", value)
    monkeypatch.setenv("IGRIS_APP_SECRET", APP_SECRET)
    with pytest.raises(ValueError, match="IGRIS_MCP_TOKEN"):
        Settings.from_env()


def test_secrets_are_not_shown_with_the_settings():
    shown = repr(Settings(mcp_token=MCP_TOKEN, app_secret=APP_SECRET))
    assert MCP_TOKEN not in shown and APP_SECRET not in shown


async def test_stopping_saves_the_last_refusals(tmp_path, monkeypatch):
    port = free_port()
    settings = Settings(
        mcp_token=MCP_TOKEN, app_secret=APP_SECRET, mcp_url=f"http://127.0.0.1:{free_port()}/mcp",
        app_url=f"http://127.0.0.1:{free_port()}",
        proxy_port=port, guard_port=free_port(), console_port=free_port(), database=str(tmp_path / "igris.db"), timeout=0.2,
    )
    monkeypatch.setattr("igris.__main__.UPKEEP_SECONDS", 60)  # so that only stopping can save them
    handlers = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        program = asyncio.create_task(serve(settings))
        async with httpx2.AsyncClient(trust_env=False) as http:
            for _ in range(200):
                try:
                    await http.get(f"http://127.0.0.1:{port}/mcp")
                    break
                except httpx2.ConnectError:
                    await asyncio.sleep(0.02)
            for _ in range(9):
                await http.get(f"http://127.0.0.1:{port}/mcp")
        signal.raise_signal(signal.SIGINT)  # what Ctrl+C does
        await asyncio.wait_for(program, 10)
    finally:
        for number, handler in handlers.items():
            signal.signal(number, handler)
    db = store.connect(tmp_path / "igris.db")
    assert [json.loads(r["data"])["count"] for r in db.execute("SELECT data FROM events ORDER BY id")] == [1, 9]
    db.close()


# --- the real program, started the way a person starts it ---


def test_neither_side_runs_when_the_other_cannot_start(tmp_path):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        env = {
            **os.environ, "PYTHONPATH": str(Path(__file__).parent.parent), "IGRIS_MCP_TOKEN": MCP_TOKEN,
            "IGRIS_APP_SECRET": APP_SECRET, "IGRIS_MCP_URL": f"http://127.0.0.1:{free_port()}/mcp",
            "IGRIS_PROXY_PORT": str(free_port()), "IGRIS_GUARD_PORT": str(taken.getsockname()[1]),
            "IGRIS_CONSOLE_PORT": str(free_port()),
        }
        done = subprocess.run([sys.executable, "-m", "igris", "serve"], cwd=tmp_path, env=env, capture_output=True, timeout=20)
    assert done.returncode != 0


async def test_the_command_line_from_start_to_finish(tmp_path):
    ports = [free_port() for _ in range(4)]
    project = Path(__file__).parent.parent
    env = {
        **os.environ, "PYTHONPATH": str(project), "IGRIS_MCP_TOKEN": MCP_TOKEN, "IGRIS_APP_SECRET": APP_SECRET,
        "IGRIS_MCP_URL": f"http://127.0.0.1:{ports[0]}/mcp", "IGRIS_PROXY_PORT": str(ports[1]),
        "IGRIS_GUARD_PORT": str(ports[2]), "IGRIS_APP_URL": f"http://127.0.0.1:{ports[3]}",
        "IGRIS_CONSOLE_PORT": str(free_port()),
    }

    def igris(*args, fails=False):
        done = subprocess.run([sys.executable, "-m", "igris", *args], cwd=tmp_path, env=env, capture_output=True, text=True)
        assert (done.returncode != 0) == fails, done.stderr
        return done.stdout.strip()

    async with running(LabMcpServer(MCP_TOKEN), ports[0], "on"):
        program = subprocess.Popen(
            [sys.executable, "-m", "igris", "serve"], cwd=tmp_path, env=env, stdout=subprocess.PIPE, text=True,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        try:
            assert "Web guard" in await asyncio.to_thread(program.stdout.readline)
            token = await asyncio.to_thread(igris, "token", "agent-1")
            listed = (await asyncio.to_thread(igris, "tools")).splitlines()
            assert len([line for line in listed if " decoy " in line]) == 3
            listed = [line for line in listed if " decoy " not in line]
            assert [line.split()[0] for line in listed] == ["pending"] * 3
            await asyncio.to_thread(igris, "approve", listed[1].split()[-1])
            w = World()
            w.proxy_url = f"http://127.0.0.1:{ports[1]}/mcp"
            for _ in range(100):  # the line above is printed just before the ports open
                try:
                    socket.create_connection(("127.0.0.1", ports[1]), 0.1).close()
                    break
                except OSError:
                    await asyncio.sleep(0.05)
            async with w.agent(token) as agent:
                names = [t.name for t in (await agent.list_tools()).tools]
                assert len(names) == 4 and "read_document" in names
                assert not (await agent.call_tool("read_document", {"name": "handbook.txt"})).is_error
            assert await asyncio.to_thread(igris, "revoke", "agent-1") == "revoked"
            async with httpx2.AsyncClient(trust_env=False) as http:
                reply = await http.post(w.proxy_url, headers={"authorization": f"Bearer {token}"}, json={})
            assert reply.status_code == 401
            await asyncio.to_thread(igris, "approve", "0" * 64, fails=True)

            async with running(LabWebApp(APP_SECRET), ports[3]):  # decoy pages appear once the web app does
                line = await asyncio.wait_for(asyncio.to_thread(program.stdout.readline), 10)
                assert line.startswith("Decoy pages: /")
                async with httpx2.AsyncClient(trust_env=False) as http:
                    assert (await http.get(f"http://127.0.0.1:{ports[2]}{line.split()[2]}")).status_code == 200

            async with httpx2.AsyncClient(trust_env=False) as http:
                for _ in range(10):
                    await http.post(w.proxy_url, json={})
            program.send_signal(getattr(signal, "CTRL_BREAK_EVENT", signal.SIGTERM))
            assert await asyncio.to_thread(program.wait, 10) == 0
            db = store.connect(tmp_path / "igris.db")
            failed = [json.loads(r["data"]) for r in db.execute("SELECT data FROM events WHERE type = 'auth.failed'")]
            db.close()
            assert sum(f["count"] for f in failed if f["reason"] == "missing") == 10  # nothing lost on stopping
        finally:
            program.kill()
            program.wait(10)
            program.stdout.close()
