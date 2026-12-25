"""Drive Claude Code in a pinned project directory with an Anthropic API key.

This is the API-key mode. It deliberately does not use the Claude Desktop app's
login or desktop UI: Claude Code is run headless with `claude -p` and an
`ANTHROPIC_API_KEY`, and the bridge pins a project directory instead of a window
title.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


class ControllerError(RuntimeError):
    pass


class ClaudeCodeController:
    def __init__(
        self,
        *,
        claude_bin: str = "claude",
        project_dir: str = "",
        api_key_env: str = "ANTHROPIC_API_KEY",
        permission_mode: str = "acceptEdits",
        timeout_sec: float = 900,
        session_id: str = "",
    ) -> None:
        self.claude_bin = claude_bin
        self.project_dir = project_dir
        self.api_key_env = api_key_env
        self.permission_mode = permission_mode
        self.timeout_sec = timeout_sec
        self.session_id = session_id

    # -- validation ------------------------------------------------------
    def _project(self) -> Path:
        if not self.project_dir.strip():
            raise ControllerError(
                "project_dir is not set. Set [claude] project_dir in config.toml "
                "to the project this bridge is allowed to work in."
            )
        path = Path(self.project_dir).expanduser()
        if not path.is_dir():
            raise ControllerError(f"Project directory not found: {path}")
        return path.resolve()

    def _api_key(self) -> str:
        key = os.environ.get(self.api_key_env)
        if not key:
            raise ControllerError(
                f"{self.api_key_env} is not set. This bridge requires a Claude "
                "Code/Anthropic API key; it does not use the Claude Desktop app "
                "login or desktop UI."
            )
        return key

    def _binary(self) -> str:
        candidate = Path(self.claude_bin).expanduser()
        if candidate.exists():
            return str(candidate)
        found = shutil.which(self.claude_bin)
        if not found:
            raise ControllerError(
                f"Claude Code executable not found: {self.claude_bin}. "
                "Install Claude Code or set [claude] claude_bin."
            )
        return found

    def _ensure_ready(self) -> tuple[Path, str]:
        return self._project(), self._api_key()

    # -- public commands --------------------------------------------------
    def ask(self, prompt: str) -> str:
        prompt = prompt.strip()
        if not prompt:
            raise ControllerError("Empty prompt.")
        project = self._project()
        key = self._api_key()
        binary = self._binary()

        cmd = [binary, "-p", prompt, "--output-format", "json"]
        if self.session_id:
            cmd += ["--resume", self.session_id]
        if self.permission_mode:
            cmd += ["--permission-mode", self.permission_mode]

        env = os.environ.copy()
        env[self.api_key_env] = key

        proc = subprocess.Popen(
            cmd,
            cwd=str(project),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            stdout, stderr = proc.communicate(timeout=self.timeout_sec)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise ControllerError(
                f"Claude Code timed out after {self.timeout_sec:.0f}s in {project}."
            )

        if proc.returncode != 0:
            detail = (stderr or stdout or "").strip()
            if len(detail) > 1000:
                detail = detail[:1000] + "..."
            raise ControllerError(
                f"Claude Code failed with exit code {proc.returncode}: {detail}"
            )

        try:
            data = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise ControllerError(
                "Claude Code returned non-JSON output. "
                f"First 500 characters: {stdout[:500]!r}"
            ) from exc

        if not isinstance(data, dict):
            raise ControllerError("Claude Code returned unexpected JSON.")
        if data.get("is_error") or data.get("subtype") == "error":
            message = (
                data.get("result")
                or data.get("error")
                or "Claude Code reported an error."
            )
            raise ControllerError(str(message))

        reply = str(data.get("result") or "").strip()
        self.session_id = str(data.get("session_id") or self.session_id)
        return reply

    def new_chat(self) -> str:
        self._ensure_ready()
        self.session_id = ""
        return "Started a new Claude Code session."

    def stop(self) -> str:
        return (
            "Stop is not available for non-interactive Claude Code runs. "
            "Wait for !ask to finish, or restart the bridge/job to cancel it."
        )

    def status(self) -> dict[str, Any]:
        try:
            project = self._project()
            self._api_key()
            binary = self._binary()
        except ControllerError as exc:
            return {
                "runtime": "api",
                "ok": False,
                "error": str(exc),
            }
        return {
            "runtime": "api",
            "ok": True,
            "project_dir": str(project),
            "session_id": self.session_id or "(new)",
            "api_key_configured": True,
            "claude_bin": binary,
            "permission_mode": self.permission_mode or "(default)",
        }