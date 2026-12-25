# Claude Discord Bridge

A local bridge that turns Discord messages into requests for **Claude Code** in a pinned project directory. You type a request in an allowlisted Discord channel or thread; the bridge runs `claude -p` with an Anthropic API key, waits for the result, and posts it back in Discord.

Default **API mode** uses the Claude Code CLI and your own `ANTHROPIC_API_KEY`. It does not use the Claude Desktop app login or desktop UI. An optional **UI mode** drives the Claude desktop app through CuaDriver for legacy/desktop-specific use; it does not use API keys and is not the default.

This is not Anthropic's official Claude Code Discord plugin. It is a separate bridge around the Claude Code CLI (or, optionally, the desktop app UI).

## Status

- **39/39 tests pass**, including a clean-clone run.
- **API mode** is implemented and unit-tested with a fake `claude` executable: it pins `project_dir`, passes `ANTHROPIC_API_KEY` in the subprocess environment (never in argv), runs `claude -p --output-format json`, resumes the returned `session_id`, and reports missing keys/projects/CLI errors.
- The Claude Desktop UI path was previously verified against the real app (`TOOL-OK-7`, `4`, and `PROJECT-OK` in Kairos Bridge), but it is no longer the default.
- The Discord bot is tested with Discord-shaped messages, but this checkout is not connected to a live Discord gateway until you put a bot token in `~/.claude-bridge.env`.
- Tested with Python 3.9.6 and the project's venv; newer Pythons are supported through `requirements.txt`.

## What it does

Default API mode:

- `!ask <request>` — run `claude -p <request> --output-format json` in the configured `project_dir` with `ANTHROPIC_API_KEY`, then return the result.
- `!new` — clear the bridge's session so the next `!ask` starts a fresh Claude Code session.
- `!stop` — note that non-interactive `claude -p` runs are not interruptible from Discord; the job finishes or times out.
- `!status` — report runtime, project directory, session ID, and whether the API key is configured (never the key value).
- Replies are edited into the original bot message and, if longer than about 1,800 characters, continued as follow-up messages so Discord's 2,000-character limit is respected.
- The bridge records jobs and messages in a local SQLite database for audit.

Optional UI mode:

- `!ask <request>` — type into the pinned Claude desktop window, press Enter, poll the accessibility tree, and return the reply.
- `!new` — start a new desktop chat (New chat button, then Command+N).
- `!stop` — click Stop, then Escape if needed.
- `!status` — report window title, busy state, and accessibility element count.

### Not included

- Attachments, file uploads, and image inputs are not wired up. Text prompts only.
- Model selection, parameter changes, slash commands, and direct tool control are not exposed. Claude Code's own model/tool behavior and permissions still apply.
- There is no project switcher. API mode pins one directory; UI mode pins one window title. The bridge does not choose among projects.
- The bridge is not a general remote shell. It invokes Claude Code; anything Claude then does is Claude's action under your permission mode on your Mac.
- API mode is one job at a time per Discord channel. A second request while Claude is busy is rejected, not queued.
- API mode does not expose an interactive `!stop`: a `claude -p` run is non-interactive. It finishes, fails, or hits `timeout_sec`.
- API mode does not read the Claude Desktop app, its login, or claude.ai chat/project history. It works in a local project directory.

## Architecture

Default API mode:

```text
Discord message
  → discord.py Bridge (allowlist, prefix, per-channel lock, SQLite job)
  → ClaudeCodeController
  → claude -p <prompt> --output-format json
      cwd = configured project_dir
      env = parent env + ANTHROPIC_API_KEY (never in argv)
  → Claude Code result JSON (result, session_id, cost, usage)
  → reply text → Discord
```

Optional UI mode:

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
- **`bridge/claude_code.py`** — API-mode controller. It validates the project directory and API key, builds the `claude` command, runs it with the key in the environment, parses the JSON result, and tracks the session ID for `--resume`.
- **`bridge/controller.py`** — UI-mode window/project selection, composer/button discovery, typing, Enter, polling, and assistant-text extraction. It prefers the newest `Claude responded: …` heading and filters out page chrome and the user's own message.
- **`bridge/cua.py`** — small subprocess client for CuaDriver. CuaDriver 0.82.1 expects tool arguments as one JSON argument, not `--flag value` pairs. The client also starts the daemon if needed and maps permission errors.
- **`bridge/config.py`** — TOML loading and validation, including `runtime = "api" | "ui"`.
- **`bridge/store.py`** — SQLite jobs and messages.
- **`tests/fake_claude.py`** — deterministic stand-in for the `claude` executable used by API-mode tests.
- **`tests/fake_cua.py`** — deterministic stand-in for the CuaDriver CLI, used by UI-mode simulated tests.

The bridge never executes shell commands itself. In API mode it launches `claude`; in UI mode it types text into Claude. Claude's own tool approvals and your Mac/permissions are the execution boundary.

## Current verified setup

The repo defaults to API mode. The local `config.toml` has:

- `runtime = "api"`
- `project_dir = "/Users/johnglenn/website-glowup-campaign"`
- `api_key_env = "ANTHROPIC_API_KEY"`
- `permission_mode = "acceptEdits"`

That is the project directory the bridge is allowed to run Claude Code in. API mode pins the **directory**, not a window title or a claude.ai chat project.

The separate Claude Desktop project **Kairos Bridge** still exists for UI-mode work:

- Project URL: `https://claude.ai/epitaxy/project/chan_01SKdyrJ1oK2H76tueoKJYzi`
- Claude window title: `Kairos Bridge — Claude`
- Local `config.toml` previously used `project_name = "Kairos Bridge"` for UI mode.
- `config.toml` is git-ignored; `config.example.toml` is the tracked template.

API-mode checks performed:

- `ask` passes the project directory as the subprocess `cwd`.
- `ask` passes the API key only in the subprocess environment, not in argv.
- The first turn starts a session; the next turn uses `--resume <session_id>`.
- `!new` clears the session; the next turn has no `--resume`.
- Missing API key, missing project directory, non-JSON output, and CLI errors produce clear `ControllerError` messages.
- 39/39 tests pass, including a clean-clone run.

A live API call was not run in this checkout because no `ANTHROPIC_API_KEY` is present. Set the key and `claude` on `PATH`, then use `!status` and `!ask` to verify.

The Claude Desktop UI path was previously verified against the real app (`TOOL-OK-7`, `4`, and `PROJECT-OK` in Kairos Bridge), but it is no longer the default.

The Discord bot itself is not live in this checkout because `~/.claude-bridge.env` does not exist. The bot logic is covered by tests using Discord-shaped messages; the API controller is covered by fake-CLI tests.

## Requirements

API mode (default):

- macOS or another machine with the `claude` CLI installed and on `PATH` (or set `[claude] claude_bin`).
- A Claude Console/Anthropic API key in `ANTHROPIC_API_KEY` (or another env var named by `api_key_env`). API mode bills that key; it does not use the Claude Desktop app login.
- A local project directory that exists and is writable by the bridge user.
- Python 3.9+ (tested on 3.9.6) or newer; a virtual environment is recommended.
- A Discord application/bot with the intents and permissions described below.
- The bridge is local and single-machine. It is not a hosted service.

UI mode (optional/legacy):

- macOS with the Claude desktop app installed and signed in.
- CuaDriver installed and available. This build was tested with CuaDriver 0.82.1. If your `cua-driver` is older, its CLI/tool protocol may differ; the bridge currently targets 0.82.1's JSON argument format.
- Accessibility and Screen Recording permission for CuaDriver.
- The Mac must be awake and Claude must be running on the current Space (or otherwise discoverable by CuaDriver).

Install/update CuaDriver only if you use UI mode. API mode does not need CuaDriver, Accessibility, or Screen Recording.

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
cd claude-discord-bridge
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

The repository is private; use your usual GitHub authentication (`gh repo clone ...` or an SSH key).

### 2. Install Claude Code and set the API key

API mode needs the `claude` CLI and an Anthropic API key. Check:

```sh
claude --version
printf '%s\n' "${ANTHROPIC_API_KEY:+set}"   # prints "set" if the key exists
```

Do not paste the key into Discord or the repo. Put it in a local env file or your shell environment:

```sh
umask 077
cat > ~/.claude-bridge.env <<'EOF'
ANTHROPIC_API_KEY=your-api-key-here
DISCORD_BRIDGE_TOKEN=your-bot-token-here
EOF
chmod 600 ~/.claude-bridge.env
```

Use a dedicated API key/account for this bridge. API usage is billed per token; the key should be treated like a password and rotated if it leaks.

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

Edit `config.toml`. A realistic API-mode setup:

```toml
[bot]
token_env = "DISCORD_BRIDGE_TOKEN"
allowed_user_ids = [123456789012345678]        # your Discord user ID
allowed_channel_ids = [123456789012345678]      # channel or thread IDs
prefix = "!"

[claude]
runtime = "api"
project_dir = "/Users/you/projects/my-project"
api_key_env = "ANTHROPIC_API_KEY"
claude_bin = "claude"
permission_mode = "acceptEdits"
timeout_sec = 900
poll_sec = 2
stable_polls = 3

[cua]
binary = ""
```

For UI mode, use `runtime = "ui"` and set `app_name`/`project_name` instead of `project_dir`.

How to find IDs: enable Discord Developer Mode in Settings → Advanced, then right-click the user/channel and copy its ID (or copy the channel link and extract the ID).

- `allowed_user_ids` empty → the bot ignores everything.
- `allowed_channel_ids` empty → allowlisted users may use any channel.
- If `allowed_channel_ids` is set, a message is allowed when its channel ID **or** its parent thread/channel ID matches.
- `project_dir` is the only project pin in API mode. The bridge runs every `claude -p` with that directory as `cwd`; it will not fall back to another directory.
- `api_key_env` names the environment variable holding the key. The key is passed to the `claude` subprocess in its environment, not in argv and not logged.
- `permission_mode` is passed to Claude Code. `acceptEdits` auto-approves file edits and common filesystem commands; other modes may prompt or fail in non-interactive runs. Do not use bypass modes unless you have deliberately accepted that risk.
- `timeout_sec` is the maximum wait for a Claude Code process; `poll_sec`/`stable_polls` are UI-mode-only polling settings.
- `[cua] binary` is optional for UI mode. If empty, the bridge uses `cua-driver` from `PATH`, then falls back to `~/.local/bin/cua-driver`.

### 5. Run the bot

Without launchd:

```sh
cd ~/claude-discord-bridge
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

`!status` should report `Runtime: api`, the configured project directory, and the session. `!ask` should return Claude Code's reply. If the bot is offline, check the token, bot invitation, and channel allowlist.

To check the API side without Discord:

```sh
cd ~/claude-discord-bridge
set -a
. ~/.claude-bridge.env
set +a
.venv/bin/python -m bridge.bot --self-test
```

This validates the configured runtime and prints status. In API mode it requires a valid `project_dir` and API key; it does not send a prompt. On another machine it can report missing key/project/CLI errors.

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
# Default: Claude Code CLI + API key.
runtime = "api"
project_dir = "/path/to/project"
api_key_env = "ANTHROPIC_API_KEY"
claude_bin = "claude"
permission_mode = "acceptEdits"
timeout_sec = 900
poll_sec = 2
stable_polls = 3

# Optional UI mode (runtime = "ui"):
# app_name = "Claude"
# project_name = ""
# poll_sec = 2
# stable_polls = 3

[cua]
binary = ""
```

Field notes:

- `token_env` — name of the environment variable containing the Discord bot token.
- `allowed_user_ids` — Discord user IDs allowed to command the bot. Empty means deny everyone.
- `allowed_channel_ids` — channel IDs allowed for those users. Empty means any channel. Threads are matched against both the thread ID and the parent channel ID.
- `demo_channel_ids` / `allow_bot_messages` — demo-only support for the bot responding to its own message in `#bridge-demo`. Keep both off in production.
- `prefix` — command prefix; default `!`.
- `runtime` — `"api"` (default) for Claude Code CLI + `ANTHROPIC_API_KEY`; `"ui"` for the Claude desktop app via CuaDriver. Invalid values fail config loading.
- `project_dir` — API-mode project pin. Every `claude -p` runs with this directory as `cwd`; no fallback.
- `api_key_env` — environment variable containing the API key. The key is passed only to the subprocess environment, never argv/logs.
- `claude_bin` — path or name of the `claude` executable. Default `claude` (from `PATH`).
- `permission_mode` — Claude Code permission mode. Default `acceptEdits`; `bypassPermissions` is possible but not recommended.
- `app_name` — UI-mode substring used to identify the macOS app (default `Claude`).
- `project_name` — UI-mode window-title pin. The bridge selects a window whose title contains this string (case-insensitive). Empty disables the project pin and uses the current Claude window.
- `timeout_sec` — maximum time to wait for a reply/action or API process.
- `poll_sec` — seconds between accessibility polls (UI mode).
- `stable_polls` — consecutive identical polls required before returning a reply (UI mode).
- `cua.binary` — optional path to the `cua-driver` executable. If empty, `PATH` is used, then `~/.local/bin/cua-driver` (UI mode only).

`config.toml` is deliberately not committed because it is local machine configuration. The example is the tracked template.

## Project pinning in detail

API mode pins a **directory**, not a window title or a claude.ai chat project:

1. Put the project in a local directory (for example `/Users/you/projects/my-project`).
2. Set `project_dir` to that absolute path in `config.toml`.
3. Restart the bot (or run `--self-test`) and confirm `!status` reports the directory.
4. Every `claude -p` runs with that directory as `cwd`. The controller does not fall back to the current working directory or another project.
5. If the directory does not exist, `!status`/`!ask` fail with `Project directory not found`.

This is the closest API-mode equivalent of "only work out of that project": Claude Code's workspace is the directory. It does not automatically inherit a claude.ai project's chat history or knowledge files. If you need that context, put it in the project directory (for example a `CLAUDE.md` or reference files) or include it in the prompt.

UI mode pins a **window title**:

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
- The project URL is not used for matching. Window titles can change if Claude renames a project or changes its UI.
- If you rename the project, update `project_name` and restart the bot.
- If you need to switch projects, stop the bot, select the other project in Claude, and update `project_name`. The bridge does not automate project selection.

This is why the UI-mode test can prove the pin: with `project_name = "Not the Kairos project"`, the controller refuses instead of using the current chat.

API mode's guard is the directory itself: with `project_dir` pointing to one project, a missing or different directory fails rather than defaulting elsewhere.

## Running persistently (launchd)

The included LaunchAgent runs the bot as your user at login and keeps it running:

```sh
cd ~/claude-discord-bridge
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

The plist calls `scripts/run-bridge.sh`, which sources `~/.claude-bridge.env` and requires the token. Edit the plist or paths if your repo location or venv changes. This is a user LaunchAgent, not a system daemon; it runs when you are logged in. Keep the Mac awake if you expect the bridge to work.

## Data, privacy, and audit

- The bridge writes `bridge.db` (SQLite) in the repo directory. It contains `jobs` (channel, user, kind, prompt, status, reply, error, timestamps) and `messages` (job, role, content, timestamp).
- `bridge.db` and its `-wal`/`-shm` companions are git-ignored. They contain prompt/reply text; treat them as sensitive local data.
- The Discord bot token and `ANTHROPIC_API_KEY` are stored in `~/.claude-bridge.env` with mode `600`; neither is in the repo.
- `config.toml` is git-ignored because it contains local IDs and project paths.
- In API mode the bridge runs `claude` locally and sends the prompt/result to the Anthropic API over HTTPS; the API key is used by the local `claude` process, not by a cloud relay in this repo. In UI mode it talks to the local CuaDriver daemon and the Discord gateway.
- Discord and Claude Code/Anthropic also retain their own message/project history according to their services.
- If you need to wipe audit data, stop the bot, remove `bridge.db*`, and restart. Deleting the DB removes job/message history; it does not delete Discord or Claude Code/Anthropic history.
- The code contains no telemetry. Outbound traffic is the Discord gateway, the Anthropic API via `claude`, and (UI mode) the local CuaDriver CLI.

## Tests

Run the full suite:

```sh
cd ~/claude-discord-bridge
scripts/test.sh
```

Current count: **39 tests**.

Coverage:

- API mode: project directory as subprocess `cwd`, API key only in the subprocess environment (never argv), `claude -p --output-format json`, `--resume` after the first turn, `!new` clearing the session, missing key/project/CLI errors, non-JSON output, Claude error JSON, and status reporting without leaking the key.
- UI mode: composer/button selection from an accessibility tree, including missing input and no matching button; choosing the pinned project window and refusing a missing project; typing, Enter, streaming replies, paragraph grouping, stable-reply detection, short replies, and timeouts; extracting the newest assistant heading; new-chat/stop button clicks and fallbacks; CuaDriver argument construction, JSON parsing, false-boolean omission, foreground delivery, and permission-denied mapping.
- Discord-shaped messages through the real bot: allowlist, usage errors, attachment rejection, status/new/stop, and SQLite job records.
- A full API chain: Discord-shaped message → bot job → `ClaudeCodeController` → `tests/fake_claude.py` → reply.
- A full UI chain: Discord-shaped message → bot job → controller → CuaClient → `tests/fake_cua.py` simulated Claude app → reply.

The simulated app/CLI is deterministic and does not touch the real Claude UI or API. Real checks:

```sh
# API mode (requires a valid key and project_dir)
set -a; . ~/.claude-bridge.env; set +a
.venv/bin/python -m bridge.bot --self-test

# UI mode (requires CuaDriver permissions)
.venv/bin/python -m bridge.bot --self-test
```

The UI-mode real-app checks previously performed were `TOOL-OK-7`, `4`, and `PROJECT-OK` in Kairos Bridge. A live API call was not run in this checkout because no key is present.

Clean-clone verification used for the current build:

```sh
git clone https://github.com/kairosaeye-sudo/claude-bridge.git /tmp/claude-bridge-verify
cd /tmp/claude-bridge-verify
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
scripts/test.sh
```

Expected: `39 tests ... OK`.

## Demo and artifacts

- `demo/bridge-demo.mp4` — 40-second, 1280×720, 15 fps demo. It shows the earlier UI-mode test run and a live exchange in `#bridge-demo`, using the real bot/bridge/controller/CuaClient but `tests/fake_cua.py` for the Claude UI. Production is now API mode; this video is historical UI-mode evidence, not the default path.
- `demo/claude-automation-one-pager.html` — source for a one-page 16:9 presentation, now API-mode focused.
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

**`ANTHROPIC_API_KEY is not set`**

API mode requires the key. Check that it is exported in the environment the bot uses (`scripts/run-bridge.sh` sources `~/.claude-bridge.env`). Do not put the key in `config.toml` or commit it. If the key is expired/disabled, Claude Code will return an authentication error; use a valid key.

**`project_dir is not set` / `Project directory not found`**

API mode pins one directory. Set `[claude] project_dir` to an existing absolute path. It does not fall back to the current working directory or another project.

**`Claude Code executable not found`**

Install Claude Code or set `[claude] claude_bin` to its absolute path. `claude` must be on `PATH` for the bot/launchd environment, not just your interactive shell.

**`Claude Code returned non-JSON output` / `Claude Code failed with exit code ...`**

The CLI returned plain text or a non-zero exit. Check the terminal manually with the same `claude -p ... --output-format json` command and the same `cwd`/key. Common causes: a permission prompt in non-interactive mode, a bad permission mode, a broken install, or an API error. Increase `timeout_sec` only after confirming the prompt is not waiting.

**`permission mode` prompts / hangs in API mode**

Non-interactive `claude -p` should not wait for interactive approval, but some permission configurations can still stall. `acceptEdits` auto-approves file edits and common filesystem commands. If a run hangs, check `!status`/logs, consider a safer permission mode or a sandbox, and keep `timeout_sec` bounded. Do not solve a permission prompt by switching to `bypassPermissions` casually.

**Old CuaDriver protocol**

The bridge targets CuaDriver 0.82.1's JSON argument format. If you have an older CuaDriver, upgrade it or adjust `bridge/cua.py`; older CLI versions may expect `--flag value` arguments instead.

**Python 3.9 / `tomllib`**

The code falls back to `tomli` on Python 3.9, and `requirements.txt` includes it for `<3.11`. Use the project virtual environment rather than system Python if you hit import issues.

## Limitations and roadmap

Current limitations:

- API mode is directory-pinned, not claude.ai project/URL-pinned; it does not inherit the desktop app's chat history or knowledge files.
- `!stop` cannot interrupt a non-interactive `claude -p` run; it finishes, fails, or hits `timeout_sec`.
- API mode has no live streaming reply; it returns the completed JSON result. Large replies may take longer and are chunked only when posted to Discord.
- Session IDs are held in memory by the controller; a bridge restart starts a fresh session unless you add persistence/resume-by-id.
- UI mode remains title-based window pinning, not project ID/URL; it is the fragile path.
- Text only; no attachments/files/images through Discord.
- No model/parameter control, slash commands, or direct tool invocation by the bridge.
- No project switching or multi-project routing.
- One job per channel; no queue.
- No built-in approval workflow beyond Claude Code's/Claude's own approvals.
- No scheduled jobs, webhooks, or hosted/multi-machine mode.
- No guarantee that a UI-mode reply is complete if it is rendered in a non-accessible surface.

Reasonable next steps:

- Persist the API session ID and support resume after bridge restart.
- Add explicit cancellation for API jobs (process handle/kill) if you need `!stop`.
- Add attachment upload/download support and a file/URL input path.
- Add slash commands and richer status (runtime, project, session, permission mode, job ID, cost).
- Add a proper approval/queue layer for multi-user use.
- For UI mode, add URL/project-ID pinning from the accessibility tree and UI-contract tests.
- Add optional remote/hosted deployment with a secure tunnel, if needed.

## Security model

- **Default deny.** Empty `allowed_user_ids` means the bot ignores everything. Empty `allowed_channel_ids` means allowlisted users may use any channel; set channel IDs to restrict.
- **Allowlist both users and channels.** The bot checks the author ID and the channel/parent channel ID.
- **One job per channel.** A second job while a lock is held is rejected, preventing concurrent Claude Code/UI runs in that channel.
- **No bridge shell execution.** The bridge does not parse/execute shell commands itself. In API mode it launches the `claude` executable with argv and an environment; in UI mode it types text into Claude. Claude's/Claude Code's permissions and your Mac are the execution boundary.
- **API key handling.** `ANTHROPIC_API_KEY` is passed only to the `claude` subprocess environment, never argv/logs. Keep `~/.claude-bridge.env` at mode `600`; use a dedicated key/account; rotate if leaked. API usage is billed per token.
- **Project directory scope.** API mode writes/executes only with `project_dir` as `cwd`. It does not fall back to another directory. Keep that directory limited to work the bridge is authorized to touch.
- **Permission mode.** Default `acceptEdits` auto-approves file edits and common filesystem commands. Other modes may prompt or fail in non-interactive runs; `bypassPermissions` is not recommended.
- **Discord is untrusted input.** Even allowlisted users or a compromised account can paste text designed to make Claude act. Claude Code's own tool approvals are the backstop. Do not use this bridge as a substitute for reviewing what Claude is asked to do.
- **Powerful local permissions (UI mode).** Accessibility + Screen Recording are broad. Grant them only on a Mac you control and only for a build you trust. The bridge can read/control the app UI, not arbitrary system commands by itself.
- **Secrets.** Keep `~/.claude-bridge.env` at mode `600`, keep the repo private if it contains local config, and never commit tokens, `ANTHROPIC_API_KEY`, or `bridge.db`. Reset any leaked Discord token or rotate any leaked API key immediately.
- **No password handling.** The bridge never asks for or stores your macOS login password. Do not paste it into Discord or a prompt.
- **Audit trail.** Jobs/messages are written to `bridge.db`; treat that file as sensitive and delete/rotate it when appropriate.

## File layout

```text
bridge/
  bot.py          Discord client, allowlist, commands, jobs, replies
  claude_code.py  API-mode controller (claude -p + ANTHROPIC_API_KEY)
  controller.py   UI-mode window/project selection, input/button discovery, typing, extraction
  cua.py          CuaDriver subprocess client and JSON protocol
  config.py       TOML loading/validation
  store.py        SQLite jobs/messages
tests/
  test_api_controller.py
  test_controller.py
  test_cua.py
  test_bot.py
  test_e2e_simulated.py
  fake_claude.py  deterministic claude stand-in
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
config.example.toml   tracked template
config.toml           local, git-ignored
bridge.db             local audit DB, git-ignored
```

## Disclaimer

Default API mode invokes the Claude Code CLI with your Anthropic API key and a pinned project directory. It is unofficial automation around the CLI, not an official Anthropic integration. UI mode is unofficial UI automation for the Claude desktop app; it depends on Claude's interface and macOS accessibility behavior and can break without notice. Use it only on machines and accounts you control, respect Claude's/Anthropic's terms and your organization's policies, and do not use it to bypass approvals or to act on behalf of people who have not authorized it. Test before relying on it for important work.