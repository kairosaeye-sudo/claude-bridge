# Claude Discord Bridge

A local bridge that turns Discord messages into typed prompts for the **Claude desktop app** on your Mac. You type a request in an allowlisted Discord channel or thread; the bridge finds the pinned Claude window, types into the composer, presses Enter, waits for the reply, and posts the response back in Discord.

This is a control surface for the app, not an official Claude API integration. The Claude desktop app does not expose a public "send a prompt" API. The bridge uses [CuaDriver](https://github.com/trycua/cua) to read and write the app's accessibility tree. That means it works with the app as it is today, but it can break if Claude changes its UI.

This is also **not** Anthropic's official Claude Code Discord plugin. It is a separate app-UI bridge for the Claude desktop app.

## Public repository

This repository is public. You can clone it over HTTPS without a GitHub token:

```sh
git clone https://github.com/kairosaeye-sudo/claude-bridge.git
cd claude-bridge
```

What is committed: the bridge code, tests, the example config, the demo assets, and the installer scripts. What stays local and is not committed: `config.toml`, `bridge.db`, `.venv`, `.env`, and `~/.claude-bridge.env`.

To run your own instance, clone the repo, create your own Discord application/bot, set your own Discord user/channel IDs in `config.toml`, and point `project_name` at a Claude project you own. The Kairos Bridge project name and the example IDs are not a universal configuration. Replace them before you run the bot.

No license file is included. The default is all rights reserved. If you want others to reuse the code, add a license such as MIT.

## Status

- **29/29 tests pass**, including a clean-clone run.
- The real Claude desktop window was verified through the same controller code the Discord bot uses:
  - `Reply with exactly: TOOL-OK-7` → `TOOL-OK-7`
  - `What is 2+2? Answer with just the number.` → `4`
  - In the **Kairos Bridge** project: `Reply with exactly: PROJECT-OK` → `PROJECT-OK`
- The bridge is pinned to the **Kairos Bridge** project. If the pinned project window is not found, it refuses to run instead of falling back to another chat.
- The Discord bot is tested with Discord-shaped messages, but this checkout is not connected to a live Discord gateway until you put a bot token in `~/.claude-bridge.env`.
- Tested with CuaDriver 0.82.1 and Python 3.9.6 (the project also supports newer Pythons through `requirements.txt`).

## What it does

- `!ask <request>` — type a request into the pinned Claude project and return the reply.
- `!new` — start a new chat in the pinned project (tries the New chat button, then Command+N).
- `!stop` — stop the current generation (tries the Stop button, then Escape).
- `!status` — report the Claude window title, whether generation appears busy, and the accessibility element count.
- Replies are edited into the original bot message and, if longer than about 1,800 characters, continued as follow-up messages so Discord's 2,000-character limit is respected.
- The bridge records jobs and messages in a local SQLite database for audit.

### Not included

- Attachments, file uploads, and image inputs are not wired up. Text prompts only.
- Model selection, parameter changes, slash commands, and direct tool control are not exposed. You are driving the app; Claude's own model/tool behavior and approvals still apply.
- There is no project switcher. You pin one project by name; the bridge does not choose among projects.
- The bridge is not a general remote shell. It types text into Claude; anything Claude then does is Claude's action on your Mac.
- It is one job at a time per Discord channel. A second request while Claude is busy is rejected, not queued.
- It requires Accessibility and Screen Recording permission for CuaDriver, a running Claude app, and an awake Mac on the current Space.

## Architecture

```text
Discord message
  → discord.py Bridge (allowlist, prefix, per-channel lock, SQLite job)
  → ClaudeAppController
  → CuaClient (subprocess: cua-driver call <tool> '<json>')
  → CuaDriver daemon
  → macOS Accessibility / Screen Recording
  → Claude app window and composer
  → reply text → Discord
```

Key pieces:

- **`bridge/bot.py`** — Discord client, allowlist checks, command parsing, per-channel lock, job lifecycle, reply chunking, and error responses.
- **`bridge/controller.py`** — window/project selection, composer/button discovery, typing, Enter, polling, and assistant-text extraction. It prefers the newest `Claude responded: …` heading and filters out page chrome and the user's own message.
- **`bridge/cua.py`** — small subprocess client for CuaDriver. CuaDriver 0.82.1 expects tool arguments as one JSON argument, not `--flag value` pairs. The client also starts the daemon if needed and maps permission errors.
- **`bridge/config.py`** — TOML loading and validation.
- **`bridge/store.py`** — SQLite jobs and messages.
- **`tests/fake_cua.py`** — deterministic stand-in for the CuaDriver CLI, used by the simulated end-to-end tests.

The bridge never executes shell commands itself. It only types text into Claude. Claude's own tool approvals and your Mac are the execution boundary.

## Current verified setup

The project created in the Claude desktop app is **Kairos Bridge**:

- Project URL: `https://claude.ai/epitaxy/project/chan_01SKdyrJ1oK2H76tueoKJYzi`
- Claude window title: `Kairos Bridge — Claude`
- Local `config.toml` contains `project_name = "Kairos Bridge"`.
- `config.toml` is git-ignored; `config.example.toml` is the tracked template.

The Kairos values below are the builder's verified setup, not a config for everyone. Replace `project_name` and the Discord IDs with your own before running the bot.

The bridge matches the project by **window title substring**, not by project ID. If you rename the project or Claude changes the window title, update `project_name`.

Real checks performed:

- `Reply with exactly: TOOL-OK-7` → `TOOL-OK-7`
- `What is 2+2? Answer with just the number.` → `4`
- In `Kairos Bridge`: `Reply with exactly: PROJECT-OK` → `PROJECT-OK`
- With a deliberately wrong project name, the controller refused with:
  `Claude project 'Not the Kairos project' not found. The bridge is pinned to that project and will not use another window.`

The Discord bot itself is not live in this checkout because `~/.claude-bridge.env` does not exist. The bot logic is covered by tests using Discord-shaped messages; the controller/CuaDriver path was exercised against the real app.

## Requirements

- macOS with the Claude desktop app installed and signed in.
- CuaDriver installed and available. This build was tested with CuaDriver 0.82.1. If your `cua-driver` is older, its CLI/tool protocol may differ; the bridge currently targets 0.82.1's JSON argument format.
- Python 3.9+ (tested on 3.9.6) or a newer Python supported by `discord.py`/`tomli` fallback. A virtual environment is recommended.
- A Discord application/bot with the intents and permissions described below.
- Accessibility and Screen Recording permission for CuaDriver.
- The Mac must be awake and Claude must be running on the current Space (or otherwise discoverable by CuaDriver).
- The bridge is local and single-machine. It is not a hosted service.

Install/update CuaDriver from its upstream release or the app bundle, then ensure the binary is either on `PATH` or set explicitly:

```toml
[cua]
binary = "/path/to/cua-driver"
```

If you do not set `binary`, the bridge looks for `cua-driver` on `PATH`, then falls back to `~/.local/bin/cua-driver` (on this Mac: `/Users/johnglenn/.local/bin/cua-driver`). If your binary is elsewhere, set `[cua] binary`.

## Quick start

### 1. Clone and install

```sh
cd ~
git clone https://github.com/kairosaeye-sudo/claude-bridge.git
cd claude-bridge
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

The repository is public. Clone over HTTPS without a token; use SSH if you prefer. If you already cloned it as `claude-discord-bridge`, use that folder name in the commands below.

### 2. Grant CuaDriver permissions

On the Mac that runs Claude:

```sh
~/.local/bin/cua-driver permissions grant
```

Approve **Accessibility** and **Screen Recording** when the macOS prompt appears. If no prompt appears, add CuaDriver manually in:

- System Settings → Privacy & Security → Accessibility
- System Settings → Privacy & Security → Screen Recording

Then check:

```sh
~/.local/bin/cua-driver permissions status --json
```

You want both accessibility and screen recording allowed. This is an OS consent prompt, not a code bug.

### 3. Create the Discord application and bot

1. Open the Discord Developer Portal and create an application.
2. Open the **Bot** tab and copy the bot token.
3. Enable the **Message Content Intent** (required to read message text).
4. Invite the bot with the `bot` scope. It does not need Administrator. Minimal permissions:
   - View Channels
   - Read Message History
   - Send Messages
5. If you use threads, make sure the bot can see the parent channel and the thread. The bridge treats a thread's parent channel as acceptable when the channel ID is allowlisted.

Put the token in a local env file, not in chat or the repo:

```sh
umask 077
cat > ~/.claude-bridge.env <<'EOF'
DISCORD_BRIDGE_TOKEN=your-bot-token-here
EOF
chmod 600 ~/.claude-bridge.env
```

Never paste the token into Discord, a prompt, or a commit. If a token leaks, reset it in the Developer Portal.

### 4. Configure the bridge

Copy the example:

```sh
cp config.example.toml config.toml
```

Edit `config.toml`. A realistic pinned setup:

```toml
[bot]
token_env = "DISCORD_BRIDGE_TOKEN"
allowed_user_ids = [123456789012345678]        # your Discord user ID
allowed_channel_ids = [123456789012345678]      # channel or thread IDs
prefix = "!"

[claude]
app_name = "Claude"
project_name = "Kairos Bridge"
timeout_sec = 900
poll_sec = 2
stable_polls = 3

[cua]
binary = ""
```

How to find IDs: enable Discord Developer Mode in Settings → Advanced, then right-click the user/channel and copy its ID (or copy the channel link and extract the ID).

- `allowed_user_ids` empty → the bot ignores everything.
- `allowed_channel_ids` empty → allowlisted users may use any channel.
- If `allowed_channel_ids` is set, a message is allowed when its channel ID **or** its parent thread/channel ID matches.
- `project_name` pins the Claude window. Leave it empty to use the current Claude window; set it when you want the guard.
- `timeout_sec` is the maximum wait for a reply; `poll_sec` is the polling interval; `stable_polls` is how many consecutive polls must agree before returning.
- `[cua] binary` is optional. If empty, the bridge uses `cua-driver` from `PATH`, then falls back to `~/.local/bin/cua-driver`.

### 5. Run the bot

Without launchd:

```sh
cd ~/claude-bridge
set -a
. ~/.claude-bridge.env
set +a
.venv/bin/python -m bridge.bot
```

Or use the helper:

```sh
./scripts/run-bridge.sh
```

`run-bridge.sh` sources `~/.claude-bridge.env`, checks that `DISCORD_BRIDGE_TOKEN` is present, and execs the venv Python.

### 6. Test in Discord

In an allowlisted channel or thread:

```
!status
!ask say hello in one sentence
```

`!status` should show the `Kairos Bridge — Claude` window title. `!ask` should return Claude's reply. If the bot is offline, check the token, bot invitation, and channel allowlist.

To check the Claude side without Discord:

```sh
cd ~/claude-bridge
.venv/bin/python -m bridge.bot --self-test
```

This starts the controller and prints the current window status. It does not send a prompt. On this Mac, CuaDriver permissions are granted and it passes. On another machine it can report `permissions_pending` until the OS permissions are granted.

## Configuration reference

`config.toml` (git-ignored) or `config.example.toml` (tracked):

```toml
[bot]
token_env = "DISCORD_BRIDGE_TOKEN"
allowed_user_ids = []
allowed_channel_ids = []
demo_channel_ids = []
allow_bot_messages = false
prefix = "!"

[claude]
app_name = "Claude"
project_name = ""
timeout_sec = 900
poll_sec = 2
stable_polls = 3

[cua]
binary = ""
```

Field notes:

- `token_env` — name of the environment variable containing the Discord bot token.
- `allowed_user_ids` — Discord user IDs allowed to command the bot. Empty means deny everyone.
- `allowed_channel_ids` — channel IDs allowed for those users. Empty means any channel. Threads are matched against both the thread ID and the parent channel ID.
- `demo_channel_ids` / `allow_bot_messages` — demo-only support for the bot responding to its own message in `#bridge-demo`. Keep both off in production.
- `prefix` — command prefix; default `!`.
- `app_name` — substring used to identify the macOS app (default `Claude`).
- `project_name` — required project pin. The bridge selects a window whose title contains this string (case-insensitive). Empty disables the project pin and uses the current Claude window.
- `timeout_sec` — maximum time to wait for a reply/action.
- `poll_sec` — seconds between accessibility polls.
- `stable_polls` — consecutive identical polls required before returning a reply.
- `cua.binary` — optional path to the `cua-driver` executable. If empty, `PATH` is used, then `~/.local/bin/cua-driver`.

`config.toml` is deliberately not committed because it is local machine configuration. The example is the tracked template.

## Project pinning in detail

The bridge does not switch projects for you. It pins one project by window title.

1. In Claude, open the sidebar and go to **Projects**.
2. Click **New project**, give it a name (for example `Kairos Bridge`), and create it.
3. Start a chat in that project.
4. Set `project_name` to the project name in `config.toml`.
5. Restart the bot (or run `--self-test`) and confirm `!status` shows the expected window title.

Behavior:

- The bridge looks for a Claude window whose title contains `project_name` (case-insensitive).
- It prefers on-screen windows; if none are on screen, it can fall back to a matching window in the list, but the app must be usable.
- If multiple windows match, it chooses the highest z-index among the on-screen candidates.
- If no window matches, it raises a clear error and does not send the prompt to another chat.
- The project URL is not used for matching. This is a deliberate simplicity tradeoff: window titles are stable enough for the current app, but they can change if Claude renames a project or changes its UI.
- If you rename the project, update `project_name` and restart the bot.
- If you need to switch projects, stop the bot, select the other project in Claude, and either update `project_name` or temporarily set it empty. The bridge does not automate project selection.

This is why the real test can prove the pin: with `project_name = "Not the Kairos project"`, the controller refuses instead of using the current chat.

## Running persistently (launchd)

The included LaunchAgent runs the bot as your user at login and keeps it running:

```sh
cd ~/claude-bridge
./scripts/install-launchd.sh
```

Check:

```sh
launchctl print gui/$(id -u)/com.kairos.claude-bridge
```

Logs:

- `/tmp/kairos-claude-bridge.log`
- `/tmp/kairos-claude-bridge.err`

Restart/stop:

```sh
launchctl kickstart -k gui/$(id -u)/com.kairos.claude-bridge
launchctl bootout gui/$(id -u)/com.kairos.claude-bridge
```

The installer generates the live plist with your actual repo path; the tracked `com.kairos.claude-bridge.plist` is an example. The generated plist calls `scripts/run-bridge.sh`, which sources `~/.claude-bridge.env` and requires the token. If you move the repo, rerun `./scripts/install-launchd.sh`. This is a user LaunchAgent, not a system daemon; it runs when you are logged in. Keep the Mac awake if you expect the bridge to work.

## Data, privacy, and audit

- The bridge writes `bridge.db` (SQLite) in the repo directory. It contains `jobs` (channel, user, kind, prompt, status, reply, error, timestamps) and `messages` (job, role, content, timestamp).
- `bridge.db` and its `-wal`/`-shm` companions are git-ignored. They contain prompt/reply text; treat them as sensitive local data.
- The Discord bot token is stored in `~/.claude-bridge.env` with mode `600`; it is not in the repo.
- `config.toml` is git-ignored because it contains local IDs and may contain environment-specific settings.
- There is no cloud relay in this design. The bridge runs on your Mac and talks to the local CuaDriver daemon and the Discord gateway.
- Discord and Claude also retain their own message/project history according to their services.
- If you need to wipe audit data, stop the bot, remove `bridge.db*`, and restart. Deleting the DB removes job/message history; it does not delete Discord or Claude history.
- The code contains no telemetry or outbound calls except Discord's gateway and the local CuaDriver CLI.

## Tests

Run the full suite:

```sh
cd ~/claude-bridge
scripts/test.sh
```

Current count: **29 tests**.

Coverage:

- Composer/button selection from an accessibility tree, including missing input and no matching button.
- Choosing the pinned project window and refusing a missing project.
- Typing, Enter, streaming replies, paragraph grouping, stable-reply detection, short replies, and timeouts.
- Extracting the newest assistant heading instead of page chrome or the user's message.
- New-chat/stop button clicks and their Command+N / Escape fallbacks.
- CuaDriver argument construction, JSON parsing, false-boolean omission, foreground delivery, and permission-denied mapping.
- Discord-shaped messages through the real bot: allowlist, usage errors, attachment rejection, status/new/stop, and SQLite job records.
- A full chain: Discord-shaped message → bot job → controller → CuaClient → `tests/fake_cua.py` simulated Claude app → reply.

The simulated app is deterministic and does not touch the real Claude UI. The real-app check is:

```sh
.venv/bin/python -m bridge.bot --self-test
```

On this Mac, CuaDriver permissions are granted, so the real-app path works. On another machine it may report `permissions_pending` until Accessibility/Screen Recording are granted; that is an OS consent issue, not a code bug.

Clean-clone verification used for the current build:

```sh
git clone https://github.com/kairosaeye-sudo/claude-bridge.git /tmp/claude-bridge-verify
cd /tmp/claude-bridge-verify
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
scripts/test.sh
```

Expected: `29 tests ... OK`.

## Demo and artifacts

- `demo/bridge-demo.mp4` — 40-second, 1280×720, 15 fps demo. It shows the 29-test run and a live exchange in `#bridge-demo`. The video uses the real bot/bridge/controller/CuaClient but `tests/fake_cua.py` for the Claude UI so the recording does not capture the live workspace. The real-window verification above is separate.
- `demo/claude-automation-one-pager.html` — source for a one-page 16:9 presentation.
- `demo/claude-automation-one-pager.png` / `.pdf` — exported slide. The PDF is 960×540 pt (16:9).
- `scripts/make_demo_video.py` — regenerates the MP4 from the test output/demo scenes.
- `scripts/demo_simulated.py` — deterministic printed simulated run.
- `config.demo.toml` — demo-only config: allows the bot's own messages in `#bridge-demo` and points at the fake Cua binary. Do not use it for production. The real `config.toml` has `allow_bot_messages = false` and no fake binary.

The demo is a mock-app demonstration, not a recording of your live workspace. The real-app checks are listed under Status/Current verified setup.

## Troubleshooting

**`permissions_pending` / `PermissionDenied`**

CuaDriver lacks Accessibility or Screen Recording. Run the grant command and approve, or add CuaDriver manually in System Settings → Privacy & Security. Then check `permissions status --json`. If the daemon was started before the permission changed, restart the bridge/launchd job.

**`Claude app window not found`**

Claude may not be running, may be on another Space, or the app name may have changed. Check:

```sh
~/.local/bin/cua-driver call list_windows
```

Make sure Claude is running and visible/on the current Space. Adjust `app_name` only if the app name genuinely differs.

**`Claude project '...' not found`**

The bridge is pinned and no window title contains that project. Check the actual window title with `!status` or `cua-driver call list_windows`. Update `project_name` if you renamed the project, or close/select the right project in Claude. Do not set it empty unless you intentionally want to allow the current window.

**`Could not find the message box`**

The accessibility tree no longer exposes a composer, or the UI changed. Send the `get_window_state` output (redact any sensitive text) so the controller can be tuned. This is the most likely failure after a Claude UI update.

**Empty, truncated, or wrong reply**

The reply may be in a surface the accessibility tree does not expose, or the newest assistant heading may not be available. Check `!status` and the raw accessibility tree. If the app renders the answer in a canvas/web surface without AX text, this UI-automation approach cannot extract it yet.

**`Claude is busy in this channel`**

A previous job is still running in that channel. Wait for it, or send `!stop` then retry. The bridge does not queue concurrent jobs.

**Timeout**

Increase `timeout_sec` if Claude is slow. Check whether generation is still running with `!status`; if it is stuck, use `!stop`. A timeout is stored as an error in `bridge.db`.

**Discord bot offline / no response**

- Is the process running? Check `/tmp/kairos-claude-bridge.log` or run the bot in the foreground.
- Is `DISCORD_BRIDGE_TOKEN` set in the environment used by the bot? `scripts/run-bridge.sh` sources `~/.claude-bridge.env`; a foreground run needs `set -a; . ~/.claude-bridge.env; set +a`.
- Is the bot invited to the channel with View Channels / Read Message History / Send Messages?
- Is **Message Content Intent** enabled?
- Is the user ID and channel/thread ID in `allowed_user_ids` / `allowed_channel_ids`?
- Did you restart the bot after changing `config.toml`?
- If using threads, check both the thread ID and parent channel ID.

**`config.toml` not found**

Copy `config.example.toml` to `config.toml` and edit it. The bot expects `config.toml` in the repo root by default; use `--config /path/to/config.toml` if needed.

**`DISCORD_BRIDGE_TOKEN` is not set**

For a foreground run, export it or source `~/.claude-bridge.env` with `set -a`. For launchd, ensure the plist/`run-bridge.sh` sees the env file. Do not put the token in `config.toml` or commit it.

**Old CuaDriver protocol**

The bridge targets CuaDriver 0.82.1's JSON argument format. If you have an older CuaDriver, upgrade it or adjust `bridge/cua.py`; older CLI versions may expect `--flag value` arguments instead.

**Python 3.9 / `tomllib`**

The code falls back to `tomli` on Python 3.9, and `requirements.txt` includes it for `<3.11`. Use the project virtual environment rather than system Python if you hit import issues.

## Limitations and roadmap

Current limitations:

- UI automation is fragile; Claude can change its accessibility tree at any time.
- Title-based project pinning, not project ID/URL.
- Text only; no attachments/files/images.
- No model/parameter control, slash commands, or direct tool invocation.
- No project switching or multi-project routing.
- One job per channel; no queue.
- No built-in approval workflow beyond Claude's own approvals.
- No scheduled jobs, webhooks, or hosted/multi-machine mode.
- No guarantee that the reply text is complete if it is rendered in a non-accessible surface.

Reasonable next steps:

- Add URL/project-ID pinning from the accessibility tree for stronger pinning.
- Add attachment upload/download support.
- Add slash commands and richer status (project, model, permission mode, job ID).
- Add a proper approval/queue layer for multi-user use.
- Add UI-contract tests or snapshots for Claude's accessibility tree.
- Add optional remote/hosted deployment with a secure tunnel, if needed.

## Security model

- **Default deny.** Empty `allowed_user_ids` means the bot ignores everything. Empty `allowed_channel_ids` means allowlisted users may use any channel; set channel IDs to restrict.
- **Allowlist both users and channels.** The bot checks the author ID and the channel/parent channel ID.
- **One job per channel.** A second job while a lock is held is rejected, preventing concurrent typing into the same Claude window.
- **No bridge shell execution.** The bridge types into Claude; it does not run commands itself.
- **Discord is untrusted input.** Even allowlisted users or a compromised account can paste text designed to make Claude act. Claude's own tool approvals are the backstop. Do not use this bridge as a substitute for reviewing what Claude is asked to do.
- **Powerful local permissions.** Accessibility + Screen Recording are broad. Grant them only on a Mac you control and only for a build you trust. The bridge can read/control the app UI, not arbitrary system commands by itself.
- **Secrets.** Keep `~/.claude-bridge.env` at mode `600`. This repo is public, but `config.toml`, `bridge.db`, `.venv`, and `.env` are not committed. Never commit tokens or `bridge.db`. Reset any leaked Discord token immediately.
- **No password handling.** The bridge never asks for or stores your macOS login password. Do not paste it into Discord or a prompt.
- **Audit trail.** Jobs/messages are written to `bridge.db`; treat that file as sensitive and delete/rotate it when appropriate.

### Public repository safety

- This repo is public. Anyone can read and clone it.
- Committed: source, tests, example config, demo assets, and installer scripts.
- Not committed: `config.toml`, `bridge.db`, `.venv`, `.env`, and `~/.claude-bridge.env`.
- Do not add a real Discord token, client ID, or your user/channel IDs to the repo.
- If you fork it, replace the example project name and allowlist with your own. The Kairos Bridge project name and IDs are not a universal config.
- Add a license if you want others to reuse the code. Without a license file, the default is all rights reserved.

## File layout

```text
bridge/
  bot.py          Discord client, allowlist, commands, jobs, replies
  controller.py   window/project selection, input/button discovery, typing, extraction
  cua.py          CuaDriver subprocess client and JSON protocol
  config.py       TOML loading/validation
  store.py        SQLite jobs/messages
tests/
  test_controller.py
  test_cua.py
  test_bot.py
  test_e2e_simulated.py
  fake_cua.py     deterministic CuaDriver stand-in
scripts/
  test.sh         compile + unittest
  run-bridge.sh   env loading + bot launcher
  install-launchd.sh
  make_demo_video.py
  demo_simulated.py
demo/
  bridge-demo.mp4
  claude-automation-one-pager.html/.png/.pdf
com.kairos.claude-bridge.plist  example only; install-launchd generates the live plist
config.example.toml   tracked template
config.toml           local, git-ignored
bridge.db             local audit DB, git-ignored
```

## Disclaimer

This is unofficial UI automation for the Claude desktop app. It depends on Claude's interface and macOS accessibility behavior, and it can break without notice. Use it only on machines and accounts you control, respect Claude's terms and your organization's policies, and do not use it to bypass approvals or to act on behalf of people who have not authorized it. Test before relying on it for important work.