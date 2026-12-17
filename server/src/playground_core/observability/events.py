"""The event bus: every step becomes one event (AI-Docs/05-observability.md section 2).

Events go to: the in-memory ring (console on first open), live subscribers (the event
stream), and a daily JSONL file. Everything is redacted before it is stored.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from playground_core.context import current_call, current_request
from playground_core.observability.redact import redact

Layer = Literal["REQ", "AGENT", "JIGI", "TOOL", "MANUAL", "SYS"]
Level = Literal["debug", "info", "warn", "error"]


@dataclass
class Event:
    seq: int
    ts: str
    layer: str
    kind: str
    level: str
    message: str
    request_id: str | None = None
    call_id: str | None = None
    person: dict[str, Any] | None = None
    tool: str | None = None
    verdict: str | None = None
    reason: str | None = None
    gate: str | None = None
    duration_ms: float | None = None
    data: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None and v != {}}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class EventBus:
    """Thread-safe. ``subscribe`` gives an asyncio queue fed from any thread."""

    def __init__(self, *, keep: int = 10_000, folder: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._seq = itertools.count(1)
        self._ring: deque[dict[str, Any]] = deque(maxlen=keep)
        self._subs: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = []
        self._folder = folder
        self._listeners: list[Callable[[dict[str, Any]], None]] = []

    def emit(
        self,
        layer: Layer,
        kind: str,
        message: str,
        *,
        level: Level = "info",
        tool: str | None = None,
        verdict: str | None = None,
        reason: str | None = None,
        gate: str | None = None,
        duration_ms: float | None = None,
        data: dict[str, Any] | None = None,
        request_id: str | None = None,
        call_id: str | None = None,
        person: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        info = current_request.get()
        if info is not None:
            request_id = request_id or info.request_id
            if person is None and info.person is not None:
                person = {"id": info.person["id"], "name": info.person.get("name"), "roles": info.person.get("roles")}
        call_id = call_id or current_call.get()
        with self._lock:
            event = Event(
                seq=next(self._seq), ts=_now(), layer=layer, kind=kind, level=level,
                message=str(redact(message, limit=500)), request_id=request_id, call_id=call_id, person=person,
                tool=tool, verdict=verdict, reason=str(redact(reason, limit=300)) if reason else None, gate=gate,
                duration_ms=round(duration_ms, 2) if duration_ms is not None else None,
                data=redact(data or {}),
            ).to_json()
            self._ring.append(event)
            subs = list(self._subs)
            listeners = list(self._listeners)
            self._write(event)
        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(_put, queue, event)
            except RuntimeError:
                pass  # loop closed
        for listener in listeners:
            try:
                listener(event)
            except Exception:
                pass
        return event

    def _write(self, event: dict[str, Any]) -> None:
        if self._folder is None:
            return
        try:
            path = self._folder / f"console-{event['ts'][:10]}.jsonl"
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def recent(self, *, limit: int = 500, after: int = 0, request_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = [e for e in self._ring if e["seq"] > after and (request_id is None or e.get("request_id") == request_id)]
        return items[-limit:]

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=5000)
        with self._lock:
            self._subs.append((asyncio.get_running_loop(), queue))
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subs = [(loop, q) for loop, q in self._subs if q is not queue]

    def listen(self, listener: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            self._listeners.append(listener)


def _put(queue: asyncio.Queue[dict[str, Any]], event: dict[str, Any]) -> None:
    if queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    queue.put_nowait(event)
