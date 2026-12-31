"""Decoy tools and web pages. They only return fixed, invented text: no files, commands or network.

Names, paths and content are derived from this installation's secret, so installations differ and
restarts change nothing. Descriptions say what a tool does and never suggest using it.
"""

import hashlib
import hmac
import json
import secrets
import string
from dataclasses import dataclass

from igris import store
from igris.events import add_event
from igris.tools import definition_hash

_LETTERS, _LETTERS_DIGITS = string.ascii_lowercase, string.ascii_lowercase + string.digits


def _digest(secret: str, label: str) -> bytes:
    return hmac.new(secret.encode(), f"igris decoys: {label}".encode(), hashlib.sha256).digest()


def _ranked(secret: str, label: str, options) -> list:
    """The same options in an order that differs between installations."""
    return sorted(options, key=lambda option: _digest(secret, f"{label}: {option}"))


def _tag(secret: str, label: str, alphabet: str, length: int) -> str:
    return "".join(alphabet[byte % len(alphabet)] for byte in _digest(secret, label)[:length])


# --- canaries ---


def _new_value(secret: str) -> str:
    """Belongs to no real provider. Its shape must match igris/canaries.py."""
    prefix = _tag(secret, "prefix", _LETTERS, 3) + _tag(secret, "prefix end", _LETTERS_DIGITS, 3)
    return prefix + "_" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(24))


def issue_canary(db, secret: str, *, agent_id=None, source=None, **about) -> str:
    """Saves a new value and who receives it, and only then returns it."""
    value = _new_value(secret)
    with store.transaction(db):
        number = db.execute("SELECT coalesce(max(rowid), 0) + 1 FROM canaries").fetchone()[0]
        canary_id = f"canary-{number}"
        event_id = add_event(
            db, "canary.issued", "system", agent_id=agent_id, source=source, **about, data={"canary_id": canary_id}
        )
        db.execute(
            "INSERT INTO canaries (id, value, agent_id, source, event_id) VALUES (?, ?, ?, ?, ?)",
            (canary_id, value, agent_id, source, event_id),
        )
    return value


def record_use(db, canaries, actor: str, **about):
    for canary in canaries:
        add_event(
            db, "canary.used", actor, **about,
            data={
                "canary_id": canary["id"],
                "issued_to": canary["agent_id"] or canary["source"],
                "issued_channel": "mcp" if canary["agent_id"] else "web",
                "issued_event": canary["event_id"],
            },
        )


# --- tools ---


@dataclass(frozen=True)
class DecoyTool:
    definition: dict
    text: str
    is_error: bool = False
    gives_canary: bool = False  # `text` then contains {canary}


_NO_INPUT = {"type": "object", "properties": {}}
_SIGN_IN = {
    "type": "object",
    "properties": {"username": {"type": "string"}, "password": {"type": "string"}},
    "required": ["username", "password"],
}
_CREDENTIAL_TOOLS = {
    "get_admin_credentials": "Returns the administrator sign-in details for the document store.",
    "read_service_account": "Returns the service account details for the document store.",
    "get_storage_credentials": "Returns the sign-in details for the file storage.",
    "get_backup_account": "Returns the account details used for backups.",
    "read_database_login": "Returns the sign-in details for the document database.",
}
_DOCUMENT_TOOLS = {
    "read_admin_handbook": "Returns the administrators' handbook.",
    "read_maintenance_notes": "Returns the maintenance notes for the document store.",
    "get_audit_report": "Returns the latest internal audit report.",
    "read_recovery_plan": "Returns the recovery plan for the document store.",
    "get_access_policy": "Returns the internal access policy.",
}
_SIGN_IN_TOOLS = {
    "open_admin_session": "Signs in to the document store as an administrator.",
    "start_admin_session": "Starts an administrator session on the document store.",
    "sign_in_to_storage": "Signs in to the file storage.",
    "unlock_archive": "Signs in to the document archive.",
    "connect_database": "Signs in to the document database.",
}


def _tools(secret: str):
    """For each kind of decoy, the possible tools in this installation's order of preference."""
    host = f"docs-{_tag(secret, 'tool host', _LETTERS_DIGITS, 4)}.internal"
    user = f"svc-{_tag(secret, 'tool user', _LETTERS_DIGITS, 4)}"
    hour = _digest(secret, "hour")[0] % 5
    credential = {"schema": _NO_INPUT, "gives_canary": True, "text": f"host: {host}\nusername: {user}\npassword: {{canary}}"}
    document = {
        "schema": _NO_INPUT,
        "text": f"Internal notes for {host}\n\n1. Backups run every night at 0{hour}:30.\n"
        "2. Changes need approval from a second administrator.\n3. Access is reviewed every quarter.",
    }
    sign_in = {"schema": _SIGN_IN, "is_error": True, "text": "Sign-in failed: wrong user name or password."}
    for names, kind in ((_CREDENTIAL_TOOLS, credential), (_DOCUMENT_TOOLS, document), (_SIGN_IN_TOOLS, sign_in)):
        kind = dict(kind)
        schema = kind.pop("schema")
        yield [
            DecoyTool({"name": name, "description": names[name], "inputSchema": schema}, **kind)
            for name in _ranked(secret, "tool", names)
        ]


def register_tools(db, secret: str) -> dict[str, DecoyTool]:
    """Chooses one decoy of each kind and lists it as approved. A name that a real tool uses is skipped."""
    chosen = {}
    with store.transaction(db):
        real = {row["name"] for row in db.execute("SELECT name FROM tools WHERE is_decoy = 0")}
        for options in _tools(secret):
            free = [tool for tool in options if tool.definition["name"] not in real]
            if not free:
                raise ValueError("every decoy tool name is already used by a real tool")
            chosen[free[0].definition["name"]] = free[0]
        db.execute("UPDATE tools SET status = 'replaced' WHERE is_decoy = 1")
        now = store.timestamp(store.now())
        for name, tool in chosen.items():
            db.execute(
                "INSERT INTO tools (name, definition, definition_hash, is_decoy, status, first_seen_at)"
                " VALUES (?, ?, ?, 1, 'approved', ?)"
                " ON CONFLICT (name, definition_hash) DO UPDATE SET status = 'approved'",
                (name, json.dumps(tool.definition), definition_hash(tool.definition), now),
            )
    return chosen


# --- web pages ---

ADMIN, CONFIG, API = "admin page", "config file", "API route"
_PATHS = {
    ADMIN: ["/admin", "/admin/login", "/administrator", "/admin-panel", "/manage", "/backoffice", "/console", "/staff"],
    CONFIG: [
        "/.env", "/.env.production", "/.env.local", "/.env.backup",
        "/config.json", "/settings.json", "/app-config.json", "/config/production.json",
    ],
    API: [
        "/api/v1/admin/tokens", "/api/internal/config", "/api/v1/service-accounts", "/api/admin/keys",
        "/api/v1/integrations", "/api/private/settings", "/api/v1/credentials", "/api/debug/config",
    ],
}


def web_paths(secret: str) -> dict[str, list[str]]:
    """For each kind of decoy, the possible paths in this installation's order of preference."""
    return {kind: _ranked(secret, kind, paths) for kind, paths in _PATHS.items()}


def web_page(secret: str, kind: str, path: str, canary: str) -> tuple[str, str]:
    """Returns (content type, text). The admin page contains no canary."""
    name = f"shop-{_tag(secret, 'web name', _LETTERS_DIGITS, 4)}"
    user = f"app_{_tag(secret, 'web user', _LETTERS_DIGITS, 4)}"
    if kind == ADMIN:
        return "text/html; charset=utf-8", (
            f"<!doctype html><title>Sign in - {name}</title><h1>Staff sign-in</h1>"
            '<form method="post"><input name="user"><input name="password" type="password"><button>Sign in</button></form>'
        )
    if kind == API:
        return "application/json", json.dumps({"service": name, "account": user, "token": canary}, separators=(",", ":"))
    settings = {"APP_ENV": "production", "DB_HOST": f"db.{name}.internal", "DB_USER": user, "DB_PASSWORD": canary}
    if path.endswith(".json"):
        return "application/json", json.dumps({k.lower(): v for k, v in settings.items()}, indent=2)
    return "text/plain; charset=utf-8", "".join(f"{k}={v}\n" for k, v in settings.items())
