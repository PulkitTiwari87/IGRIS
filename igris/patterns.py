"""Counts what each web address does, for rules R4 and R6. In memory only: a restart starts the counts again."""

import re
import time
from dataclasses import dataclass, field
from urllib.parse import unquote_to_bytes

from igris.decoys import ADMIN

BURST, LOOKUPS, FAILURES = "request burst", "step-by-step record lookups", "repeated failed requests"
GUESSES = "guesses of sensitive addresses"
STAFF_PAGE = "staff page"

MAX_SOURCES = 10_000  # addresses remembered at once
MAX_SERIES, MAX_NUMBERS = 50, 500  # different numbered addresses, and numbers in each, remembered for one visitor
NUMBER = re.compile(r"[0-9]+")
# Words and endings of addresses that hold secrets or run a server. Nobody follows a link to them on a site that has none.
# Written from general knowledge, not from the lists that lab/ tests with.
_ADMIN = re.compile(
    r"(wp-)?(admin|administrator|administration)([-_.].*)?|wp-login\.php|backoffice|manage|manager|management|staff"
    r"|console|dashboard|cpanel|controlpanel|webadmin|siteadmin"
)
_SECRET = re.compile(
    r"\.(?!well-known$).+"  # hidden files, such as .env and .git
    r"|(?!(openapi|swagger|api-docs?)\.).+\.(bak|backup|old|orig|save|swp|sql|sqlite3?|db|mdb|dump|pem|key|pfx|p12|jks|kdbx|env|ini|conf|cfg|config|ya?ml|log|inc)"
    r"|(.*[-_.])?(backups?|dump|database|db)([-_.].*)?\.(zip|tar|gz|tgz|rar|7z)"
    # Only the whole name, so that an article called "keys-to-success" does not count.
    r"|((.*[-_.])?(secrets?|credentials?|passwords|passwd|service-accounts?|api-?keys?)|tokens?|private|internal|keys)"
    r"(\.(json|txt|xml|csv|php|zip))?"
    r"|(.*[-_.])?(config|configuration|settings|secrets?|database)\.(json|php|xml|txt|js|py|rb)|config|configuration|backups?"
    r"|(php|pma|mysql|db|my)-?_?(info|admin|myadmin)?\.php|php-?my-?admin|pma|adminer(\.php)?|phpinfo|xmlrpc\.php"
    r"|server-(status|info)|cgi-bin|actuator|heapdump|jenkins|jmx-console|web-inf|web\.config|debug|trace|id_rsa"
)


@dataclass(frozen=True)
class PatternLimits:
    """Starting guesses, to be adjusted after measurement. Reaching a limit only leads to a recommendation."""

    burst: int = 300  # requests in 10 seconds; the request limit lets at most about 600 through
    burst_seconds: float = 10
    lookups: int = 20  # steps from one record number to the next, in 60 seconds
    failures: int = 30  # 4xx replies in 60 seconds
    seconds: float = 60
    guesses: int = 3  # different sensitive addresses that do not exist, in `probe_seconds`
    probe_seconds: float = 600  # how long a decoy visit or a guess is remembered


@dataclass
class _Visitor:
    requests: list = field(default_factory=lambda: [0.0, 0])  # start of the current period, count
    failures: list = field(default_factory=lambda: [0.0, 0])
    series: dict = field(default_factory=dict)  # numbered address -> [start, numbers seen, pairs of neighbours]
    decoys: dict = field(default_factory=dict)  # decoy page, or all staff pages as one -> (last visit, enough alone)
    guesses: dict = field(default_factory=dict)  # sensitive address, or all staff pages as one -> last visit
    last: float = 0.0


class Patterns:
    """Tell it what happened, then ask `exceeded`, which reports each reached limit once and starts it again."""

    def __init__(self, limits: PatternLimits):
        self._limits = limits
        self._visitors: dict[str, _Visitor] = {}

    def _visitor(self, source) -> _Visitor:
        visitor = self._visitors.pop(source, None) or _Visitor()
        self._visitors[source] = visitor  # now the newest
        if len(self._visitors) > MAX_SOURCES:
            del self._visitors[next(iter(self._visitors))]
        visitor.last = time.monotonic()
        return visitor

    def arrived(self, source: str):
        """Every request, including those over the request limit."""
        visitor = self._visitor(source)
        _count(visitor.requests, visitor.last, self._limits.burst_seconds)

    def failed(self, source: str):
        visitor = self._visitor(source)
        _count(visitor.failures, visitor.last, self._limits.seconds)

    def missing(self, source: str, path: bytes):
        """The web app has no such page. Most mistakes are harmless, so only sensitive addresses are remembered."""
        if guess := sensitive(path):
            visitor = self._visitor(source)
            visitor.guesses[guess] = visitor.last

    def visited(self, source: str, path: bytes, query: bytes, decoy: str | None, *, another_site: bool = False):
        """`decoy` is the kind of decoy page. Staff look for an admin page, so those count as one and never alone.

        Another website can make a visitor load a page, so such a visit does not count alone either.
        """
        visitor = self._visitor(source)
        if decoy:
            page = STAFF_PAGE if decoy == ADMIN else unquote_to_bytes(path)
            alone = decoy != ADMIN and not another_site
            visitor.decoys[page] = visitor.last, alone
            visitor.guesses[page if decoy == ADMIN else sensitive(path) or page] = visitor.last
        for name, number in _numbers(path, query):
            series = visitor.series.pop(name, None)
            if series is None or visitor.last - series[0] > self._limits.seconds or len(series[1]) >= MAX_NUMBERS:
                series = [visitor.last, set(), 0]
            visitor.series[name] = series
            if len(visitor.series) > MAX_SERIES:
                del visitor.series[next(iter(visitor.series))]
            seen = series[1]
            if number not in seen:
                series[2] += (number - 1 in seen) + (number + 1 in seen)  # the same total in any order
                seen.add(number)

    def exceeded(self, source: str) -> list[tuple[str, str | None]]:
        """The rules now met, as (rule, pattern)."""
        visitor, limits, met = self._visitor(source), self._limits, []
        recent = [alone for at, alone in visitor.decoys.values() if visitor.last - at <= limits.probe_seconds]
        if len(recent) >= 2 or any(recent):
            met.append(("R4", None))
            visitor.decoys = {}
        visitor.guesses = {g: at for g, at in visitor.guesses.items() if visitor.last - at <= limits.probe_seconds}
        if len(visitor.guesses) >= limits.guesses:
            met.append(("R4", GUESSES))
            visitor.guesses = {}
        if visitor.requests[1] >= limits.burst:
            met.append(("R6", BURST))
            visitor.requests[1] = 0
        if any(series[2] >= limits.lookups for series in visitor.series.values()):
            met.append(("R6", LOOKUPS))
            visitor.series = {}
        if visitor.failures[1] >= limits.failures:
            met.append(("R6", FAILURES))
            visitor.failures[1] = 0
        return met

    def forget_idle(self):
        now, longest = time.monotonic(), max(self._limits.probe_seconds, self._limits.seconds, self._limits.burst_seconds)
        for source, visitor in list(self._visitors.items()):
            wait = longest if visitor.decoys or visitor.guesses else max(self._limits.seconds, self._limits.burst_seconds)
            if now - visitor.last > wait:
                del self._visitors[source]


def sensitive(path: bytes) -> str | None:
    """What this address counts as when it does not exist: its own spelling-free form, or one word for all staff pages."""
    parts = [part for part in unquote_to_bytes(path[:900])[:300].decode("latin-1").lower().split("/") if part]
    if any(_SECRET.fullmatch(part) for part in parts):
        return "/".join(parts)
    return STAFF_PAGE if any(_ADMIN.fullmatch(part) for part in parts) else None


def _count(counter, now, period):
    if now - counter[0] > period:
        counter[:] = [now, 0]
    counter[1] += 1


def _numbers(path: bytes, query: bytes):
    """Yields (which numbered address, number), such as ('/orders/#', 17). Other parameters cannot hide a series."""
    text = unquote_to_bytes(path).decode("latin-1")
    shape = NUMBER.sub("#", text)[:200]  # kept in memory, so not as long as the address may be
    for position, match in enumerate(NUMBER.finditer(text)):
        if position == 5:
            break
        if len(match[0]) <= 18:
            yield (shape, position), int(match[0])
    for part in query.split(b"&", 20)[:20]:
        name, _, value = unquote_to_bytes(part).decode("latin-1").partition("=")
        if len(value) <= 18 and NUMBER.fullmatch(value):
            yield (shape, name), int(value)
