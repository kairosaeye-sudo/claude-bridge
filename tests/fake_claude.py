#!/usr/bin/env python3
"""Deterministic stand-in for the `claude` CLI used by bridge tests.

It records the argv/cwd/API-key-presence to FAKE_CLAUDE_LOG and prints the
JSON shape Claude Code uses for `--output-format json`.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path


def _log(record: dict) -> None:
    path = os.environ.get("FAKE_CLAUDE_LOG")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def _main() -> int:
    args = sys.argv[1:]
    prompt = None
    resume = None
    i = 0
    while i < len(args):
        if args[i] == "-p" and i + 1 < len(args):
            prompt = args[i + 1]
            i += 2
        elif args[i] == "--resume" and i + 1 < len(args):
            resume = args[i + 1]
            i += 2
        elif args[i] == "--output-format" and i + 1 < len(args):
            i += 2
        else:
            i += 1

    key_env = os.environ.get("FAKE_API_KEY_ENV", "FAKE_API_KEY")
    _log(
        {
            "args": args,
            "cwd": os.getcwd(),
            "prompt": prompt,
            "resume": resume,
            "has_api_key": bool(os.environ.get(key_env)),
        }
    )

    if os.environ.get("FAKE_CLAUDE_NO_JSON"):
        print(f"plain reply for: {prompt or ''}")
        return 0

    if os.environ.get("FAKE_CLAUDE_ERROR"):
        message = os.environ.get("FAKE_CLAUDE_ERROR_MESSAGE", "fake Claude error")
        print(
            json.dumps(
                {
                    "type": "result",
                    "subtype": "error",
                    "is_error": True,
                    "result": message,
                    "session_id": resume or "sess-error",
                }
            )
        )
        return 1

    if resume:
        reply = f"Resumed: {prompt or ''}"
    else:
        reply = os.environ.get(
            "FAKE_CLAUDE_REPLY",
            "Two plus two is four." if "2+2" in (prompt or "") else f"Replied to: {prompt or ''}",
        )

    print(
        json.dumps(
            {
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "result": reply,
                "session_id": resume or f"sess-{uuid.uuid4().hex}",
                "total_cost_usd": 0.01,
                "usage": {"input_tokens": 10, "output_tokens": 5},
                "duration_ms": 1,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())