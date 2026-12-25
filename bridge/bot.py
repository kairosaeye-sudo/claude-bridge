from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from pathlib import Path

import discord

from .claude_code import ClaudeCodeController
from .config import Config, load_config
from .controller import ClaudeAppController, ControllerError
from .cua import CuaClient, PermissionDenied
from .store import Store

log = logging.getLogger("bridge")


def split_reply(text: str, limit: int = 1800) -> list[str]:
    text = (text or "").strip() or "(Claude returned an empty reply.)"
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    rest = text
    while len(rest) > limit:
        cut = rest.rfind("\n", 0, limit)
        if cut < limit * 0.5:
            cut = limit
        chunks.append(rest[:cut].strip())
        rest = rest[cut:].lstrip()
    chunks.append(rest.strip())
    return [c for c in chunks if c]


class Bridge(discord.Client):
    def __init__(self, config: Config, controller: ClaudeAppController, store: Store) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        intents.dm_messages = True
        super().__init__(intents=intents)
        self.config = config
        self.controller = controller
        self.store = store
        self.locks: dict[int, asyncio.Lock] = {}

    def allowed(self, message: discord.Message) -> bool:
        if message.author.bot:
            if (
                self.config.bot.allow_bot_messages
                and message.channel.id in self.config.bot.demo_channel_ids
            ):
                return True
            return False
        if message.author.id not in self.config.bot.allowed_user_ids:
            return False
        if self.config.bot.allowed_channel_ids:
            channel_ids = {message.channel.id}
            parent_id = getattr(message.channel, "parent_id", None)
            if parent_id:
                channel_ids.add(parent_id)
            if not (channel_ids & self.config.bot.allowed_channel_ids):
                return False
        return True

    async def send_reply(self, message: discord.Message, reply: str) -> None:
        chunks = split_reply(reply)
        await message.edit(content=chunks[0])
        for chunk in chunks[1:]:
            await message.channel.send(chunk)

    async def run_job(
        self,
        message: discord.Message,
        kind: str,
        prompt: str = "",
    ) -> None:
        channel_id = message.channel.id
        lock = self.locks.setdefault(channel_id, asyncio.Lock())
        if lock.locked():
            await message.channel.send(
                "Claude is busy in this channel. Use !stop, then try again."
            )
            return

        async with lock:
            status = await message.channel.send("Working on it in Claude…")
            job_id = self.store.add_job(
                channel_id=channel_id,
                user_id=message.author.id,
                kind=kind,
                prompt=prompt,
            )
            self.store.add_message(job_id, "user", prompt)
            try:
                if kind == "ask":
                    reply = await asyncio.to_thread(self.controller.ask, prompt)
                    self.store.add_message(job_id, "assistant", reply)
                    self.store.finish_job(job_id, status="ok", reply=reply)
                    await self.send_reply(status, reply)
                elif kind == "new":
                    note = await asyncio.to_thread(self.controller.new_chat)
                    self.store.finish_job(job_id, status="ok", reply=note)
                    await status.edit(content=note)
                elif kind == "stop":
                    note = await asyncio.to_thread(self.controller.stop)
                    self.store.finish_job(job_id, status="ok", reply=note)
                    await status.edit(content=note)
                elif kind == "status":
                    info = await asyncio.to_thread(self.controller.status)
                    lines = [f"Runtime: {info.get('runtime', 'unknown')}"]
                    if info.get("window"):
                        lines.append(f"Claude window: {info['window']}")
                    if info.get("project_dir"):
                        lines.append(f"Project: {info['project_dir']}")
                    if info.get("session_id"):
                        lines.append(f"Session: {info['session_id']}")
                    if info.get("elements") is not None:
                        lines.append(f"Accessibility elements: {info['elements']}")
                    if info.get("busy") is not None:
                        lines.append(f"Busy: {'yes' if info['busy'] else 'no'}")
                    if info.get("error"):
                        lines.append(f"Error: {info['error']}")
                    note = "\n".join(lines)
                    self.store.finish_job(job_id, status="ok", reply=note)
                    await status.edit(content=note)
                else:
                    raise ControllerError(f"Unknown command: {kind}")
            except PermissionDenied as exc:
                log.warning("permission denied: %s", exc)
                self.store.finish_job(job_id, status="denied", error=str(exc))
                await status.edit(
                    content="CuaDriver needs Accessibility/Screen Recording permission. "
                    "Run `~/.local/bin/cua-driver permissions grant` and approve."
                )
            except ControllerError as exc:
                log.warning("controller error: %s", exc)
                self.store.finish_job(job_id, status="error", error=str(exc))
                await status.edit(content=f"Could not drive Claude: {exc}")
            except Exception as exc:  # noqa: BLE001 - report to the user, log the rest
                log.exception("unexpected error")
                self.store.finish_job(job_id, status="error", error=str(exc))
                await status.edit(content=f"Something went wrong: {exc}")

    async def on_message(self, message: discord.Message) -> None:
        try:
            if not self.allowed(message):
                return
            content = (message.content or "").strip()
            if not content.startswith(self.config.bot.prefix):
                return
            body = content[len(self.config.bot.prefix):].strip()
            if not body:
                await message.channel.send(
                    "Commands: !ask <request>, !new, !stop, !status"
                )
                return
            cmd, _, rest = body.partition(" ")
            cmd = cmd.lower()
            rest = rest.strip()

            if cmd == "ask":
                if not rest:
                    await message.channel.send("Usage: !ask <request>")
                    return
                if message.attachments:
                    await message.channel.send(
                        "Attachments aren't wired up yet. Paste the text, or upload it "
                        "and tell me the path."
                    )
                    return
                await self.run_job(message, "ask", rest)
            elif cmd in ("new", "stop", "status"):
                await self.run_job(message, cmd)
            else:
                await message.channel.send(f"Unknown command: !{cmd}")
        except Exception:
            log.exception("failed to handle message")
            try:
                await message.channel.send("The bridge hit an unexpected error.")
            except Exception:
                pass


def _make_controller(config: Config):
    if config.claude.runtime == "api":
        return ClaudeCodeController(
            claude_bin=config.claude.claude_bin,
            project_dir=config.claude.project_dir,
            api_key_env=config.claude.api_key_env,
            permission_mode=config.claude.permission_mode,
            timeout_sec=config.claude.timeout_sec,
        )
    return ClaudeAppController(
        CuaClient(binary=config.cua.binary or None),
        app_name=config.claude.app_name,
        timeout_sec=config.claude.timeout_sec,
        poll_sec=config.claude.poll_sec,
        stable_polls=config.claude.stable_polls,
        project_name=config.claude.project_name,
    )


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if "--self-test" in sys.argv:
        config = load_config(require_token=False)
        controller = _make_controller(config)
        try:
            info = controller.status()
            print(json.dumps(info, indent=2))
        except Exception as exc:
            print(f"SELF-TEST FAILED: {exc}", file=sys.stderr)
            raise SystemExit(1)
        if not info.get("ok"):
            raise SystemExit(1)
        return

    config_path = None
    if "--config" in sys.argv:
        idx = sys.argv.index("--config")
        if idx + 1 >= len(sys.argv):
            raise SystemExit("--config needs a path")
        config_path = sys.argv[idx + 1]
    config = load_config(config_path)
    controller = _make_controller(config)
    store = Store(Path(__file__).resolve().parent.parent / "bridge.db")
    bridge = Bridge(config, controller, store)
    token = os.environ[config.bot.token_env]
    log.info(
        "starting; runtime=%s project=%s allowed users=%s channels=%s demo=%s",
        config.claude.runtime,
        config.claude.project_dir or config.claude.project_name or "-",
        sorted(config.bot.allowed_user_ids),
        sorted(config.bot.allowed_channel_ids),
        bool(config.bot.allow_bot_messages),
    )
    bridge.run(token)


if __name__ == "__main__":
    main()
