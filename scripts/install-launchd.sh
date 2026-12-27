#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

PLIST="$HOME/Library/LaunchAgents/com.kairos.claude-bridge.plist"
mkdir -p "$(dirname "$PLIST")"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.kairos.claude-bridge</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$(pwd)/scripts/run-bridge.sh</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/tmp/kairos-claude-bridge.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/kairos-claude-bridge.err</string>
</dict>
</plist>
EOF
launchctl bootout gui/$(id -u)/com.kairos.claude-bridge 2>/dev/null || true
launchctl bootstrap gui/$(id -u) "$PLIST"
echo "Installed. Check with: launchctl print gui/$(id -u)/com.kairos.claude-bridge"
echo "Logs: /tmp/kairos-claude-bridge.log and /tmp/kairos-claude-bridge.err" >&2
