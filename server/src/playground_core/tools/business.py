"""Fake business systems: nothing leaves the PC (AI-Docs/02-tools.md E)."""

from __future__ import annotations

from typing import Any

from playground_core.context import person_name
from playground_core.store import Store
from playground_core.tools.base import ToolScopeError, ToolSpec


def business_tools(store: Store) -> list[ToolSpec]:
    def send_email(to: str, subject: str, body: str) -> dict[str, Any]:
        """Send an email (fake outbox in the Playground)."""
        if len(subject) > 200 or len(body) > 20_000:
            raise ToolScopeError("subject or body is too long")
        mail_id = store.send_mail(person_name(), to, subject, body)
        return {"sent": True, "outbox_id": mail_id, "to": to, "subject": subject, "note": "fake outbox, nothing was sent"}

    def transfer_money(to_account: str, amount: int) -> dict[str, Any]:
        """Transfer money in won (fake bank in the Playground)."""
        if not isinstance(amount, int) or amount <= 0:
            raise ToolScopeError("amount must be a positive whole number of won")
        if len(to_account) > 40:
            raise ToolScopeError("account number is too long")
        try:
            done = store.transfer(person_name(), to_account, amount)
        except ValueError as exc:
            raise ToolScopeError(str(exc)) from None
        return {**done, "note": "fake bank, no money moved"}

    return [
        ToolSpec("send_email", send_email, "Send an email. Only company addresses are allowed.",
                 "메일 보내기", "business", "fake", "제목 200자·본문 2만 자 제한, 가짜 보낸편지함에만 기록",
                 "승인 / 사내 도메인만(tool-args) / 제목에 [AI] 자동 표시(modify)"),
        ToolSpec("transfer_money", transfer_money, "Transfer money (amount in Korean won) to an account.",
                 "송금", "business", "fake", "가짜 은행, 잔액 초과 거절",
                 "팀장만 / 사용자 정의 게이트: 10만 원 이하 허용·100만 원 이하 승인·초과 거부"),
    ]
