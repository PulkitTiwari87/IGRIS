"""Counts what each web address does, for rules R4 and R6. In memory only: a restart starts the counts again."""

import re
import time
from dataclasses import dataclass, field
from urllib.parse import unquote_to_bytes

BURST, LOOKUPS, FAILURES = "request burst", "step-by-step record lookups", "repeated failed requests"

MAX_SOURCES = 10_000  # addresses remembered at once
MAX_SERIES, MAX_NUMBERS = 50, 500  # different numbered addresses, and numbers in each, remembered for one visitor
NUMBER = re.compile(r"[0-9]+")


@dataclass(frozen=True)
class PatternLimits:
    """Starting guesses, to be adjusted after measurement. Reaching a limit only leads to a recommendation."""

    burst: int = 300  # requests in 10 seconds; the request limit lets at most about 600 through
    burst_seconds: float = 10
    lookups: int = 20  # steps from one record number to the next, in 60 seconds
    failures: int = 30  # 4xx replies in 60 seconds
    seconds: float = 60
    decoy_seconds: float = 600


@dataclass
class _Visitor:
    requests: list = field(default_factory=lambda: [0.0, 0])  # start of the current period, count
    failures: list = field(default_factory=lambda: [0.0, 0])
    series: dict = field(default_factory=dict)  # numbered address -> [start, numbers seen, pairs of neighbours]
    decoys: dict = field(default_factory=dict)  # kind -> last visit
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

    def visited(self, source: str, path: bytes, query: bytes, decoy: str | None):
        visitor = self._visitor(source)
        if decoy:
            visitor.decoys[decoy] = visitor.last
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
        recent = [kind for kind, at in visitor.decoys.items() if visitor.last - at <= limits.decoy_seconds]
        if len(recent) >= 2:
            met.append(("R4", None))
            visitor.decoys = {}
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
        now, longest = time.monotonic(), max(self._limits.decoy_seconds, self._limits.seconds, self._limits.burst_seconds)
        for source, visitor in list(self._visitors.items()):
            wait = longest if visitor.decoys else max(self._limits.seconds, self._limits.burst_seconds)
            if now - visitor.last > wait:
                del self._visitors[source]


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
