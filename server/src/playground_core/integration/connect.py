"""③ Attach the Jigi where tools run, and say who is asking. Tools stay plain functions."""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import contextmanager
from typing import Any


def guard(middleware: Iterable[Any], jigi: Any) -> list[Any]:
    """Agent middleware with JigiMiddleware last: every tool call is checked right before it runs."""
    from tooljigi.adapters.langchain import JigiMiddleware, checked_middleware  # here: core imports without LangChain

    return checked_middleware([*middleware, JigiMiddleware(jigi)])


@contextmanager
def as_caller(jigi: Any, person: Any, session: str | None) -> Any:
    """Who is asking: the server decides, never the model."""
    with jigi.context(person, session=session):
        yield
