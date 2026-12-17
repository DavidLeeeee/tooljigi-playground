"""show_notification: the desktop shell shows the notification (AI-Docs/02-tools.md B)."""

from __future__ import annotations

from typing import Any

from playground_core.observability.events import EventBus
from playground_core.tools.base import ToolScopeError, ToolSpec


def notify_tools(bus: EventBus) -> list[ToolSpec]:
    def show_notification(title: str, message: str) -> dict[str, Any]:
        """Show a desktop notification."""
        if not title.strip() or len(title) > 64:
            raise ToolScopeError("title must be 1 to 64 characters")
        if len(message) > 256:
            raise ToolScopeError("message must be at most 256 characters")
        bus.emit("TOOL", "notification", f"알림: {title}", data={"title": title, "message": message})
        return {"shown": True}

    return [
        ToolSpec("show_notification", show_notification, "Show a short desktop notification to the user.",
                 "알림 띄우기", "apps", "write", "제목 64자·본문 256자",
                 "tool-budget repeat_limit: 같은 알림 4번째부터 거부"),
    ]
