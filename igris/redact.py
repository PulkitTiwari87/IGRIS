"""Removes known secret patterns and limits size before anything is stored.

Pattern matching misses some secrets, so Stage 1 uses synthetic data only.
"""

import re

MAX_TEXT = 4_000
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
    (
        re.compile(
            r"((?:password|passwd|secret|token|api[_-]?key|[_-]key)[\w-]{0,30}[\"']?\s{0,5}[=:]\s{0,5}[\"']?)"
            r"(?!\[redacted\])[^\s\"'&,;]+",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
]


def clean(value):
    """Returns (safe copy, whether anything was cut) for text or JSON-like data."""
    cut = False

    def text(s):
        nonlocal cut
        # Redact first: cutting first could leave half a secret that no pattern matches.
        for pattern, replacement in _PATTERNS:
            s = pattern.sub(replacement, s)
        if len(s) > MAX_TEXT:
            cut = True
            s = s[:MAX_TEXT]
        return s

    def walk(v, depth):
        nonlocal cut
        if isinstance(v, str):
            return text(v)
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
