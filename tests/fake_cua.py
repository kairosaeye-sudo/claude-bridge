#!/usr/bin/env python3
"""Deterministic stand-in for the CuaDriver binary used by integration tests.

It pretends to be a Claude window with one composer and one assistant message.
Set FAKE_CUA_DIR to a writable directory; it keeps a call counter and records
the typed prompt and key presses there.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def _bump(state_dir: Path) -> int:
    counter = state_dir / "count"
    n = int(counter.read_text()) + 1 if counter.exists() else 1
    counter.write_text(str(n))
    return n


def _el(index: int, role: str, label: str, value: str, parent: int, h: int, token: str) -> dict:
    return {
        "element_index": index,
        "element_token": token,
        "role": role,
        "label": label,
        "value": value,
        "actions": ["press"],
        "frame": {"x": 0, "y": 0, "w": 800, "h": h},
        "parent_index": parent,
    }


def _state(input_value: str, reply: str, snapshot: str) -> dict:
    elements = [_el(1, "textare", "Message", input_value, 0, 80, "tok-input")]
    if reply:
        elements.append(_el(2, "text", "", reply, 1, 60, "tok-reply"))
    return {"snapshot_id": snapshot, "elements": elements}


def main() -> int:
    state_dir = Path(os.environ.get("FAKE_CUA_DIR", "/tmp/fake-cua"))
    state_dir.mkdir(parents=True, exist_ok=True)

    tool = sys.argv[1] if len(sys.argv) > 1 else ""
    if tool == "status":
        print("Cua Driver daemon is running")
        return 0
    if len(sys.argv) < 3 or tool != "call":
        print("usage: fake_cua.py call <tool> [flags]", file=sys.stderr)
        return 2
    cmd = sys.argv[2]
    raw_args = sys.argv[3] if len(sys.argv) > 3 else ""
    if raw_args.startswith("{"):
        try:
            payload = json.loads(raw_args)
        except json.JSONDecodeError:
            payload = {}
    else:
        payload = {}
    args = [raw_args] if raw_args else []
    if cmd == "list_windows":
        print(json.dumps({"windows": [{
            "window_id": 11,
            "pid": 222,
            "app_name": "Claude",
            "title": "Claude",
            "bounds": {"x": 0, "y": 0, "width": 1200, "height": 900},
            "z_index": 1,
            "is_on_screen": True,
        }]}))
        return 0

    if cmd == "get_window_state":
        n = _bump(state_dir)
        if os.environ.get("FAKE_CUA_BUTTONS") == "1":
            print(json.dumps({
                "snapshot_id": "s00000001",
                "elements": [
                    _el(1, "textare", "Message", "", 0, 80, "tok-input"),
                    _el(2, "button", "New chat", "", 0, 30, "tok-new"),
                    _el(3, "button", "Stop", "", 0, 30, "tok-stop"),
                ],
            }))
            return 0
        if os.environ.get("FAKE_CUA_NO_INPUT") == "1":
            print(json.dumps({"snapshot_id": "s00000001", "elements": [
                _el(1, "button", "New chat", "", 0, 30, "tok-new")
            ]}))
            return 0
        if os.environ.get("FAKE_CUA_HANG") == "1":
            if n == 1:
                print(json.dumps(_state("", "", "s00000001")))
            else:
                print(json.dumps(_state("what is 2+2?", "", "s00000002")))
            return 0
        if n == 1:
            print(json.dumps(_state("", "", "s00000001")))
        elif n == 2:
            print(json.dumps(_state("what is 2+2?", "Let me check that now.", "s00000002")))
        else:
            print(json.dumps(_state("what is 2+2?", "Two plus two is four.", "s00000003")))
        return 0

    if cmd == "click":
        (state_dir / "click.txt").write_text(json.dumps(payload))
        print(json.dumps({"effect": "confirmed"}))
        return 0

    if cmd == "type_text":
        value = payload.get("text", "")
        (state_dir / "prompt.txt").write_text(value)
        print(json.dumps({"effect": "confirmed"}))
        return 0

    if cmd == "press_key":
        key = payload.get("key", "")
        (state_dir / "key.txt").write_text(key)
        print(json.dumps({"effect": "confirmed"}))
        return 0

    print(f"unknown call: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
