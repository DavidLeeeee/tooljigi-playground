"""Where the Playground keeps its data (AI-Docs/01-architecture.md section 3)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppPaths:
    data: Path
    """%LOCALAPPDATA%\\tooljigi-playground"""
    workspace: Path
    """%USERPROFILE%\\Documents\\tooljigi-playground\\demo-workspace"""

    @property
    def db(self) -> Path:
        return self.data / "playground.db"

    @property
    def policy_dir(self) -> Path:
        return self.data / "policy"

    @property
    def policy_file(self) -> Path:
        return self.policy_dir / "tooljigi.toml"

    @property
    def lock_file(self) -> Path:
        return self.policy_dir / "tools.lock"

    @property
    def stop_file(self) -> Path:
        return self.policy_dir / "STOP"

    @property
    def usage_db(self) -> Path:
        return self.data / "usage.sqlite"

    @property
    def logs(self) -> Path:
        return self.data / "logs"

    @property
    def screenshots(self) -> Path:
        """Kept with the app's data, so a folder the user chose is never written to."""
        return self.data / "screenshots"

    def ensure(self) -> AppPaths:
        for folder in (self.data, self.policy_dir, self.logs, self.workspace):
            folder.mkdir(parents=True, exist_ok=True)
        return self

    @classmethod
    def default(cls) -> AppPaths:
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        docs = Path.home() / "Documents"
        return cls(Path(local) / "tooljigi-playground", docs / "tooljigi-playground" / "demo-workspace")

    @classmethod
    def under(cls, root: Path) -> AppPaths:
        """Everything below one folder (tests, portable mode)."""
        return cls(root / "data", root / "demo-workspace")
