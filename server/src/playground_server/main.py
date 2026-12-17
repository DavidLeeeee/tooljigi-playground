"""Start the server as the desktop app's sidecar.

The app writes a random token on stdin, the server answers ``READY port=<port>`` on stdout and
listens on 127.0.0.1 only. When stdin closes (the app quit), the server stops.

Development: ``playground-server --dev`` uses port 8765 and the token in TOOLJIGI_PLAYGROUND_TOKEN
(or ``dev-token``), and does not watch stdin.
"""

from __future__ import annotations

import argparse
import logging
import os
import secrets
import socket
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import uvicorn

from playground_core.demo.runtime import Runtime
from playground_core.paths import AppPaths
from playground_server import diagnostics
from playground_server.agent import ChatManager, ModelFactory, make_tools
from playground_server.app import ServerContext, create_app
from playground_server.settings import Secrets, Settings
from playground_server.tools.apps import AppTracker, app_tools
from playground_server.tools.notify import notify_tools
from playground_server.tools.system import system_tools
from playground_server.tools.web import web_tools

log = logging.getLogger("playground.server")


def _trash() -> Callable[[str], None] | None:
    try:
        from send2trash import send2trash
    except ImportError:
        return None
    return send2trash  # type: ignore[no-any-return]


def build_context(paths: AppPaths, token: str, *, secret_store: Secrets | None = None,
                  model_factory: ModelFactory | None = None, use_trash: bool = True,
                  web_transport: Any = None, debug: bool = False) -> ServerContext:
    secret_store = secret_store or Secrets()
    paths.ensure()
    fallback = paths.data / "secrets.json"
    log_key = secret_store.get_or_create("audit-log-hmac", fallback=fallback)
    approve_key = secret_store.get_or_create("approval-token", fallback=fallback)
    tracker = AppTracker()
    holder: dict[str, Runtime] = {}

    extra = [
        *system_tools(paths.screenshots),
        *app_tools(lambda: holder["rt"].workspace.root, tracker, lambda: holder["rt"].kill_switch_on()),
        *web_tools(lambda: list(holder["rt"].policy["args"]["fetch_domains"]), transport=web_transport),
    ]
    from playground_core.observability.events import EventBus

    bus = EventBus(folder=paths.logs)
    diagnostics.setup_logging(paths.logs, bus, debug=debug)
    rt = Runtime(paths, log_key=log_key, approve_key=approve_key, extra_specs=[*extra, *notify_tools(bus)],
                 trash=_trash() if use_trash else None, bus=bus)
    holder["rt"] = rt
    tools = make_tools(rt)
    rt.set_tool_objects(dict(tools))
    settings = Settings(rt.store, secret_store)
    conf = settings.get()
    if conf["workspace_folder"]:
        try:
            rt.set_workspace(conf["workspace_folder"], read_only=conf["workspace_read_only"])
        except ValueError as exc:
            bus.emit("SYS", "workspace.missing", f"고른 작업 폴더를 쓸 수 없어 데모 작업 폴더를 씁니다: {exc}", level="warn")
    chats = ChatManager(rt, settings, tools, model_factory)
    bus.emit("SYS", "server.start", f"서버 시작 · 툴 {len(rt.specs)}개 · 정책 v{rt.policy_version}",
             data={"workspace": str(paths.workspace), "versions": diagnostics.versions()["packages"]})
    return ServerContext(rt=rt, settings=settings, chats=chats, apps=tracker, token=token)


def _watch_stdin(server: uvicorn.Server) -> None:
    for _ in sys.stdin:
        pass
    server.should_exit = True


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="playground-server")
    parser.add_argument("--dev", action="store_true", help="fixed port 8765, token from TOOLJIGI_PLAYGROUND_TOKEN")
    parser.add_argument("--data", type=Path, help="keep everything under this folder (portable mode)")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--debug", action="store_true", help="DEBUG logs from tooljigi")
    args = parser.parse_args(argv)

    if args.dev:
        token = os.environ.get("TOOLJIGI_PLAYGROUND_TOKEN", "dev-token")
        port = args.port or 8765
    else:
        token = sys.stdin.readline().strip()
        if len(token) < 32:
            print("ERROR token missing on stdin", flush=True)
            raise SystemExit(2)
        port = args.port or 0
    paths = AppPaths.under(args.data) if args.data else AppPaths.default()
    ctx = build_context(paths, token, debug=args.debug)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.listen(64)
    ctx.port = sock.getsockname()[1]
    config = uvicorn.Config(create_app(ctx), log_level="warning", access_log=False, lifespan="off")
    server = uvicorn.Server(config)
    if not args.dev:
        threading.Thread(target=_watch_stdin, args=(server,), daemon=True).start()
    print(f"READY port={ctx.port}", flush=True)
    if args.dev:
        print(f"dev server: http://127.0.0.1:{ctx.port}  token={token}", flush=True)
    server.run(sockets=[sock])


def new_token() -> str:
    return secrets.token_urlsafe(32)


if __name__ == "__main__":
    main()
