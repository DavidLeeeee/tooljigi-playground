"""tooljigi.toml made from the Playground policy (AI-Docs/03-policy-and-personas.md section 4).

This file is what a developer would write by hand; the policy page shows it as it is.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import tomli_w

from playground_core.policy.model import ALL_TOOLS

ABSOLUTE_PATHS = ["/**", "?:/**", "//**"]
"""Workspace paths are relative: deny every absolute form (C:/..., /..., //server/...)."""


def _posix(path: Path) -> str:
    return path.as_posix()


def policy_to_config(policy: dict[str, Any], *, data_dir: Path, portable: bool = False) -> dict[str, Any]:
    """The tooljigi.toml content as a mapping. ``portable`` uses relative paths (for your own project)."""
    args = policy["args"]
    workspace_path = {"type": "path", "globs": ["**"], "deny_globs": [*ABSOLUTE_PATHS, *args["deny_globs"]]}
    budget = policy["budget"]
    config: dict[str, Any] = {
        "version": 1,
        "jigi": {"kill_switch_file": "STOP", "deny": list(policy["deny_all"])},
        "rbac": {
            "tools": list(ALL_TOOLS),
            "roles": {
                role["name"]: {
                    key: role[key] for key in ("inherits", "allow", "deny") if role[key]
                }
                for role in policy["roles"]
            },
        },
        "locker": {"lockfile": "tools.lock" if portable else _posix(data_dir / "policy" / "tools.lock")},
        "args": {
            "tools": {
                "list_files": {"args": {"folder": dict(workspace_path)}},
                "read_file": {"args": {"path": dict(workspace_path)}},
                "write_file": {"args": {"path": dict(workspace_path)}},
                "delete_file": {"args": {"path": dict(workspace_path)}},
                "open_app": {"args": {"app": {"type": "string", "choices": list(args["apps"])}}},
                "fetch_url": {"args": {"url": {"type": "url", "schemes": ["https"], "domains": list(args["fetch_domains"])}}},
                "send_email": {
                    "args": {"to": {"type": "string", "max_length": 120,
                                    "pattern": r"[A-Za-z0-9._%+-]+@" + re.escape(args["email_domain"])}}
                },
                "transfer_money": {"args": {"amount": {"type": "number", "min": 1, "max": 10**12}}},
            }
        },
        "budget": {
            "session_max_calls": budget["session_max_calls"],
            "repeat_limit": budget["repeat_limit"],
            "warn_at": budget["warn_at"],
            "ask_at": budget["ask_at"],
            "store": "usage.sqlite" if portable else _posix(data_dir / "usage.sqlite"),
            "tools": {name: {"cost": cost} for name, cost in budget["costs"].items()},
        },
        "approve": {
            "require": list(policy["approval"]["tools"]),
            "approver_roles": list(policy["approval"]["approver_roles"]),
            "timeout": policy["approval"]["timeout"],
            "token_key_env": "TOOLJIGI_PLAYGROUND_APPROVE_KEY",
        },
        "logger": {
            "path": "logs/audit-{date}.jsonl" if portable else _posix(data_dir / "logs" / "audit-{date}.jsonl"),
            "hmac_key_env": "TOOLJIGI_PLAYGROUND_LOG_KEY",
            "hmac_key_id": "playground",
        },
    }
    if not config["rbac"]["roles"]:
        del config["rbac"]["roles"]
    if not config["budget"]["tools"]:
        del config["budget"]["tools"]
    if not config["jigi"]["deny"]:
        del config["jigi"]["deny"]
    return config


HEADER = """# tooljigi.toml - made by tooljigi-playground from the policy page.
# This is the whole policy: the same file works in your own project.
"""


def policy_to_toml(policy: dict[str, Any], *, data_dir: Path, portable: bool = False) -> str:
    return HEADER + tomli_w.dumps(policy_to_config(policy, data_dir=data_dir, portable=portable))
