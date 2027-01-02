"""The analyst console: pages to review what happened, and the decisions. Routes: docs/API_SPECIFICATION.md.

Every request passes `_answer`, which checks the host name, the origin, the session and the anti-forgery token
before any page or action runs.
"""

import asyncio
import hashlib
import hmac
import inspect
import json
import logging
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from igris import store, wording
from igris.blocks import undo_block
from igris.events import add_event
from igris.explain import Explainer, NoExplanation, newest
from igris.incidents import RULES, DecisionRefused, decide_incident, find_incident, related_incidents, rules_met, timeline
from igris.limits import Gone, RateLimiter, TooLarge, read_body
from igris.settings import CONSOLE_HOST, Settings
from igris.tokens import issue_token, revoke_token
from igris.tools import decide_tool

log = logging.getLogger("igris")

HERE = Path(__file__).parent
COOKIE = "__Host-igris"  # the prefix makes browsers insist on Secure, Path=/ and exactly this host
SESSION_SECONDS = 8 * 3600
LOGINS_PER_MINUTE = 5
MIN_PASSWORD = 12
MAX_FORM = 16 * 1024
EVENTS_SHOWN, EVENTS_SEARCHED = 100, 50_000
ROWS_SHOWN = 200  # in every other list
MAX_TOKEN_HOURS = 720

HEADERS = {
    "content-security-policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'self';"
        " base-uri 'none'; frame-ancestors 'none'"
    ),
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "same-origin",  # "no-referrer" would also hide the Origin that we check
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
    "cache-control": "no-store",
}
FILTERS = {
    "all": ("All", "1"),
    "agents": ("Internal agents", "channel = 'mcp'"),
    "web": ("Web visitors", "channel = 'web'"),
    "decoys": ("Decoys and canaries", "(is_decoy = 1 OR type IN ('canary.issued', 'canary.used'))"),
}


# --- password ---


def _hash_password(password: str, salt: bytes) -> str:
    """Deliberately slow, and needs 128 MB, so that guessing from a stolen database is expensive."""
    key = hashlib.scrypt(password.encode("utf-8", "surrogatepass"), salt=salt, n=2**17, r=8, p=1, maxmem=2**28)
    return f"{salt.hex()}${key.hex()}"


def set_password(db, password: str):
    """Also ends every session, because each one remembers the hash it was started with."""
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"the password must have at least {MIN_PASSWORD} characters")
    db.execute(
        "INSERT OR REPLACE INTO console_password (id, hash) VALUES (1, ?)",
        (_hash_password(password, secrets.token_bytes(16)),),
    )


def _password_hash(db) -> str | None:
    row = db.execute("SELECT hash FROM console_password").fetchone()
    return row["hash"] if row else None


def _matches(password: str, stored: str) -> bool:
    return hmac.compare_digest(_hash_password(password, bytes.fromhex(stored.partition("$")[0])), stored)


@dataclass
class Session:
    password_hash: str
    form_token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    ends: float = field(default_factory=lambda: time.monotonic() + SESSION_SECONDS)


class Problem(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


class Console:
    """An ASGI application, used by one analyst's browser."""

    def __init__(self, db, settings: Settings):
        self._db, self._settings = db, settings
        self._host = f"{CONSOLE_HOST}:{settings.console_port}"
        self._origin = f"http://{self._host}"
        self.explainer = Explainer(db, settings)
        self._sessions: dict[str, Session] = {}
        self._logins = RateLimiter(LOGINS_PER_MINUTE / 60, LOGINS_PER_MINUTE)
        self._hashing = asyncio.Lock()  # one at a time: each needs 128 MB
        environment = Environment(
            loader=FileSystemLoader(HERE / "templates"), autoescape=True, undefined=StrictUndefined,
            trim_blocks=True, lstrip_blocks=True,
        )
        environment.filters |= {"visible": wording.visible, "clock": wording.clock}
        environment.globals |= {"wording": wording, "RULES": RULES, "FILTERS": FILTERS}
        self._template = environment.get_template("pages.html")
        self._files = {
            f"/static/{name}": ((HERE / "static" / name).read_bytes(), kind)
            for name, kind in (("console.css", "text/css"), ("console.js", "text/javascript"))
        }
        number = r"(\d{1,15})"
        self._routes = [(method, re.compile(path), handler) for method, path, handler in (
            ("GET", "/", self._overview),
            ("GET", "/events", self._events),
            ("GET", "/incidents", self._incidents),
            ("GET", f"/incidents/{number}", self._incident),
            ("GET", f"/incidents/{number}/export", self._export),
            ("POST", f"/incidents/{number}/(approve|reject)", self._decide_incident),
            ("POST", f"/incidents/{number}/explain", self._explain),
            ("GET", "/tools", self._tools),
            ("POST", f"/tools/{number}/(approve|reject)", self._decide_tool),
            ("GET", "/agents", self._agents),
            ("POST", "/agents", self._create_agent),
            ("POST", r"/agents/([a-z0-9-]{1,64})/revoke", self._revoke_agent),
            ("GET", "/blocks", self._blocks),
            ("POST", f"/blocks/{number}/undo", self._undo_block),
            ("POST", "/logout", self._logout),
        )]

    # --- the gate ---

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await receive()
            return await send({"type": "websocket.close", "code": 1000})
        request = Request(scope, receive)
        try:
            response = await self._answer(request)
        except Problem as problem:
            response = self._problem(request, problem.status, problem.message)
        except DecisionRefused as refused:
            response = self._problem(request, 409, f"Nothing was changed: {refused}.")
        except sqlite3.Error:
            log.exception("the console could not use the event store")
            response = self._problem(request, 503, "The event store is unavailable. Nothing was changed.")
        for name, value in HEADERS.items():
            response.headers[name] = value
        await response(scope, receive, send)

    async def _answer(self, request: Request) -> Response:
        method, path = request.method, request.url.path
        hosts = request.headers.getlist("host")
        if hosts != [self._host]:
            # Browsers share cookies between all ports of 127.0.0.1, so the console insists on its own name.
            port = self._settings.console_port
            if method == "GET" and hosts in ([f"127.0.0.1:{port}"], [f"localhost:{port}"]):
                return RedirectResponse(self._origin + "/", 307)
            raise Problem(403, "Wrong address.")
        if method not in ("GET", "POST"):
            raise Problem(405, "Method not allowed.")
        # Browsers always say which site sent a form. Another web page, or another local port, is refused.
        if method == "POST" and request.headers.getlist("origin") != [self._origin]:
            raise Problem(403, "This request came from another website, so it was refused.")
        if method == "GET" and path in self._files:
            content, kind = self._files[path]
            return Response(content, media_type=kind)

        session = self._session(request)
        if path == "/login":
            if method == "POST":
                return await self._login(await self._form(request))
            return RedirectResponse("/", 303) if session else self._page(request, "login", error="")
        if session is None:
            if path == "/events":  # asked for by the script, which then reloads the page
                raise Problem(401, "Log in first.")
            return RedirectResponse("/login", 303)
        form = {}
        if method == "POST":
            form = await self._form(request)
            if not hmac.compare_digest(form.get("form_token", "").encode(), session.form_token.encode()):
                raise Problem(403, "This form is no longer valid. Open the page again.")
            if self._session(request) is None:  # logged out while the form arrived
                raise Problem(403, "You are logged out.")
        for allowed, pattern, handler in self._routes:
            if allowed == method and (match := pattern.fullmatch(path)):
                answer = handler(request, *match.groups(), **({"form": form} if method == "POST" else {}))
                return await answer if inspect.isawaitable(answer) else answer
        raise Problem(404, "There is no such page.")

    def _session(self, request) -> Session | None:
        now, current = time.monotonic(), _password_hash(self._db)
        self._sessions = {
            key: s for key, s in self._sessions.items() if s.ends > now and s.password_hash == current
        }
        return self._sessions.get(request.cookies.get(COOKIE, ""))

    async def _form(self, request) -> dict[str, str]:
        try:
            body = await read_body(request.scope, request.receive, MAX_FORM, self._settings.timeout)
            fields = parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True, max_num_fields=20)
        except TooLarge:
            raise Problem(413, "The form is too large.") from None
        except (Gone, ValueError):
            raise Problem(400, "The form could not be read.") from None
        return {name: values[0] for name, values in fields.items()}

    async def _login(self, form) -> Response:
        if not self._logins.allow("login"):  # before hashing, which is expensive
            return self._page(None, "login", 429, error="Too many attempts. Wait a minute, then try again.")
        stored = _password_hash(self._db)
        if stored is None:
            return self._page(None, "login", 401, error="No password is set yet. Run: .venv/Scripts/python -m igris password")
        async with self._hashing:  # in a thread, so that traffic continues
            correct = await asyncio.to_thread(_matches, form.get("password", ""), stored)
        if not correct:
            add_event(self._db, "analyst.login_failed", "system")
            return self._page(None, "login", 401, error="Wrong password.")
        add_event(self._db, "analyst.login", "analyst")  # no record, no session
        key = secrets.token_urlsafe(32)
        self._sessions[key] = Session(stored)
        response = RedirectResponse("/", 303)
        response.set_cookie(COOKIE, key, path="/", secure=True, httponly=True, samesite="strict")
        return response

    def _logout(self, request, form) -> Response:
        self._sessions.pop(request.cookies[COOKIE], None)
        response = RedirectResponse("/login", 303)
        response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
        return response

    # --- pages ---

    def _render(self, request, view: str, **values) -> str:
        session = self._session(request) if request else None
        values |= {"view": view, "form_token": session.form_token if session else ""}
        if session:
            values["to_review"] = self._count("tools WHERE status = 'pending'")
            values["active_blocks"] = self._count("blocks WHERE undone_at IS NULL AND expires_at > ?", self._now())
        return self._template.render(values)

    def _page(self, request, view, status=200, **values) -> Response:
        return HTMLResponse(self._render(request, view, **values), status)

    def _problem(self, request, status, message) -> Response:
        page = re.match(r"/(incidents/\d{1,15}|tools|agents|blocks)\b", request.url.path)
        back = page[0] if page and request.method == "POST" and status != 404 else "/"
        try:
            return self._page(request, "problem", status, message=message, back=back)
        except sqlite3.Error:
            return self._page(None, "problem", status, message=message, back=back)

    def _count(self, where, *values) -> int:
        return self._db.execute(f"SELECT count(*) FROM {where}", values).fetchone()[0]

    def _now(self) -> str:
        return store.timestamp(store.now())

    def _rows(self, query, *values) -> list[dict]:
        return [dict(row) for row in self._db.execute(query, values)]

    def _find(self, table: str, number) -> dict:
        found = self._rows(f"SELECT * FROM {table} WHERE id = ?", number if table == "agents" else int(number))
        if not found:
            raise Problem(404, "There is no such page.")
        return found[0]

    def _latest_events(self, request, after: int) -> dict:
        show = request.query_params.get("show", "all")
        if show not in FILTERS:
            raise Problem(400, "Unknown filter.")
        last = self._db.execute("SELECT coalesce(max(id), 0) FROM events").fetchone()[0]
        events = self._rows(
            f"SELECT * FROM events WHERE id > ? AND id <= ? AND {FILTERS[show][1]} ORDER BY id DESC LIMIT {EVENTS_SHOWN}",
            max(after, last - EVENTS_SEARCHED), last,
        )
        for event in events:
            event["data"] = json.loads(event["data"])
        return {"events": events, "last": last, "show": show, "searched": EVENTS_SEARCHED}

    def _summary(self) -> dict:
        """The left side of the main screen."""
        waiting = "incidents WHERE status = 'awaiting_decision'"
        return {
            "waiting_count": self._count(waiting),
            "waiting": self._incident_rows("i.status = 'awaiting_decision'", 20),
            "new_tools": self._count(
                "tools t WHERE status = 'pending' AND NOT EXISTS"
                " (SELECT 1 FROM incidents WHERE tool_id = t.id AND status = 'awaiting_decision')"
            ),
            "automatic": self._incident_rows(
                "i.status != 'awaiting_decision' AND EXISTS (SELECT 1 FROM events e WHERE e.incident_id = i.id"
                " AND e.type = 'incident.updated' AND e.actor = 'rule' AND json_extract(e.data, '$.field') = 'status')", 5,
            ),
        }

    def _incident_rows(self, where: str, limit: int) -> list[dict]:
        rows = self._rows(
            "SELECT i.*, t.name AS tool, b.id AS block_id, b.expires_at AS blocked_until FROM incidents i"
            " LEFT JOIN tools t ON t.id = i.tool_id"
            " LEFT JOIN blocks b ON b.incident_id = i.id AND b.undone_at IS NULL AND b.expires_at > ?"
            f" WHERE {where} ORDER BY i.id DESC LIMIT {limit}", self._now(),
        )
        for row in rows:
            row["reasons"] = self._reasons(row["id"])
        return rows

    def _reasons(self, incident_id) -> str:
        text = ", then ".join(RULES[rule] for rule in rules_met(self._db, incident_id))
        return text[:1].upper() + text[1:]

    def _overview(self, request) -> Response:
        return self._page(request, "overview", **self._latest_events(request, 0), **self._summary())

    def _events(self, request) -> Response:
        after = request.query_params.get("after", "0")
        if not re.fullmatch(r"\d{1,15}", after, re.ASCII):
            raise Problem(400, "Unknown event number.")
        found = self._latest_events(request, int(after))
        return JSONResponse({
            "last": found["last"],
            "rows": self._render(request, "rows", **found),
            "summary": self._render(request, "summary", **self._summary()),
            "menu": self._render(request, "menu", current="overview"),
        })

    def _incidents(self, request) -> Response:
        return self._page(
            request, "incidents", incidents=self._incident_rows("1", ROWS_SHOWN), total=self._count("incidents")
        )

    def _incident(self, request, number) -> Response:
        self._find("incidents", number)
        incident = self._incident_rows(f"i.id = {int(number)}", 1)[0]
        events = timeline(self._db, incident["id"])
        steps, left_out = wording.story(events)
        agent = self._find("agents", incident["agent_id"]) if incident["agent_id"] else None
        return self._page(
            request, "incident", incident=incident, events=events, steps=steps, left_out=left_out,
            rules=rules_met(self._db, incident["id"]), related=related_incidents(self._db, incident["id"]),
            explanation=json.loads(incident["explanation"]) if incident["explanation"] else None, newest=newest(events),
            can_explain=self.explainer.ask is not None,
            token=self._token_state(agent) if agent else "", minutes=self._settings.block_limits.minutes,
            patterns=[e["data"]["pattern"] for e in events if e["data"].get("rule") in ("R4", "R6") and "pattern" in e["data"]],
        )

    def _token_state(self, agent) -> str:
        if agent["revoked_at"]:
            return "Revoked"
        return "Expired" if agent["expires_at"] <= self._now() else "Valid"

    def _export(self, request, number) -> Response:
        self._find("incidents", number)
        incident = dict(find_incident(self._db, int(number)))
        content = json.dumps({
            "incident": incident, "rules": rules_met(self._db, incident["id"]),
            "related_incidents": related_incidents(self._db, incident["id"]), "events": timeline(self._db, incident["id"]),
        }, indent=2)
        return Response(content, media_type="application/json", headers={
            "content-disposition": f'attachment; filename="igris-incident-{incident["id"]}.json"'
        })

    def _tools(self, request) -> Response:
        tools = self._rows(f"SELECT * FROM tools ORDER BY status != 'pending', name, id DESC LIMIT {ROWS_SHOWN}")
        for tool in tools:
            earlier = None
            if tool["status"] == "pending":
                # What this name last stood for with an analyst's approval.
                earlier = self._db.execute(
                    "SELECT definition, status FROM tools WHERE name = ? AND id != ? AND status IN ('approved', 'replaced')"
                    " AND is_decoy = 0 ORDER BY status = 'approved' DESC, decided_at DESC LIMIT 1", (tool["name"], tool["id"]),
                ).fetchone()
            tool["taken"] = bool(earlier and earlier["status"] == "approved")
            tool["changed"] = earlier is not None
            tool["view"] = wording.definition_view(
                json.loads(tool["definition"]), json.loads(earlier["definition"]) if earlier else None
            )
        tools.sort(key=lambda tool: tool["status"] == "pending" and not tool["changed"])  # changed ones first
        tools.sort(key=lambda tool: tool["status"] != "pending")
        return self._page(request, "tools", tools=tools, total=self._count("tools"))

    def _agents(self, request) -> Response:
        agents = self._rows(f"SELECT * FROM agents ORDER BY created_at DESC LIMIT {ROWS_SHOWN}")
        for agent in agents:
            agent["state"] = self._token_state(agent)
        return self._page(
            request, "agents", agents=agents, total=self._count("agents"), new_agent=None, new_token=None
        )

    def _blocks(self, request) -> Response:
        blocks = self._rows(f"SELECT * FROM blocks ORDER BY id DESC LIMIT {ROWS_SHOWN}")
        now = self._now()
        for block in blocks:
            block["state"] = "undone" if block["undone_at"] else "active" if block["expires_at"] > now else "ended"
        return self._page(request, "blocks", blocks=blocks, total=self._count("blocks"))

    # --- actions ---

    def _decide_incident(self, request, number, choice, form) -> Response:
        self._find("incidents", number)
        approve, note = choice == "approve", form.get("note", "")
        if not approve and not note.strip():
            raise Problem(400, "Write a short note to reject, so that others know why. Nothing was changed.")
        decide_incident(self._db, int(number), approve=approve, note=note, limits=self._settings.block_limits)
        return RedirectResponse(f"/incidents/{int(number)}", 303)

    async def _explain(self, request, number, form) -> Response:
        self._find("incidents", number)
        try:
            await self.explainer.explain(int(number))
        except NoExplanation as reason:
            raise Problem(502, f"No explanation: {reason}. The incident was not changed.") from None
        return RedirectResponse(f"/incidents/{int(number)}#explanation", 303)

    def _decide_tool(self, request, number, choice, form) -> Response:
        # The hash names exactly the definition that was on the screen.
        if self._find("tools", number)["definition_hash"] != form.get("definition_hash"):
            raise Problem(409, "This is not the definition that was shown. Nothing was changed.")
        decide_tool(self._db, form["definition_hash"], approve=choice == "approve")
        return RedirectResponse("/tools", 303)

    def _create_agent(self, request, form) -> Response:
        hours = form.get("expires_in_hours", "")
        if not re.fullmatch(r"\d{1,4}", hours, re.ASCII) or not 1 <= int(hours) <= MAX_TOKEN_HOURS:
            raise Problem(400, f"A token may last from 1 to {MAX_TOKEN_HOURS} hours.")
        name = form.get("id", "")
        try:
            token = issue_token(self._db, name, timedelta(hours=int(hours)))
        except ValueError as error:
            raise Problem(400, f"The agent was not created: {error}.") from None
        # In this reply only: never in an address, a cookie or the event store.
        return self._page(request, "agents", agents=[], total=0, new_agent=name, new_token=token)

    def _revoke_agent(self, request, name, form) -> Response:
        self._find("agents", name)
        if not form.get("reason", "").strip():
            raise Problem(400, "Give a reason for revoking the token. Nothing was changed.")
        if not revoke_token(self._db, name, "analyst", form["reason"]):
            raise Problem(409, "This token was already revoked.")
        return RedirectResponse("/agents", 303)

    def _undo_block(self, request, number, form) -> Response:
        self._find("blocks", number)
        if not undo_block(self._db, int(number), form.get("note", "")):
            raise Problem(409, "This block has already ended.")
        return RedirectResponse("/blocks", 303)
