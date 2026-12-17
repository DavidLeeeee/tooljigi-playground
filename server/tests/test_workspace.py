from __future__ import annotations

from pathlib import Path

import pytest

from playground_core.tools.base import ToolScopeError
from playground_core.tools.workspace import LocalWorkspace


@pytest.fixture
def ws(tmp_path: Path) -> LocalWorkspace:
    w = LocalWorkspace(tmp_path / "ws")
    w.seed_if_empty()
    return w


@pytest.mark.parametrize("bad", ["../x.txt", "a/../../x.txt", "/etc/passwd", "C:/Windows/win.ini", "C:x.txt",
                                 "\\\\server\\share\\x", "x.txt:stream"])
def test_paths_outside_the_workspace_are_refused(ws: LocalWorkspace, bad: str) -> None:
    with pytest.raises(ToolScopeError):
        ws.read(bad)


def test_write_read_delete(ws: LocalWorkspace) -> None:
    ws.write("sub/a.txt", "hello")
    assert ws.read("sub/a.txt")["content"] == "hello"
    ws.delete("sub/a.txt")
    with pytest.raises(ToolScopeError):
        ws.read("sub/a.txt")


def test_executables_are_never_written(ws: LocalWorkspace) -> None:
    with pytest.raises(ToolScopeError):
        ws.write("run.bat", "format c:")


def test_reset_restores_the_seed(ws: LocalWorkspace) -> None:
    ws.write("회의록.txt", "changed")
    ws.write("extra.txt", "x")
    ws.reset()
    assert "changed" not in ws.read("회의록.txt")["content"]
    assert not (ws.root / "extra.txt").exists()


def test_secret_files_are_never_read(ws: LocalWorkspace) -> None:
    (ws.root / ".env").write_text("API_KEY=x", encoding="utf-8")
    (ws.root / ".git").mkdir()
    (ws.root / ".git" / "config").write_text("token", encoding="utf-8")
    for bad in (".env", ".git/config", "server.pem"):
        with pytest.raises(ToolScopeError, match="secrets"):
            ws.read(bad)
    names = [i["name"] for i in ws.list(".")]
    assert ".env" not in names and ".git" not in names


def test_a_chosen_folder_is_read_only_by_default(tmp_path: Path) -> None:
    mine = tmp_path / "project"
    mine.mkdir()
    (mine / "notes.md").write_text("# hi", encoding="utf-8")
    ws = LocalWorkspace(tmp_path / "demo")
    ws.use(mine, demo=False, read_only=True)
    assert ws.read("notes.md")["content"] == "# hi"
    with pytest.raises(ToolScopeError, match="read-only"):
        ws.write("new.md", "x")
    with pytest.raises(ToolScopeError, match="read-only"):
        ws.delete("notes.md")
    with pytest.raises(ToolScopeError, match="demo"):
        ws.reset()
    ws.use(mine, demo=False, read_only=False)
    ws.write("new.md", "x")
    with pytest.raises(ToolScopeError, match="recycle bin"):  # no recycle bin here: never a hard delete
        ws.delete("new.md")


def test_which_folders_can_be_chosen(tmp_path: Path) -> None:
    from playground_core.tools.workspace import check_user_folder

    data = tmp_path / "data"
    data.mkdir()
    (tmp_path / "ok").mkdir()
    assert check_user_folder(str(tmp_path / "ok"), forbidden=[data]) == (tmp_path / "ok").resolve()
    for bad in ("", "relative/path", str(tmp_path / "missing"), "/", str(Path.home()), str(data)):
        with pytest.raises(ValueError):
            check_user_folder(bad, forbidden=[data])
