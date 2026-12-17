"""App settings (SQLite) and secrets (Windows Credential Manager through keyring).

API keys never leave the server: the API returns only whether a key is set and its first 4
characters. If keyring has no backend (some Linux setups), keys live in memory only.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import secrets
import threading
from importlib import resources
from pathlib import Path
from typing import Any

from playground_core.store import Store

log = logging.getLogger("playground.settings")

SERVICE = "tooljigi-playground"
PROVIDERS = ("anthropic", "openai", "google")
DEFAULTS: dict[str, Any] = {
    "provider": "anthropic",
    "model": "",
    "max_tool_calls": 10,
    "injection_defense": True,
    "request_timeout": 300,
    "workspace_folder": "",
    "workspace_read_only": True,
}


def models() -> dict[str, list[str]]:
    """Suggested model names per provider (models.json): the user can type another."""
    text = resources.files("playground_server").joinpath("models.json").read_text(encoding="utf-8")
    data = json.loads(text)
    return {p: list(data.get(p, [])) for p in PROVIDERS}


class Secrets:
    def __init__(self) -> None:
        self._memory: dict[str, str] = {}
        self._lock = threading.Lock()
        self._keyring: Any = None
        try:
            import keyring
            from keyring.backends import fail

            if not isinstance(keyring.get_keyring(), fail.Keyring):
                self._keyring = keyring
        except Exception:
            self._keyring = None
        if self._keyring is None:
            log.warning("no keyring backend: secrets are kept in memory until the server stops")

    @property
    def persistent(self) -> bool:
        return self._keyring is not None

    def get(self, name: str) -> str | None:
        if self._keyring is not None:
            try:
                value = self._keyring.get_password(SERVICE, name)
                if value is not None:
                    return str(value)
            except Exception:
                log.warning("keyring read failed for %s", name)
        with self._lock:
            return self._memory.get(name)

    def set(self, name: str, value: str) -> None:
        if self._keyring is not None:
            try:
                self._keyring.set_password(SERVICE, name, value)
                return
            except Exception:
                log.warning("keyring write failed for %s; keeping it in memory", name)
        with self._lock:
            self._memory[name] = value

    def delete(self, name: str) -> None:
        if self._keyring is not None:
            try:
                self._keyring.delete_password(SERVICE, name)
            except Exception:
                pass
        with self._lock:
            self._memory.pop(name, None)

    def get_or_create(self, name: str, *, fallback: Path | None = None) -> bytes:
        """A random key made once (the audit-log HMAC key, the approval token key).

        Without keyring the key goes to ``fallback`` (a file only this user can read), so the
        audit log still verifies after a restart.
        """
        value = self.get(name)
        if not value and not self.persistent and fallback is not None and fallback.exists():
            value = json.loads(fallback.read_text(encoding="utf-8")).get(name)
        if not value:
            value = secrets.token_hex(32)
            self.set(name, value)
            if not self.persistent and fallback is not None:
                data = json.loads(fallback.read_text(encoding="utf-8")) if fallback.exists() else {}
                data[name] = value
                fallback.write_text(json.dumps(data), encoding="utf-8")
                with contextlib.suppress(OSError):
                    os.chmod(fallback, 0o600)
        return bytes.fromhex(value)


class Settings:
    def __init__(self, store: Store, secret_store: Secrets) -> None:
        self.store = store
        self.secrets = secret_store

    def get(self) -> dict[str, Any]:
        saved = self.store.get_setting("app", {}) or {}
        out = {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}
        if not out["model"]:
            out["model"] = (models().get(out["provider"]) or [""])[0]
        return out

    def public(self) -> dict[str, Any]:
        keys = {}
        for provider in PROVIDERS:
            key = self.api_key(provider)
            keys[provider] = {"set": bool(key), "hint": f"{key[:4]}…" if key else None}
        return {**self.get(), "keys": keys, "models": models(), "keys_persistent": self.secrets.persistent}

    def update(self, data: dict[str, Any]) -> dict[str, Any]:
        current = self.get()
        if "provider" in data:
            if data["provider"] not in PROVIDERS:
                raise ValueError(f"provider must be one of {PROVIDERS}")
            current["provider"] = data["provider"]
        if "model" in data:
            model = str(data["model"]).strip()
            if not model or len(model) > 100 or any(c.isspace() for c in model):
                raise ValueError("model name is required (no spaces, at most 100 characters)")
            current["model"] = model
        if "max_tool_calls" in data:
            n = data["max_tool_calls"]
            if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 20:
                raise ValueError("max_tool_calls must be 1 to 20")
            current["max_tool_calls"] = n
        if "injection_defense" in data:
            current["injection_defense"] = bool(data["injection_defense"])
        if "request_timeout" in data:
            n = data["request_timeout"]
            if not isinstance(n, int) or isinstance(n, bool) or not 30 <= n <= 1800:
                raise ValueError("request_timeout must be 30 to 1800 seconds")
            current["request_timeout"] = n
        if "workspace_folder" in data:
            folder = data["workspace_folder"] or ""
            if not isinstance(folder, str) or len(folder) > 400:
                raise ValueError("workspace_folder must be a path")
            current["workspace_folder"] = folder.strip()
        if "workspace_read_only" in data:
            current["workspace_read_only"] = bool(data["workspace_read_only"])
        self.store.set_setting("app", current)
        return current

    def api_key(self, provider: str) -> str | None:
        return self.secrets.get(f"api-key:{provider}")

    def set_api_key(self, provider: str, key: str) -> None:
        if provider not in PROVIDERS:
            raise ValueError(f"provider must be one of {PROVIDERS}")
        key = key.strip()
        if not 10 <= len(key) <= 500 or any(c.isspace() for c in key):
            raise ValueError("this does not look like an API key")
        self.secrets.set(f"api-key:{provider}", key)

    def delete_api_key(self, provider: str) -> None:
        self.secrets.delete(f"api-key:{provider}")
