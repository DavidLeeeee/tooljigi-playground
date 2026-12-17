"""Default policy (AI-Docs/03-policy-and-personas.md) and its validation."""

from __future__ import annotations

import copy
import re
from typing import Any

GENERAL_TOOLS = [
    "get_system_info", "list_processes", "take_screenshot",
    "list_files", "read_file", "write_file", "delete_file",
    "open_app", "type_in_notepad", "close_app", "show_notification",
    "fetch_url", "send_email", "transfer_money", "format_disk",
]
EFFECTS_TOOLS = [
    "jigi_whoami", "jigi_my_tools", "jigi_can_i", "jigi_why_denied", "jigi_my_budget",
    "jigi_recent_decisions", "jigi_verify_audit_log", "jigi_policy_summary", "jigi_kill_switch_status",
]
ALL_TOOLS = GENERAL_TOOLS + EFFECTS_TOOLS

_EVERYONE_EFFECTS = ["jigi_whoami", "jigi_my_tools", "jigi_can_i", "jigi_my_budget", "jigi_recent_decisions",
                     "jigi_kill_switch_status"]

DEFAULT_POLICY: dict[str, Any] = {
    "roles": [
        {"name": "viewer", "label": "뷰어", "description": "읽기 전용", "inherits": [],
         "allow": ["get_system_info", "list_files", "read_file", "show_notification", *_EVERYONE_EFFECTS], "deny": []},
        {"name": "editor", "label": "에디터", "description": "작업 폴더 쓰기, 앱 조작", "inherits": ["viewer"],
         "allow": ["list_processes", "take_screenshot", "write_file", "open_app", "type_in_notepad", "close_app",
                   "fetch_url", "send_email", "jigi_why_denied"], "deny": []},
        {"name": "admin", "label": "관리자", "description": "삭제·송금 포함 (일부 승인 필요)", "inherits": ["editor"],
         "allow": ["delete_file", "transfer_money", "jigi_policy_summary"], "deny": []},
        {"name": "auditor", "label": "감사자", "description": "감사 로그·정책 확인", "inherits": [],
         "allow": ["get_system_info", "list_processes", "show_notification", *_EVERYONE_EFFECTS, "jigi_why_denied",
                   "jigi_verify_audit_log", "jigi_policy_summary"], "deny": []},
    ],
    "deny_all": ["format_disk"],
    "approval": {"tools": ["delete_file", "take_screenshot", "send_email"], "approver_roles": ["admin", "auditor"],
                 "timeout": 120},
    "budget": {"session_max_calls": 40, "repeat_limit": 3, "warn_at": 0.8, "ask_at": 0.9,
               "costs": {"take_screenshot": 1, "fetch_url": 0.5}},
    "args": {
        "fetch_domains": ["*.wikipedia.org", "example.com", "*.github.com", "pypi.org"],
        "email_domain": "tooljigi-demo.com",
        "deny_globs": ["**/*.exe", "**/*.bat", "**/*.cmd", "**/*.ps1", "**/*.lnk"],
        "apps": ["notepad", "calculator", "paint", "workspace_folder"],
    },
    "money": {"auto_limit": 100_000, "approval_limit": 1_000_000},
    "ai_mark": True,
}

_NAME = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
_PATTERN = re.compile(r"^[A-Za-z0-9_.*?\-\[\]!]{1,80}$")


def default_policy() -> dict[str, Any]:
    return copy.deepcopy(DEFAULT_POLICY)


def _names(value: object, where: str, *, patterns: bool = False) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{where}: 문자열 목록이어야 합니다")
    rule = _PATTERN if patterns else _NAME
    bad = [v for v in value if not rule.match(v)]
    if bad:
        raise ValueError(f"{where}: 잘못된 이름 {bad}")
    return list(dict.fromkeys(value))


def _number(value: object, where: str, low: float, high: float, *, integer: bool = False) -> Any:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{where}: 숫자여야 합니다")
    if not low <= value <= high:
        raise ValueError(f"{where}: {low}~{high}")
    return int(value) if integer else float(value)


def validate_policy(data: dict[str, Any]) -> dict[str, Any]:
    """Return a clean copy or raise ValueError with a message for the policy page."""
    if not isinstance(data, dict):
        raise ValueError("정책은 객체여야 합니다")
    roles = []
    seen: set[str] = set()
    for i, role in enumerate(data.get("roles", [])):
        if not isinstance(role, dict):
            raise ValueError(f"roles[{i}]: 객체여야 합니다")
        name = str(role.get("name", ""))
        if not _NAME.match(name) or name in seen:
            raise ValueError(f"roles[{i}].name: 잘못되었거나 중복된 이름 {name!r}")
        seen.add(name)
        roles.append({
            "name": name,
            "label": str(role.get("label", name))[:40],
            "description": str(role.get("description", ""))[:200],
            "inherits": _names(role.get("inherits", []), f"roles.{name}.inherits"),
            "allow": _names(role.get("allow", []), f"roles.{name}.allow", patterns=True),
            "deny": _names(role.get("deny", []), f"roles.{name}.deny", patterns=True),
        })
    for role in roles:
        missing = sorted(set(role["inherits"]) - seen)
        if missing:
            raise ValueError(f"roles.{role['name']}.inherits: 없는 역할 {missing}")
    approval = data.get("approval", {})
    budget = data.get("budget", {})
    args = data.get("args", {})
    money = data.get("money", {})
    costs = budget.get("costs", {})
    if not isinstance(costs, dict) or not all(isinstance(k, str) and k in ALL_TOOLS for k in costs):
        raise ValueError("budget.costs: 툴 이름 → 숫자")
    clean = {
        "roles": roles,
        "deny_all": _names(data.get("deny_all", []), "deny_all", patterns=True),
        "approval": {
            "tools": _names(approval.get("tools", []), "approval.tools", patterns=True),
            "approver_roles": _names(approval.get("approver_roles", []), "approval.approver_roles"),
            "timeout": _number(approval.get("timeout", 120), "approval.timeout", 10, 900, integer=True),
        },
        "budget": {
            "session_max_calls": _number(budget.get("session_max_calls", 40), "budget.session_max_calls", 1, 10_000,
                                         integer=True),
            "repeat_limit": _number(budget.get("repeat_limit", 3), "budget.repeat_limit", 1, 100, integer=True),
            "warn_at": _number(budget.get("warn_at", 0.8), "budget.warn_at", 0.1, 1.0),
            "ask_at": _number(budget.get("ask_at", 0.9), "budget.ask_at", 0.1, 1.0),
            "costs": {k: _number(v, f"budget.costs.{k}", 0, 1000) for k, v in costs.items()},
        },
        "args": {
            "fetch_domains": _names(args.get("fetch_domains", []), "args.fetch_domains", patterns=True),
            "email_domain": str(args.get("email_domain", "tooljigi-demo.com")),
            "deny_globs": [str(g) for g in args.get("deny_globs", [])][:50],
            "apps": _names(args.get("apps", []), "args.apps"),
        },
        "money": {
            "auto_limit": _number(money.get("auto_limit", 100_000), "money.auto_limit", 0, 10**12, integer=True),
            "approval_limit": _number(money.get("approval_limit", 1_000_000), "money.approval_limit", 0, 10**12,
                                      integer=True),
        },
        "ai_mark": bool(data.get("ai_mark", True)),
    }
    c: dict[str, Any] = clean
    if not re.fullmatch(r"[a-z0-9.-]{3,80}", c["args"]["email_domain"]):
        raise ValueError("args.email_domain: 도메인 형식")
    if c["budget"]["ask_at"] < c["budget"]["warn_at"]:
        raise ValueError("budget.ask_at은 warn_at 이상이어야 합니다")
    if c["money"]["approval_limit"] < c["money"]["auto_limit"]:
        raise ValueError("money.approval_limit은 auto_limit 이상이어야 합니다")
    return clean


def role_names(policy: dict[str, Any]) -> set[str]:
    return {role["name"] for role in policy["roles"]}
