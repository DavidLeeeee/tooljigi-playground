"""One redaction rule set for the console, the diagnostics bundle and API errors (AI-Docs/05 section 3)."""

from __future__ import annotations

import re
from typing import Any

SECRET_KEYS = {"password", "passwd", "token", "secret", "api_key", "apikey", "authorization", "auth", "key",
               "access_token", "refresh_token", "cookie", "session_key", "private_key"}
_PATTERNS: list[tuple[re.Pattern[str], Any]] = [
    (re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{8,}"), "sk-ant-***"),
    (re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{12,}"), "sk-***"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}"), "AIza***"),
    (re.compile(r"\b(?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{16,}"), "gh***"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-~+/=]{8,}"), "Bearer ***"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
     lambda m: m.group(0)[0] + "***@" + m.group(0).split("@", 1)[1]),
    (re.compile(r"\b01[016789]-?\d{3,4}-?(\d{4})\b"), lambda m: "***-****-" + m.group(1)),
    (re.compile(r"\b[A-Za-z0-9+/_\-]{40,}={0,2}"), "***"),
]
MAX_TEXT = 2000


def redact_text(text: str, *, limit: int = MAX_TEXT) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    if len(text) > limit:
        text = text[:limit] + f"…(+{len(text) - limit})"
    return text


def redact(value: Any, *, limit: int = MAX_TEXT, depth: int = 0) -> Any:
    """A JSON-safe, redacted copy (secrets by key name and by value pattern; long text cut)."""
    if depth > 8:
        return "…"
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, str):
        return redact_text(value, limit=limit)
    if isinstance(value, dict) or hasattr(value, "items"):
        out = {}
        for i, (key, item) in enumerate(value.items()):
            if i >= 100:
                out["…"] = "more"
                break
            name = str(key)
            out[name] = "***" if name.lower() in SECRET_KEYS else redact(item, limit=limit, depth=depth + 1)
        return out
    if isinstance(value, list | tuple | set | frozenset):
        items = list(value)
        return [redact(item, limit=limit, depth=depth + 1) for item in items[:100]] + (["…"] if len(items) > 100 else [])
    return redact_text(repr(value), limit=200)
