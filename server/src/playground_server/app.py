"""HTTP API for the desktop app (AI-Docs/07-api.md). Listens on 127.0.0.1 only; every request
needs the start token (Bearer); browser origins other than the app are refused."""

from __future__ import annotations

import asyncio
import hmac
import inspect
import json
import re
import sys
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from playground_core.demo.runtime import Runtime
from playground_core.integration.jigi_setup import mark_ai_writing, money_rule
from playground_server import diagnostics
from playground_server.agent import ChatManager
from playground_server.settings import Settings
from playground_server.tools.apps import AppTracker

ALLOWED_ORIGINS = ["tauri://localhost", "http://tauri.localhost", "https://tauri.localhost",
                   "http://localhost:1420", "http://127.0.0.1:1420"]
HEARTBEAT = 15.0
CUSTOM_GATES = {name: inspect.getsource(func) for name, func in (("money_rule", money_rule),
                                                                   ("mark_ai_writing", mark_ai_writing))}
_SCREENSHOT = re.compile(r"^(thumb-)?screen-\d{8}-\d{6}\.png$")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


@dataclass
class ServerContext:
    rt: Runtime
    settings: Settings
    chats: ChatManager
    apps: AppTracker
    token: str
    port: int = 0
    model_transport: Any = None  # tests replace the provider's HTTP with a fake


def _verdict(decision: Any) -> dict[str, Any]:
    return {
        "verdict": str(getattr(decision.verdict, "value", decision.verdict)),
        "reason": decision.reason,
        "gate": decision.gate,
        "args": dict(decision.args) if decision.args is not None else None,
        "trail": [{"gate": t.gate, "verdict": str(getattr(t.verdict, "value", t.verdict)), "reason": t.reason}
                  for t in decision.trail],
    }


async def _body(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
    except ValueError:
        raise ApiError(400, "bad_json", "본문이 JSON이 아닙니다") from None
    if not isinstance(data, dict):
        raise ApiError(400, "bad_json", "본문은 JSON 객체여야 합니다")
    return data


def _require(data: dict[str, Any], key: str, kind: type | tuple[type, ...]) -> Any:
    value = data.get(key)
    if not isinstance(value, kind) or (isinstance(value, bool) and kind is not bool):
        raise ApiError(400, "bad_request", f"'{key}' 값이 필요합니다")
    return value


def create_app(ctx: ServerContext) -> FastAPI:
    app = FastAPI(title="tooljigi-playground", docs_url=None, redoc_url=None, openapi_url=None)
    rt = ctx.rt

    @app.middleware("http")
    async def auth(request: Request, call_next: Any) -> Response:
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            return _error(403, "bad_host", "허용되지 않은 호스트")
        origin = request.headers.get("origin")
        if origin is not None and origin not in ALLOWED_ORIGINS:
            return _error(403, "bad_origin", "허용되지 않은 출처")
        header = request.headers.get("authorization", "")
        given = header[7:] if header.startswith("Bearer ") else ""
        if not hmac.compare_digest(given.encode(), ctx.token.encode()):
            return _error(401, "unauthorized", "토큰이 없거나 맞지 않습니다")
        try:
            return await call_next(request)  # type: ignore[no-any-return]
        except ApiError as exc:
            return _error(exc.status, exc.code, exc.message)

    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["*"],
                       allow_headers=["Authorization", "Content-Type"], max_age=600)

    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError) -> Response:
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(ValueError)
    async def value_error(_: Request, exc: ValueError) -> Response:
        return _error(400, "invalid", str(exc)[:300])

    @app.exception_handler(KeyError)
    async def key_error(_: Request, exc: KeyError) -> Response:
        return _error(404, "not_found", f"없음: {exc.args[0] if exc.args else ''}")

    # ------------------------------------------------------------------ state

    def state() -> dict[str, Any]:
        return {"kill_switch": rt.kill_switch_on(), "policy_version": rt.policy_version}

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        info = diagnostics.versions()
        return {"ok": True, "versions": info["packages"], "python": info["python"], "platform": sys.platform,
                "workspace": str(rt.workspace.root), "workspace_demo": rt.workspace.demo,
                "workspace_read_only": rt.workspace.read_only, "data": str(rt.paths.data),
                "stop_file": str(rt.paths.stop_file), **state()}

    @app.get("/api/events/recent")
    async def events_recent(limit: int = 500, request_id: str | None = None, after: int = 0) -> dict[str, Any]:
        return {"events": rt.bus.recent(limit=max(1, min(limit, 10_000)), after=after, request_id=request_id)}

    @app.get("/api/events")
    async def events(request: Request, after: int = 0) -> StreamingResponse:
        queue = rt.bus.subscribe()

        async def stream() -> AsyncIterator[str]:
            try:
                yield ": connected\n\n"
                yield _sse("state", state())
                last = after
                for event in rt.bus.recent(limit=10_000, after=after) if after else []:
                    last = event["seq"]
                    yield _sse("console", event, event["seq"])
                while not await request.is_disconnected():
                    try:
                        event = await asyncio.wait_for(queue.get(), HEARTBEAT)
                    except TimeoutError:
                        yield ": ping\n\n"
                        continue
                    if event["seq"] <= last:
                        continue
                    yield _sse("console", event, event["seq"])
                    if event["kind"] == "approval.requested":
                        yield _sse("approval", event["data"].get("approval", {}))
                    elif event["kind"] in ("kill_switch.on", "kill_switch.off", "policy.reloaded"):
                        yield _sse("state", state())
                    elif event["kind"] == "notification":
                        yield _sse("notification", event.get("data", {}))
            finally:
                rt.bus.unsubscribe(queue)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ------------------------------------------------------------------- test

    @app.post("/api/chat")
    async def chat(request: Request) -> dict[str, Any]:
        data = await _body(request)
        no_caller = bool(data.get("no_caller", False))
        person_id = None if no_caller else _require(data, "person_id", str)
        message = _require(data, "message", str)
        try:
            request_id = ctx.chats.start(person_id, message, no_caller=no_caller)
        except PermissionError:
            raise ApiError(409, "no_api_key", "설정에서 API 키를 입력하세요") from None
        except RuntimeError as exc:
            raise ApiError(429, "busy", str(exc)) from None
        return {"request_id": request_id}

    @app.get("/api/chat/{request_id}")
    async def chat_state(request_id: str) -> dict[str, Any]:
        found = ctx.chats.get(request_id)
        if found is None:
            raise ApiError(404, "not_found", "요청이 없습니다")
        return found

    @app.post("/api/chat/{request_id}/cancel")
    async def chat_cancel(request_id: str) -> dict[str, Any]:
        return {"cancelled": ctx.chats.cancel(request_id)}

    @app.post("/api/manual-run")
    async def manual_run(request: Request) -> dict[str, Any]:
        data = await _body(request)
        no_caller = bool(data.get("no_caller", False))
        person_id = None if no_caller else _require(data, "person_id", str)
        tool = _require(data, "tool", str)
        args = data.get("args") or {}
        if not isinstance(args, dict):
            raise ApiError(400, "bad_request", "'args'는 객체여야 합니다")
        if not no_caller and rt.person(person_id) is None:
            raise ApiError(404, "not_found", "사람이 없습니다")
        try:
            return await rt.run_manual(person_id, tool, args, no_caller=no_caller)
        except TypeError as exc:
            raise ApiError(400, "bad_args", f"인자가 맞지 않습니다: {str(exc)[:200]}") from None

    @app.post("/api/check")
    async def check(request: Request) -> dict[str, Any]:
        data = await _body(request)
        person_id = data.get("person_id")
        tool = _require(data, "tool", str)
        args = data.get("args")
        phase = data.get("phase", "call")
        if phase not in ("call", "list"):
            raise ApiError(400, "bad_request", "phase는 call 또는 list")
        return _verdict(rt.check(person_id, tool, args if isinstance(args, dict) else None, phase=phase))

    @app.post("/api/session/reset")
    async def session_reset(request: Request) -> dict[str, Any]:
        data = await _body(request)
        return {"session": rt.reset_session(_require(data, "person_id", str))}

    # -------------------------------------------------------------- approvals

    @app.get("/api/approvals")
    async def approvals() -> dict[str, Any]:
        return {"approvals": rt.approval_channel.pending()}

    @app.post("/api/approvals/{approval_id}")
    async def approval_answer(approval_id: str, request: Request) -> dict[str, Any]:
        data = await _body(request)
        approved = _require(data, "approved", bool)
        approver = _require(data, "approver_id", str)
        if rt.approval_channel.get(approval_id) is None:
            raise ApiError(404, "not_found", "대기 중인 승인이 없습니다(시간 초과 또는 이미 처리)")
        return {"delivered": rt.resolve_approval(approval_id, approved, approver)}

    # ------------------------------------------------------------------ tools

    @app.get("/api/tools")
    async def tools() -> dict[str, Any]:
        return {"tools": rt.tool_list(), "opened_apps": ctx.apps.items()}

    @app.patch("/api/tools/{name}")
    async def tool_patch(name: str, request: Request) -> dict[str, Any]:
        if name not in rt.specs:
            raise ApiError(404, "not_found", "툴이 없습니다")
        data = await _body(request)
        policy = json.loads(json.dumps(rt.policy))
        changed = []
        if "enabled" in data:
            deny_all = [t for t in policy["deny_all"] if t != name]
            if not data["enabled"]:
                deny_all.append(name)
            policy["deny_all"] = deny_all
            changed.append("켜짐" if data["enabled"] else "꺼짐")
        if "cost" in data:
            cost = data["cost"]
            if not isinstance(cost, int | float) or isinstance(cost, bool) or not 0 <= cost <= 100:
                raise ApiError(400, "invalid", "비용은 0~100")
            policy["budget"]["costs"][name] = cost
            changed.append(f"비용 {cost}")
        if "approval" in data:
            tools_ = [t for t in policy["approval"]["tools"] if t != name]
            if data["approval"]:
                tools_.append(name)
            policy["approval"]["tools"] = tools_
            changed.append("승인 필요" if data["approval"] else "승인 없음")
        version = rt.apply_policy(policy, note=f"{name}: {', '.join(changed) or '변경 없음'}")
        return {"policy_version": version}

    @app.post("/api/tools/{name}/tamper")
    async def tool_tamper(name: str) -> dict[str, Any]:
        rt.tamper(name)
        return {"ok": True}

    @app.post("/api/tools/{name}/restore")
    async def tool_restore(name: str) -> dict[str, Any]:
        rt.restore(name)
        return {"ok": True}

    @app.post("/api/locker/relock")
    async def relock() -> dict[str, Any]:
        rt.relock()
        return {"ok": True}

    @app.post("/api/workspace/reset")
    async def workspace_reset() -> dict[str, Any]:
        if not rt.workspace.demo:
            raise ApiError(409, "not_demo", "내 폴더는 초기화할 수 없습니다. 데모 작업 폴더에서만 됩니다")
        rt.workspace.reset()
        rt.bus.emit("SYS", "workspace.reset", "작업 폴더 초기화")
        return {"ok": True}

    @app.post("/api/workspace/open")
    async def workspace_open() -> dict[str, Any]:
        rt.workspace.open_in_explorer()
        return {"ok": True}

    @app.get("/api/workspace")
    async def workspace_list() -> dict[str, Any]:
        return {**rt.workspace_info(), "files": rt.workspace.list(".")}

    @app.get("/api/screenshots/{name}")
    async def screenshot(name: str) -> FileResponse:
        if not _SCREENSHOT.match(name):
            raise ApiError(404, "not_found", "없음")
        path = rt.paths.screenshots / name
        if not path.is_file():
            raise ApiError(404, "not_found", "없음")
        return FileResponse(path, media_type="image/png")

    @app.get("/api/business")
    async def business() -> dict[str, Any]:
        return {"outbox": rt.store.outbox(), "balance": rt.store.balance(), "bank": rt.store.bank_history()}

    @app.post("/api/business/reset")
    async def business_reset() -> dict[str, Any]:
        rt.store.reset_business()
        return {"ok": True}

    # ---------------------------------------------------------- policy/people

    @app.get("/api/policy")
    async def policy() -> dict[str, Any]:
        return {"policy": rt.policy, "version": rt.policy_version,
                "toml": rt.paths.policy_file.read_text(encoding="utf-8"), "portable_toml": rt.portable_toml(),
                "custom_gates": CUSTOM_GATES}

    @app.put("/api/policy")
    async def policy_put(request: Request) -> dict[str, Any]:
        data = await _body(request)
        note = data.pop("_note", "") if isinstance(data.get("_note"), str) else ""
        return {"version": rt.apply_policy(data.get("policy", data), note=note)}

    @app.get("/api/policy/versions")
    async def policy_versions() -> dict[str, Any]:
        return {"versions": rt.store.policy_versions()}

    @app.get("/api/policy/versions/{version}")
    async def policy_version(version: int) -> dict[str, Any]:
        item = rt.store.policy_version(version)
        if item is None:
            raise ApiError(404, "not_found", "버전이 없습니다")
        return item

    @app.post("/api/policy/versions/{version}/restore")
    async def policy_restore(version: int) -> dict[str, Any]:
        return {"version": rt.restore_policy(version)}

    @app.get("/api/policy/matrix")
    async def matrix() -> dict[str, Any]:
        return await asyncio.to_thread(rt.matrix)

    @app.get("/api/people")
    async def people() -> dict[str, Any]:
        return {"people": rt.people()}

    @app.post("/api/people")
    async def person_add(request: Request) -> dict[str, Any]:
        data = await _body(request)
        if rt.person(str(data.get("id", ""))) is not None:
            raise ApiError(409, "exists", "같은 ID가 있습니다")
        return rt.save_person(data)

    @app.put("/api/people/{person_id}")
    async def person_put(person_id: str, request: Request) -> dict[str, Any]:
        if rt.person(person_id) is None:
            raise ApiError(404, "not_found", "사람이 없습니다")
        data = await _body(request)
        return rt.save_person({**data, "id": person_id})

    @app.delete("/api/people/{person_id}")
    async def person_delete(person_id: str) -> dict[str, Any]:
        return {"deleted": rt.delete_person(person_id)}

    @app.get("/api/people/{person_id}/overview")
    async def person_overview(person_id: str) -> dict[str, Any]:
        person = rt.person(person_id)
        if person is None:
            raise ApiError(404, "not_found", "사람이 없습니다")
        visible = [name for name in rt.specs
                   if str(getattr((d := rt.check(person_id, name, None, phase="list")).verdict, "value",
                                  d.verdict)) != "deny"]
        session = rt.session_for(person_id)
        return {"person": person, "session": session, "visible_tools": visible,
                "recent": rt.decisions.recent(person_id, 20), "budget": rt.budget_usage(session),
                "budget_limit": rt.policy["budget"]["session_max_calls"]}

    # ------------------------------------------------------------ kill switch

    @app.get("/api/kill-switch")
    async def kill_get() -> dict[str, Any]:
        return {"on": rt.kill_switch_on(), "stop_file": str(rt.paths.stop_file)}

    @app.put("/api/kill-switch")
    async def kill_put(request: Request) -> dict[str, Any]:
        data = await _body(request)
        return {"on": rt.set_kill_switch(_require(data, "on", bool))}

    # ------------------------------------------------------------------- logs

    @app.get("/api/audit")
    async def audit(person: str | None = None, tool: str | None = None, verdict: str | None = None,
                    limit: int = 500) -> dict[str, Any]:
        rows = await asyncio.to_thread(rt.audit_records, limit=max(1, min(limit, 5000)), person=person, tool=tool,
                                       verdict=verdict)
        return {"records": rows, "files": [p.name for p in rt.audit_files()], "folder": str(rt.paths.logs)}

    @app.post("/api/audit/verify")
    async def audit_verify() -> dict[str, Any]:
        return await asyncio.to_thread(rt.verify_audit_log)

    @app.post("/api/audit/tamper-demo")
    async def audit_tamper() -> dict[str, Any]:
        return await asyncio.to_thread(rt.tamper_demo)

    @app.get("/api/diagnostics/log")
    async def diag_log(tail: int = 500, level: str | None = None) -> dict[str, Any]:
        return {"lines": diagnostics.read_log(rt.paths.logs, tail=tail, level=level)}

    @app.post("/api/diagnostics/bundle")
    async def diag_bundle(request: Request) -> dict[str, Any]:
        data = await _body(request)
        path = await asyncio.to_thread(diagnostics.make_bundle, rt, include_audit=bool(data.get("include_audit")))
        return {"path": str(path)}

    # --------------------------------------------------------------- settings

    @app.get("/api/settings")
    async def settings_get() -> dict[str, Any]:
        return ctx.settings.public()

    @app.put("/api/settings")
    async def settings_put(request: Request) -> dict[str, Any]:
        data = await _body(request)
        if "workspace_folder" in data or "workspace_read_only" in data:
            conf = ctx.settings.get()
            folder = data.get("workspace_folder", conf["workspace_folder"]) or ""
            read_only = bool(data.get("workspace_read_only", conf["workspace_read_only"]))
            if not isinstance(folder, str):
                raise ApiError(400, "invalid", "폴더 경로가 필요합니다")
            rt.set_workspace(folder or None, read_only=read_only)  # ValueError -> 400, nothing saved
        ctx.settings.update(data)
        return ctx.settings.public()

    @app.put("/api/settings/api-key")
    async def key_put(request: Request) -> dict[str, Any]:
        data = await _body(request)
        ctx.settings.set_api_key(_require(data, "provider", str), _require(data, "key", str))
        rt.bus.emit("SYS", "settings.api_key", f"API 키 저장: {data['provider']}")
        return ctx.settings.public()

    @app.delete("/api/settings/api-key/{provider}")
    async def key_delete(provider: str) -> dict[str, Any]:
        ctx.settings.delete_api_key(provider)
        return ctx.settings.public()

    @app.get("/api/settings/models/{provider}")
    async def provider_models(provider: str) -> dict[str, Any]:
        """Every chat model this key can use, old ones included (live from the provider)."""
        from playground_server.model_list import list_models
        from playground_server.settings import PROVIDERS, models

        if provider not in PROVIDERS:
            raise ApiError(404, "not_found", "제공사가 없습니다")
        from playground_server.model_list import documented, mark

        ids = list(dict.fromkeys([*documented(provider), *models().get(provider, [])]))
        fallback = mark(provider, [{"id": m, "label": m, "created": "", "deprecated": False} for m in ids])
        key = ctx.settings.api_key(provider)
        if not key:
            return {"models": fallback, "source": "fallback",
                    "error": "API 키를 저장하면 이 키로 쓸 수 있는 모델을 제공사에서 직접 받아옵니다. 지금은 문서 기준 목록입니다"}
        try:
            found = await list_models(provider, key, transport=ctx.model_transport)
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"[:300].replace(key, "***")
            return {"models": fallback, "source": "fallback", "error": f"목록을 못 불러왔습니다 ({message})"}
        return {"models": mark(provider, found), "source": "live", "error": None}

    @app.post("/api/settings/api-key/{provider}/test")
    async def key_test(provider: str) -> dict[str, Any]:
        return await ctx.chats.test_key(provider)

    return app


def _sse(event: str, data: Any, seq: int | None = None) -> str:
    head = f"id: {seq}\n" if seq is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)
