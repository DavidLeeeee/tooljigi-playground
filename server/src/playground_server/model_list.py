"""The models a provider offers this API key, read live from the provider (old ones included).

The settings screen lists them so an older model can be picked as easily as a new one. If the
provider cannot be reached, the screen falls back to models.json and free typing.
"""

from __future__ import annotations

import json
import re
from functools import cache
from importlib import resources
from typing import Any

import httpx

TIMEOUT = 10.0
# OpenAI's list has every kind of model; keep the ones that chat (tools need chat completions).
_OPENAI_PREFIXES = ("gpt-", "o1", "o3", "o4", "chatgpt-")
_OPENAI_SKIP = ("audio", "realtime", "transcribe", "tts", "image", "search", "embedding", "whisper", "dall-e",
                "moderation", "instruct", "computer-use")
_GOOGLE_SKIP = ("embedding", "aqa", "imagen", "veo", "tts", "image", "native-audio", "live")


_SNAPSHOT = re.compile(r"-(\d{4}-\d{2}-\d{2}|\d{8})$")


@cache
def _tool_models() -> dict[str, Any]:
    text = resources.files("playground_server").joinpath("tool_models.json").read_text(encoding="utf-8")
    return dict(json.loads(text))


def supports_tools(provider: str, model: str) -> bool | None:
    """True if the provider's docs say this model calls tools (tool_models.json); None if not known."""
    entry = _tool_models().get(provider) or {}
    if entry.get("all"):
        return True
    known = entry.get("models", [])
    if model in known or _SNAPSHOT.sub("", model) in known:
        return True
    return None


def documented(provider: str) -> list[str]:
    """The models tool_models.json lists for a provider (newest first)."""
    return list((_tool_models().get(provider) or {}).get("models", []))


def mark(provider: str, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**m, "tools": supports_tools(provider, m["id"])} for m in found]


def _anthropic(data: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for m in data.get("data", []):
        old = m.get("lifecycle") == "deprecated" or bool(m.get("deprecated_at"))
        out.append({"id": m["id"], "label": m.get("display_name") or m["id"], "created": m.get("created_at") or "",
                    "deprecated": old})
    return sorted(out, key=lambda m: m["created"], reverse=True)


def _openai(data: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for m in data.get("data", []):
        mid = str(m.get("id", ""))
        if mid.startswith(_OPENAI_PREFIXES) and not any(s in mid for s in _OPENAI_SKIP):
            out.append({"id": mid, "label": mid, "created": str(m.get("created", 0)).zfill(12), "deprecated": False})
    return sorted(out, key=lambda m: m["created"], reverse=True)


def _google(models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for m in models:
        mid = str(m.get("name", "")).removeprefix("models/")
        if "generateContent" not in (m.get("supportedGenerationMethods") or []) or any(s in mid for s in _GOOGLE_SKIP):
            continue
        out.append({"id": mid, "label": m.get("displayName") or mid, "created": "", "deprecated": False})
    return sorted(out, key=lambda m: m["id"], reverse=True)


async def list_models(provider: str, key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> list[dict[str, Any]]:
    """Models for this key, newest first. Raises httpx.HTTPError if the provider refuses or is unreachable."""
    async with httpx.AsyncClient(timeout=TIMEOUT, transport=transport) as client:
        if provider == "anthropic":
            res = await client.get("https://api.anthropic.com/v1/models", params={"limit": 1000},
                                   headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
            res.raise_for_status()
            return _anthropic(res.json())
        if provider == "openai":
            res = await client.get("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"})
            res.raise_for_status()
            return _openai(res.json())
        if provider == "google":
            models: list[dict[str, Any]] = []
            token = ""
            for _ in range(10):
                params: dict[str, str | int] = {"pageSize": 1000}
                if token:
                    params["pageToken"] = token
                res = await client.get("https://generativelanguage.googleapis.com/v1beta/models", params=params,
                                       headers={"x-goog-api-key": key})
                res.raise_for_status()
                body = res.json()
                models += body.get("models", [])
                token = body.get("nextPageToken") or ""
                if not token:
                    break
            return _google(models)
    raise ValueError(f"unknown provider {provider!r}")
