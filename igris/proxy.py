"""The MCP proxy: checks the agent, records every call and forwards only approved tools."""

import json
import logging
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager, nullcontext

import anyio
import httpx2
from mcp import MCPError, types
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.lowlevel import Server
from mcp.types import INTERNAL_ERROR, SERVER_INFO_META_KEY

from igris import store
from igris.canaries import all_text, find_canaries
from igris.decoys import issue_canary, register_tools
from igris.events import add_event
from igris.incidents import canary_used_by_agent, decoy_called
from igris.limits import Gone, RateLimiter, Refusals, TooLarge, read_body, replay, respond, respond_and_close
from igris.settings import Settings
from igris.tokens import AccessDenied, check_token
from igris.tools import approved_schema, refusal_reason, sync_tools

log = logging.getLogger("igris")
MAX_TOOL_PAGES = 20


def _error(text) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=True)


def _dump(model) -> dict:
    return model.model_dump(mode="json", by_alias=True, exclude_none=True)


class McpProxy:
    """An ASGI application. Agents never learn why a request was refused."""

    def __init__(self, db, settings: Settings, refusals: Refusals):
        self._db, self._settings, self._refusals = db, settings, refusals
        self.limiter = RateLimiter(settings.requests_per_second, settings.burst)
        self._http = httpx2.AsyncClient(
            headers={"authorization": f"Bearer {settings.mcp_token}"}, timeout=settings.timeout, trust_env=False,
            transport=_LimitedTransport(max(4 * settings.max_result, 1024 * 1024)),
        )
        self.decoys = register_tools(db, settings.app_secret)
        server = Server(
            "mcp-gateway",
            on_list_tools=self._list_tools,
            on_call_tool=self._call_tool,
            # Without this the SDK would list all tools again before every call.
            get_tool_input_schema=lambda name: approved_schema(db, name),
        )
        self._app = server.streamable_http_app(json_response=True, stateless_http=True)

    async def prepare(self):
        """Call once at the start: decoys then avoid the names of the real server's tools."""
        await self.refresh_tools()
        self.decoys = register_tools(self._db, self._settings.app_secret)

    async def close(self):
        await self._http.aclose()

    # --- every HTTP request ---

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self._app(scope, receive, send)
        try:
            agent_id = self._agent(scope)
            if agent_id is None:
                return await respond(send, 401, "Unauthorized", (b"www-authenticate", b"Bearer"))
            about = {"channel": "mcp", "agent_id": agent_id}
            if not self.limiter.allow(agent_id):
                self._refusals.add("tool.refused", "rate limited", **about)
                return await respond(send, 429, "Too many requests")
            try:
                body = await read_body(scope, receive, self._settings.max_request, self._settings.timeout)
            except TooLarge:
                self._refusals.add("tool.refused", "too large", **about)
                return await respond_and_close(receive, send, 413, "Request too large")
            except Gone:
                return await respond_and_close(receive, send, 408, "Request timeout")
        except sqlite3.Error:
            log.exception("the event store is unavailable")
            return await respond(send, 503, "Service unavailable")
        await self._app({**scope, "igris.agent_id": agent_id, "igris.token": _token(scope)}, replay(body, receive), send)

    def _agent(self, scope) -> str | None:
        return self._check(_token(scope))

    def _check(self, token) -> str | None:
        try:
            return check_token(self._db, token)
        except AccessDenied as denied:
            self._refusals.add("auth.failed", denied.reason, channel="mcp", agent_id=denied.agent_id)
            return None

    # --- MCP operations ---

    async def _list_tools(self, ctx, params) -> types.ListToolsResult:
        scope = ctx.request.scope
        try:
            tools = await self.refresh_tools()
            tools |= {name: decoy.definition for name, decoy in self.decoys.items()}
            client = ctx.session.client_params.client_info if ctx.session.client_params else None
            add_event(
                self._db, "tools.listed", "agent", channel="mcp", agent_id=scope["igris.agent_id"],
                data={
                    "count": len(tools),
                    "client_name": client.name if client else None,
                    "client_version": client.version if client else None,
                },
            )
            if self._check(scope["igris.token"]) is None:
                raise MCPError(INTERNAL_ERROR, "Service unavailable")
        except MCPError:
            raise
        except Exception:  # the event store or the real server
            log.exception("could not list tools")
            raise MCPError(INTERNAL_ERROR, "Service unavailable") from None
        return types.ListToolsResult(tools=[types.Tool.model_validate(tools[name]) for name in sorted(tools)])

    async def _call_tool(self, ctx, params) -> types.CallToolResult:
        scope = ctx.request.scope
        about = {
            "channel": "mcp", "agent_id": scope["igris.agent_id"], "call_id": f"c-{uuid.uuid4().hex}",
            "tool": params.name, "is_decoy": params.name in self.decoys,
        }
        try:
            # First of all, so that even a refused or failed attempt leaves its evidence.
            found = find_canaries(self._db, all_text([params.name, params.arguments]))
            with store.transaction(self._db):
                call = add_event(self._db, "tool.call", "agent", **about, data={"arguments": params.arguments or {}})
                if about["is_decoy"] and not found:
                    decoy_called(self._db, about["agent_id"], call, params.name)
            if found:
                with store.transaction(self._db):
                    incident_id = canary_used_by_agent(self._db, trigger=call, canaries=found, **about)
                    add_event(
                        self._db, "tool.refused", "system", **about, incident_id=incident_id,
                        data={"reason": "canary found"},
                    )
                return _error("Tool unavailable")
            started = time.monotonic()
            status, result, content = await self._answer(params, about, scope["igris.token"])
            if status == "refused":
                reason = content.get("reason") or refusal_reason(self._db, params.name)
                add_event(self._db, "tool.refused", "system", **about, data={"reason": reason})
                return result
            duration = round((time.monotonic() - started) * 1000)
            add_event(
                self._db, "tool.result", "system", **about,
                data={"status": status, "duration_ms": duration, **content},
            )
            # The token may have been revoked while the tool was working.
            if self._check(scope["igris.token"]) is None:
                return _error("Tool unavailable")
            return result
        except Exception:  # whatever it was, the event may be missing, so the result is withheld
            log.exception("could not complete or record a tool call")
            return _error("Service unavailable")

    async def _answer(self, params, about, token) -> tuple[str, types.CallToolResult, dict]:
        """Returns (status, what the agent gets, what the event gets)."""
        try:
            async with self._server() as server:  # one session for the check and the call
                tools = await self.refresh_tools(server)  # for decoys too, so that they fail and wait like real tools
                if self._check(token) is None:  # revoked since the request arrived, perhaps by a parallel call
                    return "refused", _error("Tool unavailable"), {"reason": "token no longer valid"}
                if decoy := self.decoys.get(params.name):
                    return self._answer_as_decoy(decoy, about)
                if params.name not in tools:
                    return "refused", _error("Tool unavailable"), {}
                result = await server.call_tool(params.name, params.arguments)
        except sqlite3.Error:
            raise
        except Exception:
            log.exception("the real MCP server failed")
            return "failed", _error("Tool failed"), {}
        # The SDK adds the real server's identity here; the agent must not see it.
        meta = {k: v for k, v in (result.meta or {}).items() if k != SERVER_INFO_META_KEY}
        result = result.model_copy(update={"meta": meta or None})
        raw = _dump(result)
        if len(json.dumps(raw)) > self._settings.max_result:
            return "too large", _error("Tool failed"), {}
        content = {"content": raw.get("content", [])}
        if "structuredContent" in raw:
            content["structured"] = raw["structuredContent"]
        return ("error" if result.is_error else "ok"), result, content

    def _answer_as_decoy(self, decoy, about):
        """Fixed text. The arguments are not even looked at."""
        text = decoy.text
        if decoy.gives_canary:
            text = text.format(canary=issue_canary(self._db, self._settings.app_secret, **about))
        result = types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=decoy.is_error)
        return ("error" if decoy.is_error else "ok"), result, {"content": _dump(result)["content"]}

    # --- the real MCP server ---

    @asynccontextmanager
    async def _server(self):
        """A fresh connection each time: agents share no state, and a restarted server does no harm."""
        failure = None
        with anyio.fail_after(self._settings.timeout):
            transport = streamable_http_client(self._settings.mcp_url, http_client=self._http)
            async with Client(transport, cache=None, validate_tool_results=False) as client:
                try:
                    yield client
                except Exception as error:
                    failure = error
        # Raised outside the connection, whose task group would wrap a database error.
        if failure:
            raise failure

    async def refresh_tools(self, server=None) -> dict[str, dict]:
        """Asks the real server for its tools, records changes and returns the approved ones."""
        definitions, cursor = [], None
        async with nullcontext(server) if server else self._server() as server:
            for _ in range(MAX_TOOL_PAGES):
                page = await server.list_tools(cursor=cursor, cache_mode="bypass")
                definitions += [_dump(tool) for tool in page.tools]
                cursor = page.next_cursor
                if not cursor:
                    break
            if cursor:
                raise ValueError("the MCP server offers too many tools")
            return sync_tools(self._db, definitions)


class _LimitedTransport(httpx2.AsyncHTTPTransport):
    """Stops reading a reply that is far too large, before it fills the memory."""

    def __init__(self, limit: int):
        super().__init__(trust_env=False)
        self._limit = limit

    async def handle_async_request(self, request):
        reply = await super().handle_async_request(request)
        reply.stream = _LimitedStream(reply.stream, self._limit)
        return reply


class _LimitedStream(httpx2.AsyncByteStream):
    def __init__(self, stream, limit: int):
        self._stream, self._limit = stream, limit

    async def __aiter__(self):
        size = 0
        async for part in self._stream:
            size += len(part)
            if size > self._limit:
                raise httpx2.ReadError("the reply is too large")
            yield part

    async def aclose(self):
        await self._stream.aclose()


def _token(scope) -> str | None:
    values = [value for name, value in scope["headers"] if name == b"authorization"]
    if len(values) != 1:
        return None
    kind, _, token = values[0].decode("latin-1").partition(" ")
    return token.strip() if kind.lower() == "bearer" else None
