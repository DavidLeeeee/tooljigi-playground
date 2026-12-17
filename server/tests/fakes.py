"""A scripted chat model: answers with the tool calls the test gives, then a final text."""

from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class ScriptedModel(BaseChatModel):
    script: list[Any]
    """Each item: a list of (tool, args) calls, or a str (final answer)."""
    seen_tools: list[list[str]] = []  # noqa: RUF012 - pydantic copies it per instance
    turn: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        names = [getattr(t, "name", None) or t.get("name") for t in tools]
        self.seen_tools.append(names)
        return self

    def _next(self) -> AIMessage:
        item = self.script[min(self.turn, len(self.script) - 1)] if self.script else "done"
        self.turn += 1
        if isinstance(item, str):
            return AIMessage(content=item, usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})
        calls = [{"name": name, "args": args, "id": f"call_{self.turn}_{i}", "type": "tool_call"}
                 for i, (name, args) in enumerate(item)]
        return AIMessage(content="", tool_calls=calls,
                         usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})

    def _generate(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None,
                  **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next())])

    async def _agenerate(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None,
                         **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next())])


class MemorySecrets:
    """Secrets without keyring."""

    persistent = False

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, name: str) -> str | None:
        return self.values.get(name)

    def set(self, name: str, value: str) -> None:
        self.values[name] = value

    def delete(self, name: str) -> None:
        self.values.pop(name, None)

    def get_or_create(self, name: str, **_: object) -> bytes:
        if name not in self.values:
            self.values[name] = (name.encode().hex() * 8)[:64]
        return bytes.fromhex(self.values[name])
