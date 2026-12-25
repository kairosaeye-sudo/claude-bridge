"""Client for the local CuaDriver daemon.

CuaDriver exposes a small set of accessibility/desktop tools over a Unix socket.
This module only knows how to invoke them as subprocesses and normalize errors.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


DEFAULT_BINARY = str(Path.home() / ".local/bin/cua-driver")


class CuaError(RuntimeError):
    pass


class PermissionDenied(CuaError):
    pass


def _binary() -> str:
    return shutil.which("cua-driver") or DEFAULT_BINARY


def _flag(key: str) -> str:
    return "--" + key.replace("_", "-")


class CuaClient:
    def __init__(self, binary: str | None = None, timeout: float = 30.0) -> None:
        self.binary = binary or _binary()
        self.timeout = timeout

    def _daemon_running(self) -> bool:
        try:
            proc = subprocess.run(
                [self.binary, "status"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return "daemon is running" in f"{proc.stdout or ''}\n{proc.stderr or ''}".lower()

    def ensure_daemon(self) -> None:
        if self._daemon_running():
            return
        subprocess.Popen(
            [self.binary, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        for _ in range(30):
            time.sleep(0.1)
            if self._daemon_running():
                return
        raise CuaError("CuaDriver daemon did not start")

    def call(self, tool: str, **kwargs: Any) -> dict[str, Any]:
        if tool not in ("status", "stop"):
            self.ensure_daemon()
        cmd = [self.binary, "call", tool]
        payload = {}
        for key, value in kwargs.items():
            if value is None:
                continue
            if isinstance(value, bool) and not value:
                continue
            payload[key] = value
        if payload:
            cmd.append(json.dumps(payload, separators=(",", ":")))

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise CuaError(f"{tool} timed out after {self.timeout:.0f}s") from exc

        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        combined = f"{out}\n{err}"

        if proc.returncode != 0 or out.startswith("permissions_pending"):
            if "permissions_pending" in combined or "not allowed assistive access" in combined:
                raise PermissionDenied(
                    "CuaDriver needs Accessibility and Screen Recording permission. "
                    "Run: ~/.local/bin/cua-driver permissions grant"
                )
            detail = err or out or f"{tool} failed with exit code {proc.returncode}"
            raise CuaError(detail)

        if not out:
            raise CuaError(f"{tool} returned no output")

        # The CLI normally prints JSON. Be tolerant of a warning line before it.
        start = out.find("{")
        if start < 0:
            raise CuaError(f"{tool} returned non-JSON output: {out[:500]}")
        try:
            data = json.loads(out[start:])
        except json.JSONDecodeError as exc:
            raise CuaError(f"{tool} returned invalid JSON: {out[:500]}") from exc
        if not isinstance(data, dict):
            raise CuaError(f"{tool} returned non-object JSON")
        return data

    def list_windows(self, on_screen_only: bool = False) -> list[dict[str, Any]]:
        data = self.call("list_windows", on_screen_only=on_screen_only)
        windows = data.get("windows") or data.get("result") or []
        return [w for w in windows if isinstance(w, dict)]

    def get_window_state(
        self,
        pid: int,
        window_id: int,
        *,
        include_screenshot: bool = False,
        max_elements: int = 400,
        max_depth: int = 20,
        session: str | None = None,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "pid": pid,
            "window_id": window_id,
            "include_screenshot": include_screenshot,
            "max_elements": max_elements,
            "max_depth": max_depth,
            "tree_format": "elements",
        }
        if session:
            kwargs["session"] = session
        return self.call("get_window_state", **kwargs)

    def click(
        self,
        pid: int,
        window_id: int,
        *,
        element_token: str | None = None,
        element_index: int | None = None,
        snapshot_id: str | None = None,
        x: int | None = None,
        y: int | None = None,
        session: str | None = None,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"pid": pid, "window_id": window_id}
        if element_token is not None:
            kwargs["element_token"] = element_token
        elif element_index is not None:
            kwargs["element_index"] = element_index
            kwargs["snapshot_id"] = snapshot_id
        else:
            kwargs["x"] = x
            kwargs["y"] = y
        if session:
            kwargs["session"] = session
        return self.call("click", **kwargs)

    def type_text(
        self,
        pid: int,
        window_id: int,
        text: str,
        *,
        element_token: str | None = None,
        element_index: int | None = None,
        snapshot_id: str | None = None,
        session: str | None = None,
        delivery_mode: str | None = None,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "pid": pid,
            "window_id": window_id,
            "text": text,
        }
        if element_token is not None:
            kwargs["element_token"] = element_token
        elif element_index is not None:
            kwargs["element_index"] = element_index
            kwargs["snapshot_id"] = snapshot_id
        if session:
            kwargs["session"] = session
        if delivery_mode:
            kwargs["delivery_mode"] = delivery_mode
        return self.call("type_text", **kwargs)

    def press_key(
        self,
        pid: int,
        window_id: int,
        key: str,
        *,
        modifiers: list[str] | None = None,
        element_token: str | None = None,
        element_index: int | None = None,
        snapshot_id: str | None = None,
        session: str | None = None,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"pid": pid, "window_id": window_id, "key": key}
        if modifiers:
            kwargs["modifiers"] = modifiers
        if element_token is not None:
            kwargs["element_token"] = element_token
        elif element_index is not None:
            kwargs["element_index"] = element_index
            kwargs["snapshot_id"] = snapshot_id
        if session:
            kwargs["session"] = session
        return self.call("press_key", **kwargs)
