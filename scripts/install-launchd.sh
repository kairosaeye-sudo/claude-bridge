#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

PLIST="$HOME/Library/LaunchAgents/com.kairos.claude-bridge.plist"
mkdir -p "$(dirname "$PLIST")"
cp com.kairos.claude-bridge.plist "$PLIST"
launchctl bootout gui/$(id -u)/com.kairos.claude-bridge 2>/dev/null || true
launchctl bootstrap gui/$(id -u) "$PLIST"
echo "Installed. Check with: launchctl print gui/$(id -u)/com.kairos.claude-bridge"
echo "Logs: /tmp/kairos-claude-bridge.log and /tmp/kairos-claude-bridge.err" >&2
