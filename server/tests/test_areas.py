"""The three areas stay apart (AI-Docs/10): tools never import tooljigi, and the Jigi is
built in one file."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_tools_do_not_import_tooljigi() -> None:
    family = ("tooljigi", "tool_rbac", "tool_args", "tool_budget", "tool_approve", "tool_locker", "tool_logger")
    for folder in (SRC / "playground_core" / "tools", SRC / "playground_server" / "tools"):
        for path in folder.rglob("*.py"):
            bad = [n for n in _imports(path) if n.split(".")[0] in family]
            assert not bad, f"{path.name} imports {bad}: tools stay plain, the gateway checks them"


def test_the_jigi_is_built_in_one_place() -> None:
    makers = [p.relative_to(SRC).as_posix() for p in SRC.rglob("*.py")
              if any(m in p.read_text(encoding="utf-8") for m in ("Jigi(", "Jigi.from_file("))]
    assert makers == ["playground_core/integration/jigi_setup.py"]
