"""Request limits shared by the MCP proxy and the web guard."""

import asyncio
import time

from igris.events import add_event


class TooLarge(Exception):
    pass


class Gone(Exception):
    """The client disconnected or stopped sending before its request was complete."""


class RateLimiter:
    """Allows `burst` requests at once and `per_second` after that, separately for each key."""

    def __init__(self, per_second: float, burst: int):
        self.per_second, self.burst = per_second, burst
        self._buckets: dict[str, tuple[float, float]] = {}

    def _level(self, key, now):
        level, last = self._buckets.get(key, (self.burst, now))
        return min(self.burst, level + (now - last) * self.per_second)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        level = self._level(key, now)
        allowed = level >= 1
        self._buckets[key] = (level - 1 if allowed else level, now)
        return allowed

    def forget_idle(self):
        now = time.monotonic()
        self._buckets = {k: v for k, v in self._buckets.items() if self._level(k, now) < self.burst}


class Refusals:
    """Saves the first refusal at once and repeats as a count, so that a flood cannot fill the database."""

    def __init__(self, db):
        self._db = db
        self._waiting: dict[tuple, int] = {}

    def add(self, type: str, reason: str, **about):
        key = (type, reason, tuple(sorted(about.items())))
        if key in self._waiting:
            self._waiting[key] += 1
        else:
            self._save(key, 1)
            self._waiting[key] = 0

    def flush(self):
        """Call once a second, and before stopping."""
        for key, count in list(self._waiting.items()):
            if count:
                self._save(key, count)
                self._waiting[key] = 0
            else:
                del self._waiting[key]

    def _save(self, key, count):
        type, reason, about = key
        add_event(self._db, type, "system", **dict(about), data={"reason": reason, "count": count})


async def read_body(scope, receive, limit: int, timeout: float) -> bytes:
    """Reads the whole request body, but never holds much more than `limit` bytes."""
    for name, value in scope["headers"]:
        if name == b"content-length" and value.isdigit() and int(value[:20]) > limit:
            raise TooLarge
    body = b""
    try:
        async with asyncio.timeout(timeout):
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    raise Gone
                body += message.get("body", b"")
                if len(body) > limit:
                    raise TooLarge
                if not message.get("more_body"):
                    return body
    except TimeoutError:
        raise Gone from None


def replay(body: bytes, receive):
    """An ASGI `receive` that hands over a body which was already read."""
    waiting = [{"type": "http.request", "body": body, "more_body": False}]

    async def again():
        return waiting.pop() if waiting else await receive()

    return again


async def respond(send, status: int, text: str, *headers: tuple[bytes, bytes]):
    body = text.encode()
    await send({"type": "http.response.start", "status": status, "headers": [*_plain(body), *headers]})
    await send({"type": "http.response.body", "body": body})


async def respond_and_close(receive, send, status: int, text: str):
    """For a request that was not read to the end.

    Closing at once could destroy the reply on its way, so first discard a little of what still arrives.
    """
    body = text.encode()
    await send({"type": "http.response.start", "status": status, "headers": [*_plain(body), (b"connection", b"close")]})
    await send({"type": "http.response.body", "body": body, "more_body": True})
    try:
        async with asyncio.timeout(1):
            for _ in range(100):
                message = await receive()
                if message["type"] == "http.disconnect" or not message.get("more_body"):
                    break
    except TimeoutError:
        pass
    await send({"type": "http.response.body", "body": b""})


def _plain(body: bytes):
    return [(b"content-type", b"text/plain; charset=utf-8"), (b"content-length", str(len(body)).encode())]
