from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bridge.bot import Bridge, split_reply
from bridge.claude_code import ClaudeCodeController
from bridge.config import ClaudeConfig, Config, BotConfig
from bridge.controller import ClaudeAppController
from bridge.cua import CuaClient
from bridge.store import Store

FAKE_CLAUDE = Path(__file__).with_name("fake_claude.py")
FAKE_CUA = Path(__file__).with_name("fake_cua.py")


class FakeController:
    def __init__(self, reply: str = "Reply: ok") -> None:
        self.reply = reply
        self.prompts: list[str] = []

    def ask(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.reply

    def new_chat(self) -> str:
        return "Started a new chat."

    def stop(self) -> str:
        return "Stopped generation."

    def status(self) -> dict:
        return {"window": "Claude", "busy": False, "elements": 12}


class FakeSent:
    def __init__(self, content: str) -> None:
        self.content = content
        self.history = [content]

    async def edit(self, content: str | None = None) -> None:
        if content is not None:
            self.content = content
            self.history.append(content)


class FakeChannel:
    def __init__(self, channel_id: int) -> None:
        self.id = channel_id
        self.parent_id = None
        self.sent: list[FakeSent] = []

    async def send(self, content: str) -> FakeSent:
        msg = FakeSent(content)
        self.sent.append(msg)
        return msg


class FakeAuthor:
    def __init__(self, user_id: int, bot: bool = False) -> None:
        self.id = user_id
        self.bot = bot


class FakeMessage:
    def __init__(
        self,
        content: str,
        *,
        user_id: int = 123,
        channel_id: int = 456,
        attachments: list | None = None,
    ) -> None:
        self.author = FakeAuthor(user_id)
        self.channel = FakeChannel(channel_id)
        self.content = content
        self.attachments = attachments or []


class BotFlowTests(unittest.TestCase):
    def make_bridge(self, tmp: str, controller: FakeController | None = None):
        config = Config(
            bot=BotConfig(
                allowed_user_ids={123},
                allowed_channel_ids={456},
                prefix="!",
            ),
            claude=ClaudeConfig(),
            path=Path(tmp) / "config.toml",
        )
        store = Store(Path(tmp) / "test.db")
        return Bridge(config, controller or FakeController(), store), store

    def test_ask_round_trip(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                bridge, store = self.make_bridge(tmp)
                msg = FakeMessage("!ask what is 2+2?")
                await bridge.on_message(msg)
                return msg.channel.sent, store

        sent, store = asyncio.run(scenario())
        self.assertEqual(sent[0].history[0], "Working on it in Claude…")
        self.assertEqual(sent[-1].content, "Reply: ok")
        jobs = store.recent(1)
        self.assertEqual(jobs[0]["kind"], "ask")
        self.assertEqual(jobs[0]["status"], "ok")

    def test_status_command(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                bridge, _ = self.make_bridge(tmp)
                msg = FakeMessage("!status")
                await bridge.on_message(msg)
                return msg.channel.sent

        sent = asyncio.run(scenario())
        self.assertIn("Busy: no", sent[-1].content)
        self.assertIn("Claude", sent[-1].content)

    def test_new_and_stop(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                bridge, _ = self.make_bridge(tmp)
                out = []
                for command in ("!new", "!stop"):
                    msg = FakeMessage(command)
                    await bridge.on_message(msg)
                    out.append(msg.channel.sent[-1].content)
                return out

        self.assertEqual(asyncio.run(scenario()), ["Started a new chat.", "Stopped generation."])

    def test_disallowed_user_is_ignored(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                bridge, _ = self.make_bridge(tmp)
                msg = FakeMessage("!ask hello", user_id=999)
                await bridge.on_message(msg)
                return msg.channel.sent

        self.assertEqual(asyncio.run(scenario()), [])

    def test_attachments_are_rejected(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                controller = FakeController()
                bridge, _ = self.make_bridge(tmp, controller)
                msg = FakeMessage("!ask hello", attachments=[object()])
                await bridge.on_message(msg)
                return msg.channel.sent, controller

        sent, controller = asyncio.run(scenario())
        self.assertIn("Attachments aren't wired up yet", sent[-1].content)
        self.assertEqual(controller.prompts, [])

    def test_empty_ask_shows_usage(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                bridge, _ = self.make_bridge(tmp)
                msg = FakeMessage("!ask")
                await bridge.on_message(msg)
                return msg.channel.sent

        sent = asyncio.run(scenario())
        self.assertIn("Usage: !ask", sent[-1].content)

    def test_split_reply_preserves_text(self):
        text = "para one\n\n" + "word " * 500
        chunks = split_reply(text, 100)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(len("\n".join(chunks)), len(text.strip()))
        self.assertTrue(all(len(c) <= 100 for c in chunks))

    def test_full_chain_bot_to_api_claude(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp) / "project"
                project.mkdir()
                log = Path(tmp) / "calls.jsonl"
                FAKE_CLAUDE.chmod(0o755)
                config = Config(
                    bot=BotConfig(
                        allowed_user_ids={123},
                        allowed_channel_ids={456},
                        prefix="!",
                    ),
                    claude=ClaudeConfig(
                        runtime="api",
                        project_dir=str(project),
                        api_key_env="FAKE_API_KEY",
                        claude_bin=str(FAKE_CLAUDE),
                        permission_mode="acceptEdits",
                    ),
                    path=Path(tmp) / "config.toml",
                )
                store = Store(Path(tmp) / "test.db")
                controller = ClaudeCodeController(
                    claude_bin=str(FAKE_CLAUDE),
                    project_dir=str(project),
                    api_key_env="FAKE_API_KEY",
                    permission_mode="acceptEdits",
                    timeout_sec=3,
                )
                bridge = Bridge(config, controller, store)
                msg = FakeMessage("!ask what is 2+2?")
                with mock.patch.dict(
                    os.environ,
                    {"FAKE_API_KEY": "test-key", "FAKE_CLAUDE_LOG": str(log)},
                ):
                    await bridge.on_message(msg)
                return msg.channel.sent, store, log.read_text()

        sent, store, api_log = asyncio.run(scenario())
        self.assertEqual(sent[-1].content, "Two plus two is four.")
        self.assertEqual(store.recent(1)[0]["status"], "ok")
        self.assertIn("--output-format", api_log)

    def test_full_chain_bot_to_simulated_claude(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                FAKE_CUA.chmod(0o755)
                env = {"FAKE_CUA_DIR": tmp}
                with mock.patch.dict(os.environ, env):
                    cua = CuaClient(binary=str(FAKE_CUA))
                    controller = ClaudeAppController(
                        cua, poll_sec=0.01, stable_polls=2, timeout_sec=3
                    )
                    bridge, store = self.make_bridge(tmp, controller)
                    msg = FakeMessage("!ask what is 2+2?")
                    await bridge.on_message(msg)
                    return msg.channel.sent, controller, store

        sent, controller, store = asyncio.run(scenario())
        self.assertEqual(sent[-1].content, "Two plus two is four.")
        self.assertEqual(store.recent(1)[0]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
