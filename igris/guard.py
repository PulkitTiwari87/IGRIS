"""The web guard: records every visit, enforces blocks and forwards to one configured web app."""

import logging
import sqlite3
import time
import uuid

import anyio
import httpx2

from igris.blocks import active_block, normalise
from igris.events import add_event
from igris.limits import Gone, RateLimiter, Refusals, TooLarge, read_body, respond, respond_and_close
from igris.settings import Settings

log = logging.getLogger("igris")

SECRET_HEADER = b"x-igris-guard"
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}  # not TRACE, which would echo our secret
HOP_BY_HOP = {
    b"connection", b"keep-alive", b"proxy-authenticate", b"proxy-authorization", b"proxy-connection", b"te",
    b"trailer", b"transfer-encoding", b"upgrade",
}
# Set by the guard itself, or claims about the visitor that nobody may trust.
NOT_FORWARDED = HOP_BY_HOP | {
    b"host", b"content-length", b"expect", b"forwarded", b"x-forwarded-for", b"x-forwarded-host",
    b"x-forwarded-proto", b"x-forwarded-port", b"x-real-ip", SECRET_HEADER,
}


class WebGuard:
    """An ASGI application. Visitors never learn why a request was refused."""

    def __init__(self, db, settings: Settings, refusals: Refusals):
        self._db, self._settings, self._refusals = db, settings, refusals
        self.limiter = RateLimiter(settings.requests_per_second, settings.burst)
        self._app = httpx2.URL(settings.app_url)
        # The app sees the guard's own address, so that its redirects lead back here. Never the visitor's Host.
        self._host = f"127.0.0.1:{settings.guard_port}".encode()
        # A bare transport: no cookies kept between visitors, no redirects followed, no added headers.
        self._transport = httpx2.AsyncHTTPTransport(trust_env=False)

    async def close(self):
        await self._transport.aclose()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await receive()
            return await send({"type": "websocket.close", "code": 1000})
        try:
            await self._handle(scope, receive, send)
        except sqlite3.Error:
            log.exception("the event store is unavailable")
            await respond(send, 503, "Service unavailable")

    async def _handle(self, scope, receive, send):
        source = normalise(scope["client"][0])  # the connection itself, never a header
        about = {"channel": "web", "source": source}

        async def refuse(status, text, reason):
            self._refusals.add("web.refused", reason, **about)
            await respond(send, status, text)

        if active_block(self._db, source):
            return await refuse(403, "Forbidden", "blocked")
        if not self.limiter.allow(source):
            return await refuse(429, "Too many requests", "rate limited")
        if scope["method"] not in METHODS:
            return await refuse(405, "Method not allowed", "method not allowed")
        path, query = scope["raw_path"], scope["query_string"]
        if not path.startswith(b"/"):  # such as a full address meant for an open proxy
            return await refuse(400, "Bad request", "bad address")
        try:
            body = await read_body(scope, receive, self._settings.max_request, self._settings.timeout)
        except TooLarge:
            self._refusals.add("web.refused", "too large", **about)
            return await respond_and_close(receive, send, 413, "Request too large")
        except Gone:
            return await respond_and_close(receive, send, 408, "Request timeout")

        about["call_id"] = f"w-{uuid.uuid4().hex}"
        agents = [value for name, value in scope["headers"] if name == b"user-agent"]
        # The body, cookies and authorization header are never saved.
        add_event(
            self._db, "web.request", "visitor", **about,
            data={
                "method": scope["method"],
                "path": path.decode("latin-1"),
                "query": query.decode("latin-1"),
                "user_agent": b", ".join(agents).decode("latin-1"),
            },
        )
        started = time.monotonic()
        failure = {}
        try:
            with anyio.fail_after(self._settings.timeout):  # for the whole reply, however slowly it drips
                status, headers, page = await self._forward(scope, path, query, body, source)
        except Exception:
            log.exception("the web app failed")
            failure = {"failed": True}
            status, page = 502, b"Bad gateway"
            headers = [(b"content-type", b"text/plain; charset=utf-8"), (b"content-length", b"11")]
        duration = round((time.monotonic() - started) * 1000)
        add_event(
            self._db, "web.result", "system", **about,
            data={"status": status, "duration_ms": duration, "size": len(page), **failure},
        )
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": page})

    async def _forward(self, scope, path, query, body, source):
        headers = _without(NOT_FORWARDED, scope["headers"])
        headers += [(b"host", self._host), (b"x-forwarded-for", source.encode())]
        headers.append((SECRET_HEADER, self._settings.app_secret.encode()))
        # Raw bytes, because rebuilding an address changes it. The destination host is always the configured one.
        target = path + (b"?" + query if query else b"")
        request = httpx2.Request(
            scope["method"], self._app.copy_with(raw_path=target), headers=headers, content=body or None
        )
        reply = await self._transport.handle_async_request(request)
        try:
            page = b""
            async for part in reply.aiter_raw():
                page += part
                if len(page) > self._settings.max_page:
                    raise TooLarge
        finally:
            await reply.aclose()
        has_no_body = scope["method"] == "HEAD" or reply.status_code in (204, 304)
        kept = _without(HOP_BY_HOP if has_no_body else HOP_BY_HOP | {b"content-length"}, reply.headers.raw)
        if not has_no_body:
            kept.append((b"content-length", str(len(page)).encode()))
        return reply.status_code, kept, page


def _without(names, headers):
    """Drops these headers and any that the Connection header names. x_real_ip counts as x-real-ip."""
    headers = [(name.lower(), value) for name, value in headers]
    listed = {part.strip().lower() for name, value in headers if name == b"connection" for part in value.split(b",")}
    return [(name, value) for name, value in headers if name.replace(b"_", b"-") not in names | listed]

