from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bridge.controller import ClaudeAppController, ControllerError
from bridge.cua import CuaClient

FAKE = Path(__file__).with_name("fake_cua.py")


class SimulatedAppTests(unittest.TestCase):
    def setUp(self) -> None:
        FAKE.chmod(0o755)

    def test_ask_round_trip_through_cua_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"FAKE_CUA_DIR": tmp}
            with mock.patch.dict(os.environ, env):
                cua = CuaClient(binary=str(FAKE))
                ctrl = ClaudeAppController(
                    cua, poll_sec=0.01, stable_polls=2, timeout_sec=3
                )
                reply = ctrl.ask("what is 2+2?")
                self.assertEqual(reply, "Two plus two is four.")
                self.assertEqual((Path(tmp) / "prompt.txt").read_text(), "what is 2+2?")
                self.assertEqual((Path(tmp) / "key.txt").read_text(), "return")

    def test_hanging_reply_times_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"FAKE_CUA_DIR": tmp, "FAKE_CUA_HANG": "1"}
            with mock.patch.dict(os.environ, env):
                cua = CuaClient(binary=str(FAKE))
                ctrl = ClaudeAppController(
                    cua, poll_sec=0.01, stable_polls=2, timeout_sec=0.4
                )
                with self.assertRaises(ControllerError):
                    ctrl.ask("what is 2+2?")

    def test_missing_composer_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"FAKE_CUA_DIR": tmp, "FAKE_CUA_NO_INPUT": "1"}
            with mock.patch.dict(os.environ, env):
                cua = CuaClient(binary=str(FAKE))
                ctrl = ClaudeAppController(cua, poll_sec=0.01, timeout_sec=1)
                with self.assertRaises(ControllerError):
                    ctrl.ask("hello")

    def test_new_chat_and_stop_click_buttons(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"FAKE_CUA_DIR": tmp, "FAKE_CUA_BUTTONS": "1"}
            with mock.patch.dict(os.environ, env):
                cua = CuaClient(binary=str(FAKE))
                ctrl = ClaudeAppController(cua, poll_sec=0.01, timeout_sec=2)
                self.assertIn("new chat", ctrl.new_chat().lower())
                self.assertIn("tok-new", (Path(tmp) / "click.txt").read_text())
                self.assertIn("Stopped", ctrl.stop())
                self.assertIn("tok-stop", (Path(tmp) / "click.txt").read_text())


if __name__ == "__main__":
    unittest.main()
