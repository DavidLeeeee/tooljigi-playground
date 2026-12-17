"""Playground-only: turns tooljigi's sink events into console lines and keeps recent decisions.

Not needed to adopt tooljigi: a real app registers a sink (tool-logger) and is done.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any

from playground_core.observability.events import EventBus

VERDICT_KO = {"allow": "허용", "deny": "거부", "ask": "승인 필요", "modify": "인자 변경", "abstain": "의견 없음",
              "error": "오류"}


def _verdict(value: Any) -> str:
    return str(getattr(value, "value", value))


class DecisionLog:
    """Recent call decisions per person, for the Effects tools and the people page."""

    def __init__(self, keep: int = 200) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, deque[dict[str, Any]]] = {}
        self._keep = keep

    def add(self, person_id: str | None, item: dict[str, Any]) -> None:
        key = person_id or "(none)"
        with self._lock:
            self._items.setdefault(key, deque(maxlen=self._keep)).append(item)

    def recent(self, person_id: str | None, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._items.get(person_id or "(none)", ()))[-limit:][::-1]

    def last_denial(self, person_id: str | None) -> dict[str, Any] | None:
        for item in self.recent(person_id, self._keep):
            if item["verdict"] == "deny":
                return item
        return None


class ConsoleSink:
    """A tooljigi sink (any object with ``emit(event)``). Results are not requested."""

    def __init__(self, bus: EventBus, decisions: DecisionLog) -> None:
        self._bus = bus
        self._decisions = decisions

    def emit(self, event: Any) -> None:
        ctx, decision = event.ctx, event.decision
        principal = ctx.principal
        person_id = getattr(principal, "id", None)
        verdict = _verdict(decision.verdict)
        if event.kind == "result":
            outcome = event.outcome
            self._bus.emit("JIGI", "record", "결과 기록 (감사 로그·예산)", level="debug", tool=ctx.tool,
                           duration_ms=getattr(outcome, "duration_ms", None),
                           data={"ok": getattr(outcome, "ok", None), "error": getattr(outcome, "error", None),
                                 "ran": getattr(outcome, "ran", None)})
            return
        if ctx.phase == "list":
            self._bus.emit("JIGI", "list.hidden", f"목록에서 숨김: {ctx.tool} ({decision.gate}: {decision.reason})",
                           level="debug", tool=ctx.tool, verdict=verdict, reason=decision.reason, gate=decision.gate)
            return
        trail = [{"gate": t.gate, "verdict": t.verdict, "reason": t.reason} for t in decision.trail]
        for entry in trail:
            self._bus.emit("JIGI", "gate", f"{entry['gate']} {entry['verdict']}" +
                           (f" ({entry['reason']})" if entry["reason"] else ""),
                           level="debug" if entry["verdict"] == "abstain" else "info",
                           tool=ctx.tool, verdict=entry["verdict"], reason=entry["reason"], gate=entry["gate"])
        args = dict(decision.args) if decision.args is not None else (dict(ctx.args) if ctx.args else {})
        word = VERDICT_KO.get(verdict, verdict)
        self._bus.emit("JIGI", "decision", f"{verdict.upper()} {ctx.tool} · {word}" +
                       (f" · {decision.gate}: {decision.reason}" if verdict != "allow" else ""),
                       level="warn" if verdict == "deny" else "info", tool=ctx.tool, verdict=verdict,
                       reason=decision.reason, gate=decision.gate,
                       data={"args": args, "trail": trail, "session": ctx.session, "phase": ctx.phase,
                             "modified": decision.args is not None})
        self._decisions.add(person_id, {
            "at": time.time(), "tool": ctx.tool, "verdict": verdict, "reason": decision.reason,
            "gate": decision.gate, "trail": trail,
        })
