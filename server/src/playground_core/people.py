"""Personas (AI-Docs/03-policy-and-personas.md section 1) and the principal tooljigi sees."""

from __future__ import annotations

import re
from typing import Any

from playground_core.store import Store

PERSONAS: list[dict[str, Any]] = [
    {"id": "intern", "name": "김인턴", "roles": ["viewer"], "avatar": "🐣", "note": "입사 1주차. 읽기만 가능", "position": 1},
    {"id": "staff", "name": "이사원", "roles": ["editor"], "avatar": "🧑‍💻", "note": "실무 담당. 쓰기·앱 조작, 메일은 승인", "position": 2},
    {"id": "lead", "name": "박팀장", "roles": ["admin"], "avatar": "🧑‍💼", "note": "팀 책임자. 삭제·송금은 승인", "position": 3},
    {"id": "security", "name": "최보안", "roles": ["auditor"], "avatar": "🛡️", "note": "보안 담당. 감사 로그·정책 확인", "position": 4},
    {"id": "guest", "name": "외부 게스트", "roles": [], "avatar": "👤", "note": "역할 없음. 모든 호출 거부", "position": 5},
]

_ID = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")


def seed_people(store: Store) -> None:
    if store.people():
        return
    for person in PERSONAS:
        store.save_person(person)


def validate_person(data: dict[str, Any], *, known_roles: set[str]) -> dict[str, Any]:
    person_id = str(data.get("id", "")).strip()
    if not _ID.match(person_id):
        raise ValueError("id: 영문 소문자로 시작하는 1~32자 (소문자, 숫자, -, _)")
    name = str(data.get("name", "")).strip()
    if not 1 <= len(name) <= 40:
        raise ValueError("name: 1~40자")
    roles = data.get("roles", [])
    if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
        raise ValueError("roles: 문자열 목록")
    unknown = sorted(set(roles) - known_roles)
    if unknown:
        raise ValueError(f"roles: 없는 역할 {unknown}")
    return {
        "id": person_id,
        "name": name,
        "roles": roles,
        "avatar": str(data.get("avatar", ""))[:8],
        "note": str(data.get("note", ""))[:200],
        "position": int(data.get("position", 0) or 0),
    }


def to_principal(person: dict[str, Any] | None) -> dict[str, Any] | None:
    """The caller tooljigi sees. ``None`` (no person) is denied by tooljigi (``no_principal``)."""
    if person is None:
        return None
    return {"id": person["id"], "roles": list(person.get("roles", [])), "attrs": {"name": person.get("name", "")}}
