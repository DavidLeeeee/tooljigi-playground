"""System tools: read-only information and screenshots (AI-Docs/02-tools.md A)."""

from __future__ import annotations

import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

from playground_core.tools.base import ToolScopeError, ToolSpec

THUMB_WIDTH = 480


def system_tools(screenshot_folder: Path) -> list[ToolSpec]:
    def get_system_info() -> dict[str, Any]:
        """OS, CPU cores, memory and disk use, uptime."""
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage(str(screenshot_folder.anchor or "/"))
        return {
            "os": f"{platform.system()} {platform.release()}",
            "cpu_cores": psutil.cpu_count(logical=True),
            "cpu_percent": psutil.cpu_percent(interval=0.2),
            "memory_used_percent": memory.percent,
            "memory_total_gb": round(memory.total / 2**30, 1),
            "disk_used_percent": disk.percent,
            "uptime_hours": round((time.time() - psutil.boot_time()) / 3600, 1),
        }

    def list_processes(limit: int = 20) -> dict[str, Any]:
        """Top processes by memory use."""
        if not 1 <= limit <= 50:
            raise ToolScopeError("limit must be between 1 and 50")
        rows = []
        for proc in psutil.process_iter(["pid", "name", "memory_info"]):
            info = proc.info
            mem = info.get("memory_info")
            if mem is None:
                continue
            rows.append({"pid": info["pid"], "name": info.get("name") or "?", "memory_mb": round(mem.rss / 2**20, 1)})
        rows.sort(key=lambda r: r["memory_mb"], reverse=True)
        return {"processes": rows[:limit], "total": len(rows)}

    def take_screenshot(monitor: int = 1) -> dict[str, Any]:
        """Capture a monitor and save a PNG in the workspace."""
        import mss
        from PIL import Image

        with mss.mss() as shot:
            if not 1 <= monitor < len(shot.monitors):
                raise ToolScopeError(f"monitor must be between 1 and {len(shot.monitors) - 1}")
            raw = shot.grab(shot.monitors[monitor])
        image = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        folder = screenshot_folder
        folder.mkdir(parents=True, exist_ok=True)
        name = f"screen-{datetime.now():%Y%m%d-%H%M%S}.png"
        image.save(folder / name)
        thumb = image.copy()
        thumb.thumbnail((THUMB_WIDTH, THUMB_WIDTH))
        thumb.save(folder / f"thumb-{name}")
        return {"file": name, "saved_in": "the Playground's data folder (not the work folder)",
                "width": image.width, "height": image.height,
                "preview": f"/api/screenshots/thumb-{name}"}

    return [
        ToolSpec("get_system_info", get_system_info, "Get basic information about this PC (OS, CPU, memory, disk).",
                 "시스템 정보", "system", "read", "읽기만", "누구나 허용되는 기본 툴"),
        ToolSpec("list_processes", list_processes, "List running processes, largest memory use first.",
                 "프로세스 목록", "system", "read", "limit 1~50",
                 "인턴에게는 툴 목록에서 아예 안 보임(list 단계 필터)"),
        ToolSpec("take_screenshot", take_screenshot, "Take a screenshot of a monitor (saved in the workspace).",
                 "화면 캡처", "system", "read", "앱 데이터 폴더 screenshots/에만 저장",
                 "민감 툴 → 승인 필요 / 호출당 비용 1(tool-budget)"),
    ]
