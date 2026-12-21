#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -f "$HOME/.claude-bridge.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$HOME/.claude-bridge.env"
  set +a
fi

if [[ -z "${DISCORD_BRIDGE_TOKEN:-}" ]]; then
  echo "Missing DISCORD_BRIDGE_TOKEN. Create ~/.claude-bridge.env with:" >&2
  echo "  DISCORD_BRIDGE_TOKEN=your-bot-token" >&2
  exit 1
fi

exec .venv/bin/python -m bridge.bot
