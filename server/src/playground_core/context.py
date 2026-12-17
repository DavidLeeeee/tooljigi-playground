"""Who is running this request, for the Playground's own bookkeeping (not for permissions:
tooljigi decides those from jigi.context)."""

from __future__ import annotations

import itertools
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RequestInfo:
    request_id: str
    person: dict[str, Any] | None
    session: str | None
    source: str = "AGENT"
    """AGENT (the model asked) or MANUAL (the tool page)."""
    _calls: itertools.count[int] = field(default_factory=lambda: itertools.count(1))

    def next_call_id(self) -> str:
        return f"{self.request_id}.{next(self._calls)}"


current_request: ContextVar[RequestInfo | None] = ContextVar("playground_request", default=None)
current_call: ContextVar[str | None] = ContextVar("playground_call", default=None)

_REQUESTS = itertools.count(1)


def new_request_id() -> str:
    return f"r{next(_REQUESTS)}"


def person_name() -> str:
    info = current_request.get()
    return str(info.person.get("name", "?")) if info and info.person else "(no caller)"
