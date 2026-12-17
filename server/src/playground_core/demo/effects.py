"""Playground-only: Tooljigi Effects tools - tooljigi looking at itself (AI-Docs/02-tools.md section 3).

They are tools like any other, so tooljigi checks them too (an intern cannot read the
policy summary). They only tell callers about themselves, never the whole rule set.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from playground_core.context import current_request
from playground_core.tools.base import ToolScopeError, ToolSpec

if TYPE_CHECKING:
    from playground_core.demo.runtime import Runtime


def effects_tools(rt: Runtime) -> list[ToolSpec]:
    def jigi_whoami() -> dict[str, Any]:
        principal = rt.jigi.current_principal()
        if principal is None:
            return {"caller": None}
        person = rt.store.person(principal.id or "") or {}
        return {"id": principal.id, "name": person.get("name"), "roles": list(principal.roles),
                "session": rt.jigi.current_session()}

    def jigi_my_tools() -> dict[str, Any]:
        # A preview, tool by tool, with the real tool objects. Not jigi.filter(names): filter passes
        # each item as the tool definition, and tool-locker cannot read a bare name (AI-Docs/10 I7).
        info = current_request.get()
        person_id = info.person["id"] if info is not None and info.person else None
        names = [spec.name for spec in rt.specs.values()]
        visible = [n for n in names if _verdict(rt.check(person_id, n, None, phase="list")) != "deny"]
        approval = set(rt.policy["approval"]["tools"])
        return {
            "can_use": [n for n in visible if n not in approval],
            "needs_approval": [n for n in visible if n in approval],
            "hidden_count": len(names) - len(visible),
            "note": "transfer_money above the auto limit also needs approval",
        }

    def jigi_can_i(tool: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        if tool not in rt.specs:
            raise ToolScopeError("unknown tool")
        info = current_request.get()
        person_id = info.person["id"] if info is not None and info.person else None
        decision = rt.check(person_id, tool, args or {})  # a preview: no audit record for a question
        verdict = str(getattr(decision.verdict, "value", decision.verdict))
        return {"tool": tool, "verdict": verdict, "reason": decision.reason,
                "needs_approval": verdict == "ask", "ran": False,
                "note": "check() only decides: nothing ran, no budget used, no approval asked"}

    def jigi_why_denied() -> dict[str, Any]:
        principal = rt.jigi.current_principal()
        item = rt.decisions.last_denial(getattr(principal, "id", None))
        if item is None:
            return {"last_denial": None}
        return {"tool": item["tool"], "reason": item["reason"], "gate": item["gate"], "trail": item["trail"]}

    def jigi_my_budget() -> dict[str, Any]:
        session = rt.jigi.current_session()
        if session is None:
            return {"session": None}
        used = rt.budget_usage(session)
        limit = rt.policy["budget"]["session_max_calls"]
        return {"session": session, "calls_used": used.get("calls", 0), "calls_limit": limit,
                "calls_left": max(0, limit - int(used.get("calls", 0))), "cost_used": used.get("cost", 0),
                "repeat_limit": rt.policy["budget"]["repeat_limit"]}

    def jigi_recent_decisions(limit: int = 10) -> dict[str, Any]:
        principal = rt.jigi.current_principal()
        items = rt.decisions.recent(getattr(principal, "id", None), max(1, min(int(limit), 50)))
        return {"decisions": [{k: v for k, v in item.items() if k != "trail"} for item in items]}

    def jigi_verify_audit_log() -> dict[str, Any]:
        return rt.verify_audit_log()

    def jigi_policy_summary() -> dict[str, Any]:
        return {
            "roles": [{"role": r["name"], "label": r["label"], "inherits": r["inherits"], "allow": r["allow"],
                       "deny": r["deny"]} for r in rt.policy["roles"]],
            "denied_for_everyone": rt.policy["deny_all"],
            "needs_approval": rt.policy["approval"]["tools"],
            "approvers": rt.policy["approval"]["approver_roles"],
        }

    def jigi_kill_switch_status() -> dict[str, Any]:
        return {"kill_switch": rt.kill_switch_on()}

    def spec(name: str, func: Any, description: str, label: str, note: str) -> ToolSpec:
        return ToolSpec(name, func, description, label, "effects", "read", "본인 정보만", note)

    return [
        spec("jigi_whoami", jigi_whoami, "Who am I connected as (name, roles, session)?", "내 정보",
             "current_principal / current_session"),
        spec("jigi_my_tools", jigi_my_tools, "Which tools can I use, and which need approval?", "내가 쓸 수 있는 툴",
             "filter(): 목록 단계 판정"),
        spec("jigi_can_i", jigi_can_i, "Would this tool call be allowed? Checks only; nothing runs.",
             "미리 판정", "check(): 판단만 하는 API"),
        spec("jigi_why_denied", jigi_why_denied, "Why was my last tool call denied (gate by gate)?", "거부 이유",
             "Decision.trail: 게이트별 판정"),
        spec("jigi_my_budget", jigi_my_budget, "How much of my session budget is left?", "내 예산",
             "tool-budget usage()"),
        spec("jigi_recent_decisions", jigi_recent_decisions, "My most recent tool call decisions.", "최근 판정",
             "sink 이벤트"),
        spec("jigi_verify_audit_log", jigi_verify_audit_log, "Check that the audit log was not altered.",
             "감사 로그 검증", "tool-logger verify (해시 체인·서명)"),
        spec("jigi_policy_summary", jigi_policy_summary, "Summary of the permission policy by role.", "정책 요약",
             "정책 원본"),
        spec("jigi_kill_switch_status", jigi_kill_switch_status, "Is the kill switch on?", "비상정지 상태",
             "KillSwitch"),
    ]


def _verdict(decision: Any) -> str:
    return str(getattr(decision.verdict, "value", decision.verdict))
