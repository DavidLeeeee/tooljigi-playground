from __future__ import annotations

import tomllib
from pathlib import Path

from tooljigi.config import load_config

from playground_core.policy.model import default_policy
from playground_core.policy.toml import ABSOLUTE_PATHS, policy_to_toml


def test_generated_toml_loads_and_keeps_paths_out(tmp_path: Path) -> None:
    text = policy_to_toml(default_policy(), data_dir=tmp_path)
    path = tmp_path / "tooljigi.toml"
    path.write_text(text, encoding="utf-8")
    config = load_config(path)
    args = config.section("args")
    rule = args["tools"]["read_file"]["args"]["path"]
    assert all(g in rule["deny_globs"] for g in ABSOLUTE_PATHS)
    assert config.section("logger")["hmac_key_env"] == "TOOLJIGI_PLAYGROUND_LOG_KEY"
    assert "sk-" not in text


def test_portable_toml_uses_relative_paths(tmp_path: Path) -> None:
    data = tomllib.loads(policy_to_toml(default_policy(), data_dir=tmp_path / "secret-place", portable=True))
    assert data["locker"]["lockfile"] == "tools.lock"
    assert data["budget"]["store"] == "usage.sqlite"
    assert "secret-place" not in str(data)
