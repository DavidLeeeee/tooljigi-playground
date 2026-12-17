"""Playground-only: the approval window. tool-approve sends each request here (a channel),
the app shows it, and the chosen approver's answer goes back through ``approvals.resolve``."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from playground_core.context import current_call, current_request
from playground_core.observability.events import EventBus


class UiApprovalChannel:
    """A tool-approve channel: ``send(request)`` returns None, the answer comes later."""

    def __init__(self, bus: EventBus, eligible: Callable[[str | None], list[dict[str, Any]]]) -> None:
        self._bus = bus
        self._eligible = eligible
        self._lock = threading.Lock()
        self._open: dict[str, dict[str, Any]] = {}

    def send(self, request: Any) -> None:
        info = current_request.get()
        item = {
            "id": request.id,
            "request_id": info.request_id if info else None,
            "call_id": current_call.get(),
            "tool": request.tool,
            "args": dict(request.args),
            "reason": request.reason,
            "requester": {"id": request.principal_id, "roles": list(request.principal_roles),
                          "name": (info.person or {}).get("name") if info else None},
            "eligible_approvers": self._eligible(request.principal_id),
            "created": request.created,
            "expires": request.expires,
        }
        with self._lock:
            self._open[request.id] = item
        self._bus.emit("JIGI", "approval.requested", f"승인 대기: {request.tool} ({request.reason})",
                       level="warn", tool=request.tool, verdict="ask", reason=request.reason, gate="approve",
                       data={"approval": item})
        return None

    def pending(self) -> list[dict[str, Any]]:
        now = time.time()
        with self._lock:
            for key in [k for k, v in self._open.items() if v["expires"] < now]:
                del self._open[key]
            return sorted(self._open.values(), key=lambda v: v["created"])

    def close(self, approval_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._open.pop(approval_id, None)

    def get(self, approval_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._open.get(approval_id)
