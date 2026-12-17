"""Diagnostics: server.log, Python warnings on the console, and the problem-report zip
(AI-Docs/05-observability.md section 6). Everything is redacted once more before it is saved."""

from __future__ import annotations

import importlib.metadata as metadata
import json
import logging
import logging.handlers
import platform
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from playground_core.demo.runtime import Runtime
from playground_core.observability.events import EventBus
from playground_core.observability.redact import redact_text

PACKAGES = ["tooljigi-playground-server", "tooljigi", "tool-rbac", "tool-args", "tool-budget", "tool-approve",
            "tool-locker", "tool-logger", "langchain", "langchain-core", "langgraph", "langchain-anthropic",
            "langchain-openai", "langchain-google-genai", "fastapi", "uvicorn"]
LOGGERS = ("tooljigi", "tool_rbac", "tool_args", "tool_budget", "tool_approve", "tool_locker", "tool_logger",
           "playground")
FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record), limit=8000)


class BusHandler(logging.Handler):
    """Library warnings and errors become SYS lines on the console."""

    def __init__(self, bus: EventBus) -> None:
        super().__init__(logging.WARNING)
        self.bus = bus

    def emit(self, record: logging.LogRecord) -> None:
        try:
            text = record.getMessage().splitlines()[0][:300]
            self.bus.emit("SYS", "python.log", f"{record.name}: {text}",
                          level="error" if record.levelno >= logging.ERROR else "warn",
                          data={"logger": record.name, "level": record.levelname})
        except Exception:
            pass


def setup_logging(logs: Path, bus: EventBus, *, debug: bool = False) -> Path:
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / "server.log"
    file_handler = logging.handlers.RotatingFileHandler(path, maxBytes=5 * 2**20, backupCount=5, encoding="utf-8")
    file_handler.setFormatter(RedactingFormatter(FORMAT))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(file_handler)
    for name in LOGGERS:
        logging.getLogger(name).setLevel(logging.DEBUG if debug else logging.INFO)
        logging.getLogger(name).addHandler(BusHandler(bus))
    return path


def versions() -> dict[str, Any]:
    found: dict[str, str | None] = {}
    for name in PACKAGES:
        try:
            found[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            found[name] = None
    return {"python": sys.version.split()[0], "os": platform.platform(), "packages": found}


def read_log(logs: Path, *, tail: int = 500, level: str | None = None) -> list[str]:
    path = logs / "server.log"
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if level:
        order = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        wanted = set(order[order.index(level.upper()):]) if level.upper() in order else set(order)
        lines = [line for line in lines if len(line.split()) > 2 and line.split()[2] in wanted]
    return lines[-max(1, min(tail, 5000)):]


def make_bundle(rt: Runtime, *, include_audit: bool = False) -> Path:
    folder = rt.paths.data / "diagnostics"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"tooljigi-playground-report-{datetime.now():%Y%m%d-%H%M%S}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("versions.json", json.dumps(versions(), ensure_ascii=False, indent=2))
        for path, name in ((rt.paths.policy_file, "policy/tooljigi.toml"), (rt.paths.lock_file, "policy/tools.lock")):
            if path.exists():
                zf.writestr(name, redact_text(path.read_text(encoding="utf-8"), limit=2_000_000))
        for log in sorted(rt.paths.logs.glob("server.log*")):
            zf.writestr(f"logs/{log.name}", redact_text(log.read_text(encoding="utf-8", errors="replace"),
                                                        limit=20_000_000))
        events = rt.bus.recent(limit=2000)
        zf.writestr("console-events.jsonl", "\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n")
        if include_audit:
            for audit in rt.audit_files():
                zf.write(audit, f"audit/{audit.name}")
        zf.writestr("README.txt", "tooljigi-playground 문제 보고 묶음입니다. GitHub 이슈에 그대로 첨부하세요.\n"
                                  "API 키는 들어 있지 않고, 민감값은 가려져 있습니다.\n")
    return target
