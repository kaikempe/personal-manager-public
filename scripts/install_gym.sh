#!/bin/bash
# Sets up the gym tracker on the Mac: the iCloud folder "Manager Gym", the gym/ symlink in this repo,
# and a LaunchAgent that runs scripts/gym_ingest.py every 15 minutes and whenever a workout file
# lands in gym/sessions/. The same run refreshes plan.json (from the vault note PM_GYM_NOTE) and history.json,
# and keeps the "Gym · Day N" calendar events on the plan (PM_GYM_AUTOSYNC). Full setup: docs/gym.md.
# A second LaunchAgent (<label>.food) watches the vault folder of the food log (PM_FOOD_NOTE) and re-publishes the
# app's data the moment the note changes (whoever writes it), so the phone's Food tab is current within seconds.
#
#   ./scripts/install_gym.sh            install or update
#   ./scripts/install_gym.sh --token    print the sync token (for Netlify's GYM_TOKEN and the app's "Turn on upload")
#   ./scripts/install_gym.sh --remove   stop and remove the LaunchAgent (folder and data stay)
#
# Needs macOS to allow automation of Calendar for the process that runs it (gym events):
# System Settings > Privacy & Security > Automation.
set -euo pipefail

LABEL="$(python3 "$(dirname "$0")/pm_env.py" PM_LABEL_PREFIX).gym"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/personal-manager-gym.log"
PY="$(command -v python3)"
ICLOUD="$HOME/Library/Mobile Documents/com~apple~CloudDocs/Manager Gym"

FOOD_LABEL="$LABEL.food"
FOOD_PLIST="$HOME/Library/LaunchAgents/$FOOD_LABEL.plist"
FOOD_DIR="$(cd "$ROOT/scripts" && python3 -c 'import pm_env; print((pm_env.VAULT / pm_env.setting("PM_FOOD_NOTE")).parent)')"

TOKEN="$ROOT/data/gym_token"
if [ "${1:-}" = "--token" ]; then cat "$TOKEN"; echo; exit 0; fi

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootout "gui/$(id -u)/$FOOD_LABEL" 2>/dev/null || true
if [ "${1:-}" = "--remove" ]; then
  rm -f "$PLIST" "$FOOD_PLIST"
  echo "removed $LABEL"
  exit 0
fi

mkdir -p "$ICLOUD/sessions" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs" "$ROOT/data"
if [ ! -s "$TOKEN" ]; then   # shared secret between the Mac, your Netlify site and the phone app (docs/gym.md)
  ( umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$TOKEN" )
  echo "created the sync token in data/gym_token: set it as GYM_TOKEN on your Netlify site (docs/gym.md)"
fi
[ -e "$ROOT/gym" ] || ln -s "$ICLOUD" "$ROOT/gym"
grep -qx '/gym' "$ROOT/.gitignore" || echo '/gym' >> "$ROOT/.gitignore"   # root symlink only: a bare 'gym' also ignored app/gym/

cat > "$PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$PY</string><string>$ROOT/scripts/gym_ingest.py</string></array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>RunAtLoad</key><true/>
  <key>StartInterval</key><integer>900</integer>
  <key>WatchPaths</key><array><string>$ICLOUD/sessions/</string></array>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PLISTEOF
launchctl bootstrap "gui/$(id -u)" "$PLIST"
if [ -d "$FOOD_DIR" ]; then
  cat > "$FOOD_PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$FOOD_LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$PY</string><string>$ROOT/scripts/gym_pull.py</string><string>--push</string></array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>WatchPaths</key><array><string>$FOOD_DIR/</string></array>
  <key>ThrottleInterval</key><integer>5</integer>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PLISTEOF
  launchctl bootstrap "gui/$(id -u)" "$FOOD_PLIST"
  echo "installed $FOOD_LABEL: publishes when $FOOD_DIR changes"
fi
echo "installed $LABEL: every 15 min and on new files in $ICLOUD/sessions/, log at $LOG"
