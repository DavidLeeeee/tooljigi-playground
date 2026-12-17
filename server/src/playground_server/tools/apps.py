"""App tools: open a few Windows apps, type into Notepad, close what the Playground opened
(AI-Docs/02-tools.md B). The tools only touch windows they opened themselves."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from playground_core.tools.base import ToolScopeError, ToolSpec

AppName = Literal["notepad", "calculator", "paint", "workspace_folder"]
APPS: dict[str, dict[str, Any]] = {
    "notepad": {"cmd": ["notepad.exe"], "titles": ("메모장", "Notepad")},
    "calculator": {"cmd": ["calc.exe"], "titles": ("계산기", "Calculator")},
    "paint": {"cmd": ["mspaint.exe"], "titles": ("그림판", "Paint")},
    "workspace_folder": {"cmd": ["explorer.exe"], "titles": ()},
}
MAX_TYPE = 2000
CHUNK = 20
FIND_SECONDS = 8.0
_SPECIAL = set("{}()+^%~[]")


def _escape(text: str) -> str:
    """pywinauto type_keys treats {}()+^%~ as commands."""
    return "".join("{" + c + "}" if c in _SPECIAL else c for c in text)


class AppTracker:
    """Windows the Playground opened: the only ones its tools will touch."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._opened: dict[str, dict[str, Any]] = {}
        self._next = 1

    def add(self, app: str, handle: int, title: str) -> str:
        with self._lock:
            app_id = str(self._next)
            self._next += 1
            self._opened[app_id] = {"app_id": app_id, "app": app, "handle": handle, "title": title,
                                    "opened": time.time()}
            return app_id

    def get(self, app_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._opened.get(app_id)

    def remove(self, app_id: str) -> None:
        with self._lock:
            self._opened.pop(app_id, None)

    def items(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._opened.values())

    def latest(self, app: str) -> dict[str, Any] | None:
        with self._lock:
            found = [v for v in self._opened.values() if v["app"] == app]
        return found[-1] if found else None


def _need_windows() -> None:
    if sys.platform != "win32":
        raise ToolScopeError("this tool works on Windows only")


def _windows() -> dict[int, tuple[str, str]]:
    import win32gui

    found: dict[int, tuple[str, str]] = {}

    def visit(handle: int, _: object) -> bool:
        if win32gui.IsWindowVisible(handle):
            found[handle] = (win32gui.GetWindowText(handle), win32gui.GetClassName(handle))
        return True

    win32gui.EnumWindows(visit, None)
    return found


def _alive(handle: int) -> bool:
    import win32gui

    return bool(win32gui.IsWindow(handle))


def app_tools(workspace_root: Callable[[], Path], tracker: AppTracker, should_stop: Callable[[], bool]) -> list[ToolSpec]:
    def open_app(app: AppName) -> dict[str, Any]:
        """Open notepad, calculator, paint, or the workspace folder."""
        if app not in APPS:
            raise ToolScopeError(f"only these apps: {', '.join(APPS)}")
        _need_windows()
        before = set(_windows())
        cmd = list(APPS[app]["cmd"])
        if app == "workspace_folder":
            cmd.append(str(workspace_root()))
        subprocess.Popen(cmd, close_fds=True)
        titles = APPS[app]["titles"]
        deadline = time.monotonic() + FIND_SECONDS
        while time.monotonic() < deadline:
            time.sleep(0.25)
            for handle, (title, cls) in _windows().items():
                if handle in before:
                    continue
                if (app == "workspace_folder" and cls == "CabinetWClass") or any(t in title for t in titles):
                    app_id = tracker.add(app, handle, title)
                    return {"app_id": app_id, "app": app, "title": title}
        raise ToolScopeError(
            "could not find the new window (if Notepad is already open, Windows may have added a tab instead)")

    def type_in_notepad(text: str) -> dict[str, Any]:
        """Type text into the Notepad window the Playground opened."""
        if len(text) > MAX_TYPE:
            raise ToolScopeError(f"text must be at most {MAX_TYPE} characters")
        _need_windows()
        item = tracker.latest("notepad")
        if item is None or not _alive(item["handle"]):
            raise ToolScopeError("no Notepad window opened by the Playground; call open_app('notepad') first")
        from pywinauto import Application

        window = Application(backend="uia").connect(handle=item["handle"]).window(handle=item["handle"])
        window.set_focus()
        typed = 0
        for start in range(0, len(text), CHUNK):
            if should_stop():
                return {"typed": typed, "stopped": "kill switch"}
            if not _alive(item["handle"]):
                raise ToolScopeError("the Notepad window was closed")
            part = text[start:start + CHUNK]
            window.type_keys(_escape(part), with_spaces=True, with_newlines=True, with_tabs=True, pause=0.02,
                             set_foreground=True)
            typed += len(part)
        return {"typed": typed}

    def close_app(app_id: str) -> dict[str, Any]:
        """Close an app the Playground opened (unsaved Notepad text is discarded)."""
        _need_windows()
        item = tracker.get(app_id)
        if item is None:
            raise ToolScopeError(f"app {app_id} was not opened by the Playground")
        if not _alive(item["handle"]):
            tracker.remove(app_id)
            return {"closed": True, "note": "already closed"}
        from pywinauto import Application

        application = Application(backend="uia").connect(handle=item["handle"])
        application.window(handle=item["handle"]).close()
        time.sleep(0.5)
        if _alive(item["handle"]):
            for name in ("저장 안 함", "저장 안 함(N)", "Don't save", "Don't Save"):
                button = application.window(handle=item["handle"]).child_window(title=name, control_type="Button")
                if button.exists(timeout=0.5):
                    button.click_input()
                    break
            time.sleep(0.5)
        closed = not _alive(item["handle"])
        if closed:
            tracker.remove(app_id)
        return {"closed": closed}

    return [
        ToolSpec("open_app", open_app, "Open an app: notepad, calculator, paint, or workspace_folder.",
                 "앱 열기", "apps", "write", "이 4개 외 실행 불가, 연 창만 'Playground가 연 앱'에 기록",
                 "tool-args choices 규칙"),
        ToolSpec("type_in_notepad", type_in_notepad, "Type text into the Notepad window you opened with open_app.",
                 "메모장에 입력", "apps", "write", "Playground가 연 메모장에만, 2,000자까지",
                 "AI가 실제로 타이핑하는 장면, 비상정지로 중간에 멈추기"),
        ToolSpec("close_app", close_app, "Close an app you opened with open_app (by app_id).",
                 "앱 닫기", "apps", "write", "Playground가 연 앱만, 저장 안 한 메모장은 '저장 안 함'",
                 "툴 안 범위 제한 시연"),
    ]
