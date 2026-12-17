from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fakes import MemorySecrets, ScriptedModel

from playground_core.paths import AppPaths
from playground_server.app import ServerContext
from playground_server.main import build_context

TOKEN = "t" * 43


class ModelBox:
    """Tests put the next scripted model here."""

    def __init__(self) -> None:
        self.model: ScriptedModel = ScriptedModel(script=["done"])

    def factory(self, conf: dict[str, Any], key: str) -> ScriptedModel:
        return self.model


@pytest.fixture
def models() -> ModelBox:
    return ModelBox()


@pytest.fixture
def ctx(tmp_path: Path, models: ModelBox) -> Iterator[ServerContext]:
    context = build_context(AppPaths.under(tmp_path), TOKEN, secret_store=MemorySecrets(),  # type: ignore[arg-type]
                            model_factory=models.factory, use_trash=False)
    context.settings.set_api_key("anthropic", "sk-ant-test-0123456789abcdef")
    yield context
    context.rt.store.close()


@pytest.fixture
def rt(ctx: ServerContext) -> Any:
    return ctx.rt
