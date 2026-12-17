"""② Build the Jigi: gates, audit log, how to read the caller. The only setup file.

① is tooljigi.toml (rules). ③ is connect.py (one line where tools run).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from tool_approve import ApprovalGate
from tool_args import ArgsGuard
from tool_budget import BudgetGate
from tool_locker import ToolLocker
from tool_logger import LoggerSink
from tool_rbac import RBACGate
from tooljigi import FunctionGate, Jigi
from tooljigi.config import load_config

AI_FOOTER = "\n\n— tooljigi-playground AI가 작성"


@dataclass(frozen=True)
class Setup:
    jigi: Jigi
    approvals: ApprovalGate
    """Your approval page answers with ``approvals.resolve(request_id, answer)``."""


def build_jigi(
    policy_file: Path,
    *,
    to_principal: Callable[[Any], Any],
    approval_channel: object,
    extra_sinks: Iterable[object] = (),
    money: dict[str, int] | None = None,
    ai_mark: bool = True,
    audit: bool = True,
) -> Setup:
    """The Jigi for one version of the policy. Each gate reads its own section of tooljigi.toml.

    ``audit=False`` leaves out the audit log (the Playground's previews: "what would happen if").
    """
    config = load_config(policy_file)
    approvals = ApprovalGate.from_config(config.section("approve"), channel=approval_channel)
    custom = [FunctionGate("money", money_rule(**(money or {})))]
    if ai_mark:
        custom.append(FunctionGate("ai_mark", mark_ai_writing))
    sinks: list[object] = [LoggerSink, *extra_sinks]
    if not audit:
        sinks = list(extra_sinks)
        config = replace(config, sections={k: v for k, v in config.sections.items() if k != "logger"})
    jigi = Jigi(
        [RBACGate, ToolLocker, ArgsGuard, BudgetGate, approvals, *custom],
        config=config,
        sinks=sinks,
        principal=to_principal,
    )
    return Setup(jigi, approvals)


# ------------------------------------------------------------------ custom gates
# Your own rules are plain functions: return None (no opinion), or a verdict.


def money_rule(auto_limit: int = 100_000, approval_limit: int = 1_000_000) -> Callable[[Any], Any]:
    """Transfers: small ones are left to the other gates, larger ones need approval, huge ones are denied."""

    def check(ctx: Any) -> dict[str, str] | None:
        if ctx.tool != "transfer_money" or ctx.phase != "call":
            return None
        amount = (ctx.args or {}).get("amount")
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            return {"verdict": "deny", "reason": "invalid_amount"}
        if amount <= auto_limit:
            return None
        if amount <= approval_limit:
            return {"verdict": "ask", "reason": "large_transfer"}
        return {"verdict": "deny", "reason": "transfer_limit"}

    return check


def mark_ai_writing(ctx: Any) -> dict[str, Any] | None:
    """Mark what the AI writes (shows ``modify``). Returns the same arguments once marked,
    because every gate checks the final arguments again after a modify."""
    if ctx.phase != "call" or ctx.args is None:
        return None
    args = dict(ctx.args)
    if ctx.tool == "send_email":
        subject = str(args.get("subject", ""))
        if not subject.startswith("[AI] "):
            return {"verdict": "modify", "reason": "ai_mark", "args": {**args, "subject": "[AI] " + subject}}
    if ctx.tool == "write_file":
        content = str(args.get("content", ""))
        if not content.endswith(AI_FOOTER):
            return {"verdict": "modify", "reason": "ai_mark", "args": {**args, "content": content + AI_FOOTER}}
    return None
