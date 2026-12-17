"""The default policy decides what AI-Docs/03 promises (the permission matrix)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import tomli_w
from tool_policy_test import assert_cases, load_rbac_policy, rbac_decider
from tooljigi.config import load_config

from playground_core.policy.model import default_policy, validate_policy

# AI-Docs/03 section 2, after every gate (sample arguments). "hidden" = not even listed.
EXPECTED: dict[str, dict[str, str]] = {
    "intern": {"read_file": "allow", "list_files": "allow", "write_file": "hidden", "delete_file": "hidden",
               "list_processes": "hidden", "send_email": "hidden", "transfer_money": "hidden",
               "jigi_whoami": "allow", "jigi_why_denied": "hidden", "format_disk": "hidden"},
    "staff": {"write_file": "modify", "delete_file": "hidden", "take_screenshot": "ask", "send_email": "ask",
              "fetch_url": "allow", "transfer_money": "hidden", "jigi_why_denied": "allow",
              "jigi_policy_summary": "hidden"},
    "lead": {"delete_file": "ask", "transfer_money": "allow", "jigi_policy_summary": "allow",
             "jigi_verify_audit_log": "hidden", "format_disk": "hidden"},
    "security": {"read_file": "hidden", "list_processes": "allow", "jigi_verify_audit_log": "allow",
                 "jigi_policy_summary": "allow", "write_file": "hidden"},
    "guest": {"get_system_info": "hidden", "jigi_whoami": "hidden", "read_file": "hidden"},
}


def test_matrix_matches_the_design(rt: Any) -> None:
    matrix = rt.matrix()
    rows = {row["person"]["id"]: row["cells"] for row in matrix["rows"]}
    wrong = [f"{person}.{tool}: expected {want}, got {rows[person][tool]['verdict']}"
             for person, cells in EXPECTED.items() for tool, want in cells.items()
             if rows[person][tool]["verdict"] != want]
    assert not wrong, "\n".join(wrong)


def test_role_permissions_with_tool_policy_test(rt: Any, tmp_path: Path) -> None:
    rbac = tmp_path / "tool-rbac.toml"  # the [rbac] section on its own, as tool-rbac reads it
    rbac.write_text(tomli_w.dumps({"version": 1, **load_config(rt.paths.policy_file).section("rbac")}), encoding="utf-8")
    decide = rbac_decider(load_rbac_policy(rbac))
    assert_cases(decide, [
        {"name": "viewers only read", "roles": ["viewer"], "allow": ["read_file", "list_files"],
         "deny": ["write_file", "delete_file", "send_email", "transfer_money", "format_disk"]},
        {"name": "nobody formats the disk", "roles": ["admin"], "deny": ["format_disk"]},
        {"name": "auditors do not touch files", "roles": ["auditor"], "deny": ["read_file", "write_file"]},
    ])


def test_validate_policy_refuses_bad_input() -> None:
    policy = default_policy()
    policy["roles"][1]["inherits"] = ["nobody"]
    with pytest.raises(ValueError):
        validate_policy(policy)
    policy = default_policy()
    policy["budget"]["ask_at"] = 0.1
    with pytest.raises(ValueError):
        validate_policy(policy)
    policy = default_policy()
    policy["args"]["email_domain"] = "evil.example\" or 1"
    with pytest.raises(ValueError):
        validate_policy(policy)


def test_policy_versions_and_restore(rt: Any) -> None:
    first = rt.policy_version
    policy = default_policy()
    policy["deny_all"].append("fetch_url")
    second = rt.apply_policy(policy, note="no web")
    assert second > first
    assert rt.check("staff", "fetch_url", {"url": "https://example.com"}).reason
    assert str(rt.check("staff", "fetch_url", {"url": "https://example.com"}).verdict.value) == "deny"
    rt.restore_policy(first)
    assert str(rt.check("staff", "fetch_url", {"url": "https://example.com"}).verdict.value) == "allow"


def test_cannot_remove_a_role_someone_uses(rt: Any) -> None:
    policy = default_policy()
    policy["roles"] = [r for r in policy["roles"] if r["name"] != "auditor"]
    with pytest.raises(ValueError, match="auditor"):
        rt.apply_policy(policy)


def test_previews_leave_no_audit_record(rt: Any) -> None:
    before = len(rt.audit_records(limit=5000))
    rt.matrix()
    rt.check("intern", "delete_file", {"path": "a.txt"})
    assert len(rt.audit_records(limit=5000)) == before
    assert not [e for e in rt.bus.recent(limit=5000) if e["kind"] == "decision"]
