from __future__ import annotations

import os
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.9
    import tomli as tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass
class BotConfig:
    token_env: str = "DISCORD_BRIDGE_TOKEN"
    allowed_user_ids: set[int] = field(default_factory=set)
    allowed_channel_ids: set[int] = field(default_factory=set)
    demo_channel_ids: set[int] = field(default_factory=set)
    allow_bot_messages: bool = False
    prefix: str = "!"


@dataclass
class ClaudeConfig:
    runtime: str = "api"  # "api" = Claude Code CLI + API key; "ui" = desktop app
    app_name: str = "Claude"
    project_name: str = ""
    project_dir: str = ""
    api_key_env: str = "ANTHROPIC_API_KEY"
    claude_bin: str = "claude"
    permission_mode: str = "acceptEdits"
    timeout_sec: float = 900
    poll_sec: float = 2.0
    stable_polls: int = 3


@dataclass
class CuaConfig:
    binary: str = ""


@dataclass
class Config:
    bot: BotConfig
    claude: ClaudeConfig
    path: Path
    cua: CuaConfig = field(default_factory=CuaConfig)


def _ids(value: Any) -> set[int]:
    if value is None:
        return set()
    if isinstance(value, (int, str)):
        value = [value]
    out: set[int] = set()
    for item in value:
        try:
            out.add(int(item))
        except (TypeError, ValueError):
            continue
    return out


def load_config(path: str | Path | None = None, *, require_token: bool = True) -> Config:
    cfg_path = Path(path) if path else DEFAULT_CONFIG
    if not cfg_path.exists():
        raise FileNotFoundError(
            f"Config not found: {cfg_path}. Copy config.example.toml to config.toml."
        )
    raw = tomllib.loads(cfg_path.read_text())
    bot_raw = raw.get("bot") or {}
    claude_raw = raw.get("claude") or {}
    cua_raw = raw.get("cua") or {}

    token_env = bot_raw.get("token_env") or "DISCORD_BRIDGE_TOKEN"
    if require_token and not os.environ.get(token_env):
        raise RuntimeError(
            f"Environment variable {token_env} is not set. Put the Discord bot token "
            f"there (for example: export {token_env}=... ), or set token_env in config."
        )

    runtime = str(claude_raw.get("runtime") or "api")
    if runtime not in ("api", "ui"):
        raise ValueError(f"[claude] runtime must be 'api' or 'ui', got {runtime!r}")

    return Config(
        bot=BotConfig(
            token_env=token_env,
            allowed_user_ids=_ids(bot_raw.get("allowed_user_ids")),
            allowed_channel_ids=_ids(bot_raw.get("allowed_channel_ids")),
            demo_channel_ids=_ids(bot_raw.get("demo_channel_ids")),
            allow_bot_messages=bool(bot_raw.get("allow_bot_messages", False)),
            prefix=str(bot_raw.get("prefix") or "!"),
        ),
        claude=ClaudeConfig(
            runtime=str(claude_raw.get("runtime") or "api"),
            app_name=str(claude_raw.get("app_name") or "Claude"),
            project_name=str(claude_raw.get("project_name") or ""),
            project_dir=str(claude_raw.get("project_dir") or ""),
            api_key_env=str(claude_raw.get("api_key_env") or "ANTHROPIC_API_KEY"),
            claude_bin=str(claude_raw.get("claude_bin") or "claude"),
            permission_mode=str(claude_raw.get("permission_mode") or "acceptEdits"),
            timeout_sec=float(claude_raw.get("timeout_sec") or 900),
            poll_sec=float(claude_raw.get("poll_sec") or 2),
            stable_polls=int(claude_raw.get("stable_polls") or 3),
        ),
        cua=CuaConfig(binary=str(cua_raw.get("binary") or "")),
        path=cfg_path,
    )
