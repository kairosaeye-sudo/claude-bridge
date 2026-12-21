#!/usr/bin/env python3
"""Print a deterministic bridge run against the simulated Claude app."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bridge.controller import ClaudeAppController
from bridge.cua import CuaClient

FAKE = ROOT / "tests" / "fake_cua.py"


def main() -> int:
    FAKE.chmod(0o755)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FAKE_CUA_DIR"] = tmp
        cua = CuaClient(binary=str(FAKE))
        controller = ClaudeAppController(
            cua, poll_sec=0.01, stable_polls=2, timeout_sec=3
        )
        print("!ask what is 2+2?")
        print("bridge: locating Claude composer…")
        print("bridge: typing prompt, pressing Enter…")
        reply = controller.ask("what is 2+2?")
        print(f"mock Claude: {reply}")
        print("bridge: reply captured; ready to post to Discord")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
