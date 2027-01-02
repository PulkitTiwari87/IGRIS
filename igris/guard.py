"""The web guard: records every visit, enforces blocks and forwards to one configured web app."""

import base64
import logging
import re
import sqlite3
import time
import uuid
from email.utils import formatdate
from urllib.parse import unquote_to_bytes

import anyio
import httpx2

from igris import store
from igris.blocks import active_block, normalise
from igris.canaries import find_canaries
from igris.decoys import ADMIN, issue_canary, web_page, web_paths
from igris.events import add_event
from igris.incidents import canary_used_by_visitor, web_pattern
from igris.limits import Gone, RateLimiter, Refusals, TooLarge, read_body, respond, respond_and_close
from igris.patterns import Patterns
from igris.settings import CONSOLE_HOST, Settings

log = logging.getLogger("igris")

SECRET_HEADER = b"x-igris-guard"
PAGES_OF_EACH_KIND = 2  # fewer if the web app uses most of the possible paths
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}  # not TRACE, which would echo our secret
HOP_BY_HOP = {
    b"connection", b"keep-alive", b"proxy-authenticate", b"proxy-authorization", b"proxy-connection", b"te",
    b"trailer", b"transfer-encoding", b"upgrade",
}
# Ask a server behind a proxy for another page, or to trust the visitor as if local. Attack tools send them.
REWRITE_HEADERS = {b"x-original-url", b"x-rewrite-url", b"x-custom-ip-authorization"}
# Never forwarded: set by the guard itself, or claims about the visitor that nobody may trust.
NOT_FORWARDED = HOP_BY_HOP | REWRITE_HEADERS | {
    b"host", b"content-length", b"expect", b"forwarded", b"x-forwarded-for", b"x-forwarded-host",
    b"x-forwarded-proto", b"x-forwarded-port", b"x-real-ip", SECRET_HEADER,
}
# Describe one particular page, so decoy pages do not copy them from the web app.
ABOUT_ONE_PAGE = {
    b"content-type", b"content-length", b"content-encoding", b"content-language", b"set-cookie", b"etag",
    b"last-modified", b"vary",
}


# A JSON text may write any character as an escape, such as \u005f for _. Every character of a canary is ASCII.
_JSON_ESCAPE = re.compile(rb"\\u00([0-7][0-9a-fA-F])")


def _decoded(raw: bytes) -> bytes:
    """With percent and JSON escapes undone, so that a canary written with them is still found."""
    return _JSON_ESCAPE.sub(lambda escape: bytes([int(escape[1], 16)]), unquote_to_bytes(raw))


class NoFreePath(Exception):
    """The web app answers every path that a decoy could use."""


class WebGuard:
    """An ASGI application. Visitors never learn why a request was refused."""

    def __init__(self, db, settings: Settings, refusals: Refusals):
        self._db, self._settings, self._refusals = db, settings, refusals
        self.limiter = RateLimiter(settings.requests_per_second, settings.burst)
        self.patterns = Patterns(settings.pattern_limits)
        self._app = httpx2.URL(settings.app_url)
        # Written the way a visitor's path is compared, so that "/log%20in" and "/log in" mean the same.
        self._logins = {unquote_to_bytes(path).decode("latin-1") for path in settings.login_paths}
        # The app sees the guard's own address, so that its redirects lead back here. Never the visitor's Host.
        self._host = f"127.0.0.1:{settings.guard_port}".encode()
        # A bare transport: no cookies kept between visitors, no redirects followed, no added headers.
        self._transport = httpx2.AsyncHTTPTransport(trust_env=False)
        self._own_origins = {f"http://{name}:{settings.guard_port}".encode() for name in ("127.0.0.1", "localhost")}
        self.decoys: dict[str, str] | None = None  # path to kind; None until choose_decoys() has succeeded
        self._usual_headers = []  # what the web app sends with every page

    async def close(self):
        await self._transport.aclose()

    async def choose_decoys(self):
        """Places the decoys on paths that the web app does not use, by asking the app."""
        chosen = {}
        with anyio.fail_after(min(2, self._settings.timeout)):
            for kind, paths in web_paths(self._settings.app_secret).items():
                placed = 0
                for path in paths:
                    ask = {"method": "GET", "headers": []}
                    status, headers, _ = await self._forward(ask, path.encode(), b"", b"", "127.0.0.1")
                    if status >= 500:
                        raise ConnectionError(f"the web app answered {status}")
                    if status == 404:
                        chosen[path] = kind
                        placed += 1
                        if placed == PAGES_OF_EACH_KIND:
                            break
                if not placed:
                    raise NoFreePath(f"the web app uses every possible path for a decoy {kind}")
        self._usual_headers = [(name, value) for name, value in headers if name not in ABOUT_ONE_PAGE]
        self.decoys = chosen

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
        self.patterns.arrived(source)
        if not self.limiter.allow(source):
            return await refuse(429, "Too many requests", "rate limited")
        if scope["method"] not in METHODS:
            self.patterns.failed(source)
            return await refuse(405, "Method not allowed", "method not allowed")
        path, query = scope["raw_path"], scope["query_string"]
        # A full address, meant for an open proxy, or the console's name, for which a browser would send its login.
        names = [value.lower().partition(b":")[0] for name, value in scope["headers"] if name == b"host"]
        if not path.startswith(b"/") or CONSOLE_HOST.encode() in names:
            self.patterns.failed(source)
            return await refuse(400, "Bad request", "bad address")
        try:
            body = await read_body(scope, receive, self._settings.max_request, self._settings.timeout)
        except TooLarge:
            self._refusals.add("web.refused", "too large", **about)
            return await respond_and_close(receive, send, 413, "Request too large")
        except Gone:
            return await respond_and_close(receive, send, 408, "Request timeout")
        if active_block(self._db, source):  # since the request began to arrive
            return await refuse(403, "Forbidden", "blocked")

        plain_path = unquote_to_bytes(path).decode("latin-1")
        decoy = (self.decoys or {}).get(plain_path)
        is_login = scope["method"] == "POST" and (plain_path in self._logins or decoy == ADMIN)
        used, found = self._canaries(scope, path, query, body, is_login)
        about |= {"call_id": f"w-{uuid.uuid4().hex}", "is_decoy": decoy is not None}
        agents = [value for name, value in scope["headers"] if name == b"user-agent"]
        rewrites = sorted(REWRITE_HEADERS & {name.lower().replace(b"_", b"-") for name, _ in scope["headers"]})

        def shown(raw):
            # An encoded canary would not be recognised and hidden when the event is saved.
            return (_decoded(raw) if found else raw).decode("latin-1")

        another_site = self._from_another_site(scope)
        self.patterns.visited(source, path, query, decoy, another_site=another_site)
        with store.transaction(self._db):
            # The body, cookies and authorization header are never saved.
            request = add_event(
                self._db, "web.request", "visitor", **about,
                data={
                    "method": scope["method"],
                    "path": shown(path),
                    "query": shown(query),
                    "user_agent": shown(b", ".join(agents)),
                    **({"decoy": decoy} if decoy else {}),
                    # Anyone can send these headers, so they are evidence for a person and never switch a rule off.
                    **({"from_another_site": True} if another_site else {}),
                    # The names only. They are not forwarded, and no rule counts them.
                    **({"rewrite_headers": [name.decode() for name in rewrites]} if rewrites else {}),
                },
            )
            self._check_patterns(source, request)
        if found or (is_login and another_site):
            return await self._stop(scope, send, about, request, used, found)
        started = time.monotonic()
        failure = {}
        try:
            if decoy:
                status, headers, page = self._decoy_page(scope["method"], plain_path, decoy, about)
            else:
                with anyio.fail_after(self._settings.timeout):  # for the whole reply, however slowly it drips
                    status, headers, page = await self._forward(scope, path, query, body, source)
        except sqlite3.Error:
            raise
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
        if 400 <= status < 500:  # not 5xx: a broken web app is not the visitor's doing
            self.patterns.failed(source)
            if status == 404:  # any other reply may mean that the page exists
                self.patterns.missing(source, path)
            self._check_patterns(source, request)
        if active_block(self._db, source):  # since the request was forwarded
            return await refuse(403, "Forbidden", "blocked")
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": page})

    def _check_patterns(self, source, request):
        for rule, pattern in self.patterns.exceeded(source):
            web_pattern(self._db, source, request, rule, pattern)

    def _canaries(self, scope, path, query, body, is_login):
        """Returns (canaries used to log in, canaries found anywhere)."""
        logins = [value for name, value in scope["headers"] if name == b"authorization"]
        for value in list(logins):
            kind, _, encoded = value.partition(b" ")
            if kind.lower() == b"basic":
                try:
                    logins.append(base64.b64decode(encoded))
                except ValueError:
                    pass
        others = [path, query, *(value for _, value in scope["headers"])]
        (logins if is_login else others).append(body)  # searched once only: it can be large

        def find(parts):
            parts = parts + [_decoded(part) for part in parts if b"%" in part or b"\\u" in part]
            return find_canaries(self._db, b"\n".join(parts).decode("latin-1"))

        used = find(logins)
        return used, used + [canary for canary in find(others) if canary not in used]

    def _from_another_site(self, scope) -> bool:
        """Whether a browser says that another website caused this request. The visitor may not know about it."""
        for name, value in scope["headers"]:
            if name == b"origin" and value.lower() not in self._own_origins:
                return True
            if name == b"sec-fetch-site" and value.lower() in (b"cross-site", b"same-site"):
                return True
        return False

    async def _stop(self, scope, send, about, request, used, found):
        """Refuses a request with a canary, or a login from another site. Neither reaches the web app."""
        tricked = self._from_another_site(scope) and (used or not found)
        reason = "cross-site login" if tricked else "canary found"
        counts = used and not tricked
        self.patterns.failed(about["source"])
        with store.transaction(self._db):
            incident_id = None
            if counts:
                limits = self._settings.block_limits
                incident_id = canary_used_by_visitor(self._db, trigger=request, canaries=used, limits=limits, **about)
            else:
                self._check_patterns(about["source"], request)
            data = {"reason": reason, "count": 1}
            if found:
                data["canary_ids"] = [canary["id"] for canary in found]
            add_event(self._db, "web.refused", "system", **about, incident_id=incident_id, data=data)
        if not counts:
            return await respond(send, 403, "Forbidden")
        status, text = self._settings.login_failed
        await self._send_own(send, status, "text/plain; charset=utf-8", text.encode())

    def _decoy_page(self, method, path, kind, about):
        allowed = ("GET", "HEAD", "POST") if kind == ADMIN else ("GET", "HEAD")
        if method not in allowed:
            page = b"Method Not Allowed"
            extra = [(b"allow", ", ".join(allowed).encode())]
            return 405, self._own_headers("text/plain; charset=utf-8", page) + extra, page
        if method == "POST":
            status, text = self._settings.login_failed
            return status, self._own_headers("text/plain; charset=utf-8", text.encode()), text.encode()
        canary = "x" * 31  # as long as a real one; nobody receives it
        if method == "GET" and kind != ADMIN:
            canary = issue_canary(self._db, self._settings.app_secret, **about)
        content_type, text = web_page(self._settings.app_secret, kind, path, canary)
        return 200, self._own_headers(content_type, text.encode()), text.encode()

    def _own_headers(self, content_type: str, page: bytes):
        """The headers that the web app itself would send, so that our pages do not stand out."""
        now = formatdate(usegmt=True).encode()
        usual = [(name, now if name == b"date" else value) for name, value in self._usual_headers]
        return [*usual, (b"content-type", content_type.encode()), (b"content-length", str(len(page)).encode())]

    async def _send_own(self, send, status, content_type, page):
        await send({"type": "http.response.start", "status": status, "headers": self._own_headers(content_type, page)})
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

