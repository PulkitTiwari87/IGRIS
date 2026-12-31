"""Removes known secret patterns and limits size before anything is stored.

Pattern matching misses some secrets, so Stage 1 uses synthetic data only.
"""

import math
import re

MAX_TEXT = 4_000
MAX_SCAN = 64_000  # longer text is cut before matching, to bound the work
MAX_ITEMS = 100
MAX_DEPTH = 20
HIDDEN = "[redacted]"

# Bounded repetition only: hostile input must not make matching slow.
_SECRET_KEY = re.compile(r"password|passwd|secret|token|api[_-]?key|[_-]key$|authorization|cookie|credential", re.I)
_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----.*?(?:-----END [A-Z ]{0,40}PRIVATE KEY-----|\Z)", re.S), HIDDEN),
    (re.compile(r"\bbearer\s{1,5}[\w.~+/=-]+", re.I), f"Bearer {HIDDEN}"),
    (re.compile(r"\bigris_[\w-]{20,}"), HIDDEN),
    (re.compile(r"\beyJ[\w-]{5,}\.[\w-]{5,}\.[\w-]*"), HIDDEN),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), HIDDEN),
    (re.compile(r"\b(?:gh[pousr]_|github_pat_|xox[abprs]-|sk-|sk_live_)[\w-]{16,}"), HIDDEN),
    (re.compile(r"(://[^\s:/@]{1,100}:)[^\s/@]{1,200}@"), rf"\1{HIDDEN}@"),
    (re.compile(r"(\b(?:set-)?cookie:\s{0,5})[^\r\n\"']+", re.I), rf"\1{HIDDEN}"),
    (re.compile(r"(\bauthorization[\"'\\]{0,5}\s{0,5}[:=][\s\"'\\]{0,10})\w{1,20}\s{1,5}[^\s\"'\\,;]+", re.I), rf"\1{HIDDEN}"),
    (
        # A name such as db_password, then = or :, then a quoted value (which may contain spaces) or one word.
        # The first quoted form is JSON inside a JSON string: \"like this\".
        re.compile(
            r"((?:password|passwd|secret|token|cookie|credential|api[_-]?key|[_-]key)[\w-]{0,30}"
            r"(?:\\{0,4}[\"'])?\s{0,5}[=:]\s{0,5})"
            r"(?:\\{1,4}\".*?(?:\\{1,4}\"|\Z)"
            r'|"(?:\\.|[^"\\])*+"?'
            r"|'(?:\\.|[^'\\])*+'?"
            r"|(?!\[redacted\])[^\s\"'&,;]+)",
            re.I | re.S,
        ),
        rf"\1{HIDDEN}",
    ),
]


def clean(value, prepare=lambda text: text):
    """Returns (safe copy, whether anything was cut) for text or JSON-like data.

    `prepare` is applied to every text first, before cutting could split what it looks for.

    The copy can always be saved: hostile values must not be able to stop an event from being recorded.
    """
    cut = False

    def text(s):
        nonlocal cut
        too_long = len(s) > MAX_SCAN
        if too_long:
            cut = True
            s = s[:MAX_SCAN]
        s = prepare(s)
        # Redact before the final cut: it could otherwise leave half a secret that no pattern matches.
        for pattern, replacement in _PATTERNS:
            s = pattern.sub(replacement, s)
        if too_long:
            s = s[:-300]  # the first cut may have split a secret here
        s = s.encode("utf-8", "backslashreplace").decode()  # half characters cannot be stored
        if len(s) > MAX_TEXT:
            cut = True
            s = s[:MAX_TEXT]
        return s

    def walk(v, depth):
        nonlocal cut
        if isinstance(v, str):
            return text(v)
        if isinstance(v, float) and not math.isfinite(v):
            return str(v)
        if isinstance(v, int) and v.bit_length() > 256:
            cut = True
            return "[number too large]"
        if not isinstance(v, (dict, list, tuple)):
            return v
        if depth >= MAX_DEPTH:
            cut = True
            return "[too deep]"
        if len(v) > MAX_ITEMS:
            cut = True
        if isinstance(v, dict):
            return {
                text(str(k)): HIDDEN if _SECRET_KEY.search(str(k)) and item is not None else walk(item, depth + 1)
                for k, item in list(v.items())[:MAX_ITEMS]
            }
        return [walk(item, depth + 1) for item in v[:MAX_ITEMS]]

    return walk(value, 0), cut
