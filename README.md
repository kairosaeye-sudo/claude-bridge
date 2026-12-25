# Claude Discord Bridge

A local bridge that lets you drive the Claude desktop app on this Mac from Discord.
You type a request in Discord; the bridge focuses nothing, finds Claude's message
box through the macOS accessibility tree, types the request, presses Enter, waits
for the reply, and posts it back in Discord.

This is a control surface for the **app**, not an official API. The Claude desktop
app does not expose a public "send a prompt" API. The bridge uses
[CuaDriver](https://github.com/trycua/cua) to read and write the app's accessibility
tree, so it works with the app as it is today and will need adjustment if Claude
changes its UI.

## What works now

- `!ask <request>` — send a request to the pinned Claude project and return the
  reply.
- `!new` — start a new chat in the pinned project (tries the New chat button,
  then Command+N).
- `!stop` — stop the current generation (tries the Stop button, then Escape).
- `!status` — whether Claude is running, whether a reply is in progress, and the
  window title.
- Attachments are not wired up yet. Text prompts only.

## Real-app verification

CuaDriver's Accessibility and Screen Recording permissions are granted on this
Mac, and the controller was run against the live Claude window (the same code
path the Discord bot uses):

- `Reply with exactly: TOOL-OK-7` → returned exactly `TOOL-OK-7`.
- `What is 2+2? Answer with just the number.` → returned `4`.
- In the `Kairos Bridge` project, `Reply with exactly: PROJECT-OK` →
  returned exactly `PROJECT-OK`.

The bridge is pinned to the `Kairos Bridge` project: its window title must
contain that name, otherwise it refuses to run. That exercises the real
accessibility tree, foreground typing, Enter, reply polling, and assistant-text
extraction. The Discord bot itself is not live yet: it needs a bridge token in
`~/.claude-bridge.env`. The bot/controller/chain is covered by the 29 tests,
including the full chain through `tests/fake_cua.py`.

## What it is not

- It is not a general remote shell. It types text into Claude; whatever Claude then
  does (including running tools or commands) is Claude's action, subject to Claude's
  own approvals and your Mac.
- When `project_name` is set, it only uses a Claude window whose title contains
  that project; if no such window is on screen, it refuses instead of falling
  back to another chat. Leave it empty to use the current Claude window.
- It is one-at-a-time per Discord channel. A second `!ask` while Claude is busy is
  rejected rather than queued.
- It needs Accessibility and Screen Recording permission for CuaDriver, and the Mac
  must be awake with Claude running.

## Tests

Run the full suite:

```sh
cd ~/claude-discord-bridge
scripts/test.sh
```

There are 29 tests. They cover:

- Composer/button selection from an accessibility tree, including the
  "no input found" and "no matching button" cases.
- Choosing the pinned project window and refusing a missing project.
- Typing, Enter, streaming replies, paragraph grouping, stable-reply detection,
  short replies, and timeouts.
- Extracting the newest assistant heading instead of page chrome or the user's
  message.
- New-chat/stop button clicks and their Command+N / Escape fallbacks.
- CuaDriver argument construction, JSON parsing, false-boolean omission,
  foreground delivery, and permission-denied mapping.
- Discord-shaped messages through the real bot: allowlist, usage errors,
  attachment rejection, status/new/stop, and SQLite job records.
- A full chain: Discord-shaped message → bot job → controller → CuaClient →
  `tests/fake_cua.py` simulated Claude app → reply.

The simulated app is deterministic (`tests/fake_cua.py`); it does not touch the
real Claude UI. The real-app check is:

```sh
.venv/bin/python -m bridge.bot --self-test
```

On this Mac, CuaDriver permissions are already granted, so the real-app path
works. On another machine it will report `permissions_pending` until CuaDriver
has Accessibility and Screen Recording permission, which is an OS consent
prompt, not a code bug.

## Demo

`demo/bridge-demo.mp4` (40s) shows the 29-test run and a live exchange in the
`#bridge-demo` Discord thread. The demo uses the real bot, bridge, controller,
and CuaClient, but `tests/fake_cua.py` stands in for the Claude desktop UI.
That substitution is required for the video because recording the live app
would capture the user's workspace; the real-app verification above is separate
and passes against the live Claude window.

`config.demo.toml` is demo-only: it allows the bot's own messages in
`#bridge-demo` so the exchange can be triggered without a user message. Do not
use it in production; the real `config.toml` has `allow_bot_messages` off.

## Setup

1. **Grant CuaDriver permissions.** On this Mac, run:

   ```sh
   ~/.local/bin/cua-driver permissions grant
   ```

   Approve Accessibility and Screen Recording when the prompt appears. If no prompt
   appears, add CuaDriver manually in System Settings → Privacy & Security →
   Accessibility and Screen Recording, then run `cua-driver permissions status`
   until both are allowed.

2. **Create a Discord application and bot.**
   - Go to the Discord Developer Portal, create an app, open the Bot tab.
   - Copy the bot token.
   - Enable the **Message Content Intent**.
   - Invite the bot with `bot` + `applications.commands`, scoped to the channels
     you want it in. It does not need Administrator.
   - Put the token in a local env file, not in chat:

     ```sh
     umask 077
     cat > ~/.claude-bridge.env <<'EOF'
     DISCORD_BRIDGE_TOKEN=your-bot-token-here
     EOF
     chmod 600 ~/.claude-bridge.env
     ```

3. **Configure allowlists.** Copy `config.example.toml` to `config.toml` and set your
   Discord user ID and the channel ID(s) where the bot may work. If
   `allowed_user_ids` is empty, the bot ignores everything. If
   `allowed_channel_ids` is empty, allowlisted users may use any channel; set it
   to restrict the bot to specific channels.

4. **Install and run.**

   ```sh
   cd ~/claude-discord-bridge
   python3 -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt
   set -a; . ~/.claude-bridge.env; set +a
   python -m bridge.bot
   ```

5. **Test in Discord.** In an allowlisted channel, send `!status`, then
   `!ask say hello in one sentence`.

To check the Claude side without Discord (no token needed):

```sh
cd ~/claude-discord-bridge
.venv/bin/python -m bridge.bot --self-test
```

For a persistent service, use `scripts/install-launchd.sh` and
`com.kairos.claude-bridge.plist` (edit the paths and token env first).

## Configuration

`config.toml`:

```toml
[bot]
token_env = "DISCORD_BRIDGE_TOKEN"
allowed_user_ids = []          # your Discord user id(s)
allowed_channel_ids = []       # channels where the bot may work
prefix = "!"

[claude]
app_name = "Claude"
project_name = "Kairos Bridge"   # pinned project; empty = current window
timeout_sec = 900
poll_sec = 2
stable_polls = 3
```

Leave `allowed_user_ids` and `allowed_channel_ids` empty to deny all use.
Set `project_name` when you want the bridge to refuse every Claude window that
does not belong to that project.

## Safety model

- Default deny: only listed Discord users in listed channels can command the bot.
- One job per channel; busy channels get a rejection, not a concurrent run.
- Every prompt and reply is written to `bridge.db` (SQLite) for audit.
- The bridge never runs shell commands itself. It only types into Claude.
- Treat Discord as untrusted input even in allowlisted channels: a message from a
  compromised account or a pasted link can try to make Claude do things. Claude's
  own tool approvals are the backstop, not this bridge.

## Troubleshooting

- `permissions_pending` — CuaDriver lacks Accessibility/Screen Recording. Run the
  grant command and approve, or add it manually.
- `Claude app window not found` — Claude is not running, minimized to a space that
  is not current, or the app name changed. Check `cua-driver call list_windows`.
- `Could not find the message box` — the accessibility tree does not expose the
  input. Send the `cua-driver call get_window_state` output (with redaction) so the
  controller can be tuned.
- Reply is empty or truncated — the reply may be rendered in a surface the accessibility
  tree does not expose. That is a UI limitation, not a prompt problem.
