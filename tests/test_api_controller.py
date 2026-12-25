from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bridge.claude_code import ClaudeCodeController, ControllerError

FAKE_CLAUDE = Path(__file__).with_name("fake_claude.py")


class APIControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        FAKE_CLAUDE.chmod(0o755)
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.project = self.tmp / "project"
        self.project.mkdir()
        self.log = self.tmp / "calls.jsonl"
        self.env = {
            "FAKE_CLAUDE_LOG": str(self.log),
            "FAKE_API_KEY": "test-key",
            "FAKE_API_KEY_ENV": "FAKE_API_KEY",
        }

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def controller(self, **kwargs):
        defaults = dict(
            claude_bin=str(FAKE_CLAUDE),
            project_dir=str(self.project),
            api_key_env="FAKE_API_KEY",
            permission_mode="acceptEdits",
            timeout_sec=2,
        )
        defaults.update(kwargs)
        return ClaudeCodeController(**defaults)

    def records(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines() if line]

    def test_ask_uses_project_and_api_key(self):
        with mock.patch.dict(os.environ, self.env):
            reply = self.controller().ask("what is 2+2?")
        self.assertEqual(reply, "Two plus two is four.")
        record = self.records()[-1]
        self.assertEqual(record["cwd"], str(self.project.resolve()))
        self.assertTrue(record["has_api_key"])
        self.assertIn("-p", record["args"])
        self.assertIn("what is 2+2?", record["args"])
        self.assertIn("--output-format", record["args"])
        self.assertNotIn("--resume", record["args"])

    def test_ask_resumes_session_after_first_turn(self):
        with mock.patch.dict(os.environ, self.env):
            ctrl = self.controller()
            ctrl.ask("first")
            session = ctrl.session_id
            self.assertTrue(session)
            ctrl.ask("second")
        self.assertEqual(self.records()[-1]["resume"], session)

    def test_new_chat_clears_session(self):
        with mock.patch.dict(os.environ, self.env):
            ctrl = self.controller()
            ctrl.ask("first")
            self.assertTrue(ctrl.session_id)
            note = ctrl.new_chat()
            self.assertEqual(ctrl.session_id, "")
            ctrl.ask("second")
        self.assertIn("new claude code session", note.lower())
        self.assertNotIn("--resume", self.records()[-1]["args"])

    def test_missing_api_key_raises(self):
        with mock.patch.dict(os.environ, self.env, clear=False):
            os.environ["FAKE_API_KEY"] = ""
            with self.assertRaises(ControllerError) as ctx:
                self.controller().ask("hello")
        self.assertIn("FAKE_API_KEY", str(ctx.exception))

    def test_missing_project_raises(self):
        ctrl = self.controller(project_dir=str(self.tmp / "missing"))
        with self.assertRaises(ControllerError) as ctx:
            ctrl.ask("hello")
        self.assertIn("Project directory not found", str(ctx.exception))

    def test_claude_error_is_reported(self):
        with mock.patch.dict(
            os.environ,
            self.env
            | {
                "FAKE_CLAUDE_ERROR": "1",
                "FAKE_CLAUDE_ERROR_MESSAGE": "boom",
            },
        ):
            with self.assertRaises(ControllerError) as ctx:
                self.controller().ask("hello")
        self.assertIn("boom", str(ctx.exception))

    def test_non_json_output_is_reported(self):
        with mock.patch.dict(os.environ, self.env | {"FAKE_CLAUDE_NO_JSON": "1"}):
            with self.assertRaises(ControllerError) as ctx:
                self.controller().ask("hello")
        self.assertIn("non-JSON", str(ctx.exception))

    def test_status_reports_configured_api_mode(self):
        with mock.patch.dict(os.environ, self.env):
            info = self.controller().status()
        self.assertTrue(info["ok"])
        self.assertEqual(info["runtime"], "api")
        self.assertEqual(info["project_dir"], str(self.project.resolve()))
        self.assertTrue(info["api_key_configured"])

    def test_status_reports_missing_api_key(self):
        with mock.patch.dict(os.environ, self.env, clear=False):
            os.environ["FAKE_API_KEY"] = ""
            info = self.controller().status()
        self.assertFalse(info["ok"])
        self.assertIn("FAKE_API_KEY", info["error"])


if __name__ == "__main__":
    unittest.main()