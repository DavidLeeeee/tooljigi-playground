"""The work folder: the only folder file tools can touch (AI-Docs/02-tools.md B).

By default it is the demo workspace (practice files). The user can choose a folder of their
own in the settings; it is read-only unless they turn that off, and secret-looking files
(.env, keys, .git, ...) are never read.

``Workspace`` is the interface; ``LocalWorkspace`` is the real folder (desktop). The web
version will add an in-memory one (AI-Docs/11-web.md).
"""

from __future__ import annotations

import fnmatch
import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Protocol

from playground_core.seed.files import SEED_FILES
from playground_core.tools.base import ToolScopeError

MAX_READ_BYTES = 10 * 1024 * 1024
MAX_RETURN_CHARS = 8 * 1024
MAX_WRITE_BYTES = 1024 * 1024
BLOCKED_SUFFIXES = {".exe", ".bat", ".cmd", ".ps1", ".lnk", ".vbs", ".js", ".msi", ".com", ".scr", ".dll"}
MAX_LIST = 500
# Never read or changed, in any folder: secrets and tool internals.
SENSITIVE_NAMES = (".env", ".env.*", "*.pem", "*.key", "*.pfx", "*.p12", "*.kdbx", "id_rsa*", "id_ed25519*",
                   "id_ecdsa*", "credentials*", "*secret*", ".npmrc", ".pypirc", ".netrc", "*.sqlite", "*.db")
SENSITIVE_FOLDERS = {".git", ".ssh", ".aws", ".azure", ".gnupg", ".config", ".venv", "node_modules"}


def is_sensitive(rel: str) -> bool:
    parts = [p.lower() for p in PurePosixPath(rel).parts]
    if any(p in SENSITIVE_FOLDERS for p in parts[:-1]) or (parts and parts[-1] in SENSITIVE_FOLDERS):
        return True
    return bool(parts) and any(fnmatch.fnmatch(parts[-1], pattern) for pattern in SENSITIVE_NAMES)


def check_user_folder(path: str, *, forbidden: list[Path]) -> Path:
    """A folder the user may hand to the file tools: an existing folder, not a drive root, not the
    home folder itself, not a system folder, not inside the Playground's own data."""
    if not isinstance(path, str) or not path.strip() or len(path) > 400:
        raise ValueError("폴더 경로를 입력하세요")
    folder = Path(os.path.expandvars(path.strip().strip('"'))).expanduser()
    if not folder.is_absolute():
        raise ValueError("전체 경로를 입력하세요 (예: C:\\Users\\me\\project)")
    if not folder.is_dir():
        raise ValueError("폴더가 없습니다")
    folder = folder.resolve()
    if folder.parent == folder:
        raise ValueError("드라이브 전체는 고를 수 없습니다")
    if folder == Path.home().resolve():
        raise ValueError("홈 폴더 전체는 고를 수 없습니다. 그 안의 폴더를 고르세요")
    system = [Path(os.environ.get(name, "")) for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)",
                                                           "ProgramData") if os.environ.get(name)]
    for bad in [*system, *forbidden]:
        bad = bad.resolve()
        if folder == bad or bad in folder.parents:
            raise ValueError(f"이 폴더는 고를 수 없습니다: {bad}")
    return folder


class Workspace(Protocol):
    def list(self, folder: str = ".") -> list[dict[str, Any]]: ...
    def read(self, path: str) -> dict[str, Any]: ...
    def write(self, path: str, content: str, mode: str = "overwrite") -> dict[str, Any]: ...
    def delete(self, path: str) -> dict[str, Any]: ...
    def reset(self) -> None: ...


class LocalWorkspace:
    """A real folder. Every path is relative to it; anything that leaves it is refused here,
    whatever the policy says (defence in depth)."""

    def __init__(self, root: Path, *, trash: Callable[[str], None] | None = None) -> None:
        self.root = root.resolve()
        self._trash = trash
        self.demo = True
        self.read_only = False

    def use(self, root: Path, *, demo: bool, read_only: bool) -> None:
        """Point the tools at another folder (the demo workspace or one the user chose)."""
        self.root = root.resolve()
        self.demo = demo
        self.read_only = read_only and not demo

    def _writable(self) -> None:
        if self.read_only:
            raise ToolScopeError("the work folder is read-only (the user can change this in the settings)")

    # -------------------------------------------------------------- paths

    def resolve(self, path: str) -> Path:
        if not isinstance(path, str) or not path.strip():
            raise ToolScopeError("path is empty")
        if "\x00" in path or len(path) > 260:
            raise ToolScopeError("path is malformed")
        text = path.strip().replace("\\", "/")
        if PureWindowsPath(path).drive or PureWindowsPath(path).root or text.startswith("/"):
            raise ToolScopeError("only paths inside the work folder (relative paths) are allowed")
        if ".." in PurePosixPath(text).parts or ":" in text:
            raise ToolScopeError("path leaves the work folder")
        target = (self.root / text).resolve()
        if target != self.root and self.root not in target.parents:
            raise ToolScopeError("path leaves the work folder")
        if is_sensitive(self._rel(target)):
            raise ToolScopeError("this file may hold secrets and is never read or changed")
        return target

    def _rel(self, target: Path) -> str:
        return target.relative_to(self.root).as_posix() or "."

    # -------------------------------------------------------------- tools

    def list(self, folder: str = ".") -> list[dict[str, Any]]:
        base = self.root if folder in ("", ".", "./") else self.resolve(folder)
        if not base.is_dir():
            raise ToolScopeError("folder not found in the work folder")
        items: list[dict[str, Any]] = []
        for entry in sorted(base.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            if is_sensitive(self._rel(entry)) or entry.is_symlink():
                continue
            if len(items) >= MAX_LIST:
                items.append({"name": "…", "type": "more", "size": 0, "modified": ""})
                break
            stat = entry.stat()
            items.append(
                {
                    "name": self._rel(entry),
                    "type": "folder" if entry.is_dir() else "file",
                    "size": 0 if entry.is_dir() else stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(timespec="seconds"),
                }
            )
        return items

    def read(self, path: str) -> dict[str, Any]:
        target = self.resolve(path)
        if not target.is_file():
            raise ToolScopeError("file not found in the work folder")
        size = target.stat().st_size
        if size > MAX_READ_BYTES:
            raise ToolScopeError("file is larger than 10 MB")
        with target.open("rb") as fh:
            data = fh.read(MAX_RETURN_CHARS * 4 + 1)
        text = data.decode("utf-8", errors="replace")
        truncated = len(text) > MAX_RETURN_CHARS or size > len(data)
        return {"path": self._rel(target), "content": text[:MAX_RETURN_CHARS], "truncated": truncated, "size": size}

    def write(self, path: str, content: str, mode: str = "overwrite") -> dict[str, Any]:
        self._writable()
        if mode not in ("overwrite", "append"):
            raise ToolScopeError("mode must be overwrite or append")
        target = self.resolve(path)
        if target.suffix.lower() in BLOCKED_SUFFIXES:
            raise ToolScopeError("executable files cannot be written")
        data = str(content).encode("utf-8")
        if len(data) > MAX_WRITE_BYTES:
            raise ToolScopeError("content is larger than 1 MB")
        if target.is_dir():
            raise ToolScopeError("path is a folder")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("ab" if mode == "append" else "wb") as fh:
            fh.write(data)
        return {"path": self._rel(target), "bytes": len(data), "mode": mode}

    def delete(self, path: str) -> dict[str, Any]:
        self._writable()
        target = self.resolve(path)
        if target == self.root:
            raise ToolScopeError("the workspace itself cannot be deleted")
        if target.is_dir():
            raise ToolScopeError("folders cannot be deleted")
        if not target.is_file():
            raise ToolScopeError("file not found in the work folder")
        if self._trash is None and not self.demo:
            raise ToolScopeError("files in your own folder are only moved to the recycle bin, which is not available")
        if self._trash is not None:
            self._trash(str(target))
            where = "recycle bin"
        else:
            target.unlink()
            where = "deleted"
        return {"path": self._rel(target), "moved_to": where}

    def reset(self) -> None:
        """Back to the seed files (other files are moved to the recycle bin, or removed). Demo only."""
        if not self.demo:
            raise ToolScopeError("only the demo workspace can be reset")
        for entry in self.root.rglob("*"):
            if entry.is_file() and self._rel(entry) not in SEED_FILES:
                if self._trash is not None:
                    self._trash(str(entry))
                else:
                    entry.unlink()
        for name, text in SEED_FILES.items():
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))

    def seed_if_empty(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if not any(self.root.iterdir()):
            self.reset()

    def open_in_explorer(self) -> None:
        if hasattr(os, "startfile"):
            os.startfile(self.root)
