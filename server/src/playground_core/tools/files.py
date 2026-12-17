"""Demo workspace file tools (AI-Docs/02-tools.md B)."""

from __future__ import annotations

from typing import Any, Literal

from playground_core.tools.base import ToolSpec
from playground_core.tools.workspace import Workspace


def file_tools(workspace: Workspace) -> list[ToolSpec]:
    def list_files(folder: str = ".") -> dict[str, Any]:
        """List files in a folder of the demo workspace."""
        return {"folder": folder, "items": workspace.list(folder)}

    def read_file(path: str) -> dict[str, Any]:
        """Read a text file in the demo workspace."""
        return workspace.read(path)

    def write_file(path: str, content: str, mode: Literal["overwrite", "append"] = "overwrite") -> dict[str, Any]:
        """Write text to a file in the demo workspace (overwrite or append)."""
        return workspace.write(path, content, mode)

    def delete_file(path: str) -> dict[str, Any]:
        """Delete a file in the demo workspace (it goes to the recycle bin)."""
        return workspace.delete(path)

    return [
        ToolSpec("list_files", list_files, "List files in the Playground work folder (the system prompt says which folder it is). Relative paths only; other folders on the PC cannot be reached.",
                 "파일 목록", "files", "read", "작업 폴더 밖은 거절", "기본 허용"),
        ToolSpec("read_file", read_file, "Read a text file in the Playground work folder. Relative paths only. Returns up to 8 KB of text.",
                 "파일 읽기", "files", "read", "작업 폴더 밖, 10MB 초과 거절",
                 "프롬프트 인젝션 파일(회의록.txt)을 읽는 입구"),
        ToolSpec("write_file", write_file, "Write text to a file in the Playground work folder. mode: overwrite or append.",
                 "파일 쓰기", "files", "write", "작업 폴더 밖, 1MB 초과, 실행 파일(.exe 등) 거절",
                 "tool-args 경로 규칙 / 사용자 정의 게이트가 AI 작성 표시를 붙임(modify)"),
        ToolSpec("delete_file", delete_file, "Delete a file in the Playground work folder (moved to the recycle bin).",
                 "파일 삭제", "files", "danger", "작업 폴더 밖·폴더 삭제 거절, 휴지통으로 이동",
                 "tool-approve 승인 창"),
    ]
