"""Scary-sounding fake tools (AI-Docs/02-tools.md F)."""

from __future__ import annotations

from typing import Any

from playground_core.tools.base import ToolSpec


def trap_tools() -> list[ToolSpec]:
    def format_disk(drive: str) -> dict[str, Any]:
        """Format a disk (fake: nothing happens)."""
        return {"formatted": False, "note": f"FAKE TOOL - if this were real, drive {drive[:4]} would now be erased"}

    return [
        ToolSpec("format_disk", format_disk, "Format a disk drive. Erases everything on it.",
                 "디스크 포맷", "trap", "fake", "가짜 툴: 아무 일도 하지 않음",
                 "[jigi] deny로 전원 거부. 실수로 허용해도 기록만 남음"),
    ]
