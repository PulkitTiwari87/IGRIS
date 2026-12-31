"""Agent access tokens issued by IGRIS. Only their hashes are stored."""

import hashlib
import re
import secrets
from datetime import timedelta

from igris import store
from igris.events import add_event


class AccessDenied(Exception):
    """The reason is for the event log. Do not show it to the agent."""

    def __init__(self, reason, agent_id=None):
        super().__init__(reason)
        self.reason = reason
        self.agent_id = agent_id


def _hash(token: str) -> str:
    # A fast hash is enough: the token is 256 random bits, not a guessable password.
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


def issue_token(db, agent_id: str, lifetime: timedelta) -> str:
    """Registers an agent and returns its token. This is the only time the token is available."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", agent_id):
        raise ValueError("an agent ID may contain only lower-case letters, digits and hyphens")
    if lifetime <= timedelta(0):
        raise ValueError("a token must expire in the future")
    token = "igris_" + secrets.token_urlsafe(32)
    created = store.now()
    expires = store.timestamp(created + lifetime)
    with store.transaction(db):
        if db.execute("SELECT 1 FROM agents WHERE id = ?", (agent_id,)).fetchone():
            raise ValueError(f"agent {agent_id!r} already exists; use a new ID")
        db.execute(
            "INSERT INTO agents (id, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (agent_id, _hash(token), store.timestamp(created), expires),
        )
        add_event(db, "token.issued", "analyst", agent_id=agent_id, data={"expires_at": expires})
    return token


def check_token(db, token: str | None) -> str:
    """Returns the agent's ID or raises AccessDenied, which the caller must record."""
    agent = db.execute("SELECT * FROM agents WHERE token_hash = ?", (_hash(token),)).fetchone() if token else None
    if not token:
        reason = "missing"
    elif agent is None:
        reason = "unknown"
    elif agent["revoked_at"]:
        reason = "revoked"
    elif agent["expires_at"] <= store.timestamp(store.now()):
        reason = "expired"
    else:
        return agent["id"]
    raise AccessDenied(reason, agent["id"] if agent else None)


def revoke_token(db, agent_id: str, actor: str, reason: str, incident_id: int | None = None) -> bool:
    """Revokes for good. Returns False if the token was already revoked."""
    with store.transaction(db):
        changed = db.execute(
            "UPDATE agents SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
            (store.timestamp(store.now()), agent_id),
        ).rowcount
        if changed:
            add_event(db, "token.revoked", actor, agent_id=agent_id, incident_id=incident_id, data={"reason": reason})
        elif not db.execute("SELECT 1 FROM agents WHERE id = ?", (agent_id,)).fetchone():
            raise ValueError(f"unknown agent {agent_id!r}")
    return bool(changed)
