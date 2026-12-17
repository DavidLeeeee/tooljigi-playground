"""SQLite storage: people, settings, policy versions and the fake business data."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS people (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    roles TEXT NOT NULL,
    avatar TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS policy_versions (
    version INTEGER PRIMARY KEY,
    policy TEXT NOT NULL,
    toml TEXT NOT NULL,
    created_at REAL NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender TEXT NOT NULL,
    recipient TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    sent_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS bank (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender TEXT NOT NULL,
    to_account TEXT NOT NULL,
    amount INTEGER NOT NULL,
    balance_after INTEGER NOT NULL,
    at REAL NOT NULL
);
"""

START_BALANCE = 10_000_000


class Store:
    """A small thread-safe wrapper around one SQLite file."""

    def __init__(self, path: Path | str) -> None:
        self._path = str(path)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self._path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def query(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self._db.execute(sql, args).fetchall()]

    # ------------------------------------------------------------- settings

    def get_setting(self, key: str, default: Any = None) -> Any:
        rows = self.query("SELECT value FROM settings WHERE key = ?", key)
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key: str, value: Any) -> None:
        with self._tx() as db:
            db.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(value, ensure_ascii=False)),
            )

    # --------------------------------------------------------------- people

    def people(self) -> list[dict[str, Any]]:
        rows = self.query("SELECT * FROM people ORDER BY position, name")
        for row in rows:
            row["roles"] = json.loads(row["roles"])
        return rows

    def person(self, person_id: str) -> dict[str, Any] | None:
        rows = self.query("SELECT * FROM people WHERE id = ?", person_id)
        if not rows:
            return None
        rows[0]["roles"] = json.loads(rows[0]["roles"])
        return rows[0]

    def save_person(self, person: dict[str, Any]) -> None:
        with self._tx() as db:
            db.execute(
                "INSERT INTO people(id, name, roles, avatar, note, position, updated_at) VALUES(?,?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET name=excluded.name, roles=excluded.roles, avatar=excluded.avatar, "
                "note=excluded.note, position=excluded.position, updated_at=excluded.updated_at",
                (
                    person["id"],
                    person["name"],
                    json.dumps(list(person.get("roles", [])), ensure_ascii=False),
                    person.get("avatar", ""),
                    person.get("note", ""),
                    int(person.get("position", 0)),
                    time.time(),
                ),
            )

    def delete_person(self, person_id: str) -> bool:
        with self._tx() as db:
            return db.execute("DELETE FROM people WHERE id = ?", (person_id,)).rowcount > 0

    # --------------------------------------------------------------- policy

    def latest_policy(self) -> dict[str, Any] | None:
        rows = self.query("SELECT * FROM policy_versions ORDER BY version DESC LIMIT 1")
        if not rows:
            return None
        row = rows[0]
        return {"version": row["version"], "policy": json.loads(row["policy"]), "toml": row["toml"]}

    def policy_version(self, version: int) -> dict[str, Any] | None:
        rows = self.query("SELECT * FROM policy_versions WHERE version = ?", version)
        if not rows:
            return None
        row = rows[0]
        return {"version": row["version"], "policy": json.loads(row["policy"]), "toml": row["toml"], "note": row["note"]}

    def policy_versions(self) -> list[dict[str, Any]]:
        return self.query("SELECT version, created_at, note FROM policy_versions ORDER BY version DESC")

    def add_policy_version(self, policy: dict[str, Any], toml_text: str, note: str = "") -> int:
        with self._tx() as db:
            row = db.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM policy_versions").fetchone()
            version = int(row[0])
            db.execute(
                "INSERT INTO policy_versions(version, policy, toml, created_at, note) VALUES(?,?,?,?,?)",
                (version, json.dumps(policy, ensure_ascii=False), toml_text, time.time(), note),
            )
            return version

    # -------------------------------------------------- fake business data

    def send_mail(self, sender: str, recipient: str, subject: str, body: str) -> int:
        with self._tx() as db:
            cur = db.execute(
                "INSERT INTO outbox(sender, recipient, subject, body, sent_at) VALUES(?,?,?,?,?)",
                (sender, recipient, subject, body, time.time()),
            )
            return int(cur.lastrowid or 0)

    def outbox(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM outbox ORDER BY id DESC LIMIT ?", limit)

    def balance(self) -> int:
        rows = self.query("SELECT balance_after FROM bank ORDER BY id DESC LIMIT 1")
        return int(rows[0]["balance_after"]) if rows else START_BALANCE

    def transfer(self, sender: str, to_account: str, amount: int) -> dict[str, Any]:
        with self._tx() as db:
            row = db.execute("SELECT balance_after FROM bank ORDER BY id DESC LIMIT 1").fetchone()
            balance = int(row[0]) if row else START_BALANCE
            if amount > balance:
                raise ValueError("insufficient balance")
            after = balance - amount
            cur = db.execute(
                "INSERT INTO bank(sender, to_account, amount, balance_after, at) VALUES(?,?,?,?,?)",
                (sender, to_account, amount, after, time.time()),
            )
            return {"transaction_id": int(cur.lastrowid or 0), "amount": amount, "balance": after}

    def bank_history(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM bank ORDER BY id DESC LIMIT ?", limit)

    def reset_business(self) -> None:
        with self._tx() as db:
            db.execute("DELETE FROM outbox")
            db.execute("DELETE FROM bank")
