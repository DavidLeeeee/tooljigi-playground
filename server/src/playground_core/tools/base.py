"""Tool description shared by all tools (AI-Docs/02-tools.md section 1)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

Grade = Literal["read", "write", "danger", "fake"]
Area = Literal["system", "files", "apps", "web", "business", "trap", "effects"]


class ToolScopeError(Exception):
    """The tool itself refused: allowed by the policy, but outside what the tool will ever do."""


@dataclass
class ToolSpec:
    name: str
    func: Callable[..., Any]
    description: str
    """What the model reads (English, short)."""
    label_ko: str
    area: Area
    grade: Grade
    scope_note: str = ""
    """What the function itself refuses, for the tool page."""
    demo_note: str = ""
    """Which tooljigi feature this tool shows."""
    is_async: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label_ko": self.label_ko,
            "area": self.area,
            "grade": self.grade,
            "description": self.description,
            "scope_note": self.scope_note,
            "demo_note": self.demo_note,
        }
