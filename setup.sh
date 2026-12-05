#!/bin/bash
# One-time onboarding. Run: ./setup.sh   (safe to re-run; keeps what exists)
# Creates your private files from the examples, writes config.env, installs the calendar export, then lets you pick
# the optional modules (mail, phone inbox, weekly review, vault, Siri, gym). Every module is explained in docs/modules.md.
# Try it first without any setup:  python3 dashboard/server.py --demo
# Non-interactive (all defaults, installs nothing):  PM_SETUP_DEFAULTS=1 ./setup.sh
# Non-interactive with modules:  PM_SETUP_DEFAULTS=1 PM_SETUP_MODULES=dashboard,state ./setup.sh
set -euo pipefail
cd "$(dirname "$0")"

say() { printf '\n\033[1m%s\033[0m\n' "$1"; }
ask() {
  local r
  if [ -n "${PM_SETUP_DEFAULTS:-}" ]; then echo "$2"; return; fi
  read -r -p "$1 [$2] " r || r=""   # closed input (piped, ctrl-D): take the default instead of exiting
  echo "${r:-$2}"
}

[ "$(uname)" = "Darwin" ] || { echo "Setup needs macOS (background jobs use launchd; Calendar, Reminders and Mail use Apple APIs)."; echo "The demo runs anywhere: python3 dashboard/server.py --demo"; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required (install the Xcode command line tools: xcode-select --install)."; exit 1; }

say "1/6  Your private files (gitignored: edit them freely)"
[ -f state.md ]    || sed "s/YYYY-MM-DD/$(date +%F)/" examples/state.md > state.md
[ -f items.json ]  || cp examples/items.json items.json
[ -d registry ]    || { mkdir registry; cp examples/registry/*.md registry/; }
[ -f CLAUDE.md ]   || cp CLAUDE.example.md CLAUDE.md
mkdir -p data config
echo "state.md, items.json, registry/, CLAUDE.md are ready."

say "2/6  Settings (config.env)"
SOURCES="eventkit"
if [ -f config.env ]; then
  echo "config.env exists, keeping it. Edit it by hand; scripts/pm_env.py lists every setting."
  SOURCES="$(python3 scripts/pm_env.py PM_CALENDAR_SOURCES)"
else
  NAME="$(ask 'Your first name (tasks are filed for it; flights starting with it are yours)' '')"
  TZ_GUESS="$(readlink /etc/localtime 2>/dev/null | sed 's|.*/zoneinfo/||')"
  TZNAME="$(ask 'Your timezone (IANA name, e.g. Europe/Berlin)' "${TZ_GUESS:-UTC}")"
  until python3 -c 'import sys, zoneinfo; zoneinfo.ZoneInfo(sys.argv[1])' "$TZNAME" 2>/dev/null; do
    [ -z "${PM_SETUP_DEFAULTS:-}" ] || { TZNAME=UTC; break; }
    TZNAME="$(ask "Unknown timezone '$TZNAME'. Timezone" 'UTC')"
  done
  echo "Calendars: 1 = Apple Calendar (everything Calendar.app shows), 2 = ICS feed links (Google, Outlook, school), 3 = both"
  case "$(ask 'Calendar source' '1')" in 2) SOURCES="ics" ;; 3) SOURCES="eventkit,ics" ;; *) SOURCES="eventkit" ;; esac
  WRITE="$(ask 'Apple calendar the tools may ADD events to (create-only)' 'Private')"
  RO="$(ask 'Calendars that must never be touched, comma separated (school, work feeds)' '')"
  MAIL="$(ask 'Mail.app accounts for mail suggestions, comma separated' 'iCloud')"
  cat > config.env <<CFG
# Your settings, read by scripts/pm_env.py (which lists every setting and its default). Never committed.
PM_OWNER_NAME=$NAME
PM_TIMEZONE=$TZNAME
PM_CALENDAR_SOURCES=$SOURCES
PM_WRITE_CALENDAR=$WRITE
PM_READONLY_CALENDARS=$RO
MAIL_ACCOUNTS=$MAIL
# Optional:
# VAULT_DIR=$HOME/Documents/Vault           Obsidian vault for vault sync, gym plan and chat memory
# PM_CLASS_CALENDARS=University              calendars whose events are classes (gym planning)
# GYM_SITE_URL=https://your-gym-log.netlify.app
CFG
  echo "Wrote config.env."
fi
has_feeds() { [ -f ics_feeds.txt ] && grep -Eqv '^[[:space:]]*(#|$)' ics_feeds.txt; }
if [[ "$SOURCES" == *ics* ]]; then
  [ -f ics_feeds.txt ] || { cp ics_feeds.example.txt ics_feeds.txt; echo "Created ics_feeds.txt (it explains where to find each calendar's link)."; }
  if ! has_feeds; then
    URL="$(ask 'First calendar link (ICS/webcal URL or .ics file; empty = add it later in ics_feeds.txt)' '')"
    [ -z "$URL" ] || { printf 'Calendar | %s\n' "$URL" >> ics_feeds.txt; echo "Added it to ics_feeds.txt (rename 'Calendar' there if you like)."; }
  fi
fi

say "3/6  Your own chat rules (optional)"
[ -f config/chat_rules.md ] || cat > config/chat_rules.md <<'RULES'
- Travel: public transport (change to how you travel; the chat uses it for travel times).
RULES
echo "config/chat_rules.md is added to the dashboard chat's instructions. Plugins: see plugins/README.md."

say "4/6  Calendar export (every 15 minutes)"
if [ -n "${PM_SETUP_DEFAULTS:-}" ]; then
  echo "skipped (PM_SETUP_DEFAULTS)"
elif [ ! -t 0 ]; then
  echo "skipped: no terminal to confirm the install. Run ./setup.sh in Terminal, or: ./scripts/install_calendar_export.sh \"\$PWD/data\""
elif [[ "$SOURCES" == "ics" ]] && ! has_feeds; then
  echo "skipped: ics_feeds.txt has no calendar link yet. Add one, then run: ./scripts/install_calendar_export.sh \"\$PWD/data\""
elif [[ "$(ask 'Install it now? (y/n)' 'y')" =~ ^[Yy] ]]; then
  PY="$(command -v python3)"
  if [[ "$SOURCES" == *eventkit* ]]; then
    echo "macOS will ask for Calendar access: click Allow."
    if { [ -x .venv/bin/python ] || python3 -m venv .venv; } && .venv/bin/python -m pip install -q pyobjc-framework-EventKit; then
      PY="$PWD/.venv/bin/python"
      grep -q '^REMINDERS_PY=' config.env || echo "REMINDERS_PY=$PY" >> config.env
    else
      echo "Could not install pyobjc-framework-EventKit (offline?). Re-run ./setup.sh later; it keeps what exists."
    fi
  fi
  ./scripts/install_calendar_export.sh "$PWD/data" "$PY" || echo "Calendar export failed; re-run: ./scripts/install_calendar_export.sh \"\$PWD/data\" \"$PY\""
fi

say "5/6  Claude (optional)"
if command -v claude >/dev/null; then
  echo "Claude Code found. The chat, mail suggestions and inbox use YOUR own Claude login."
else
  echo "Claude Code CLI not found. The dashboard works without it. To turn on the chat and suggestions, install it"
  echo "from https://claude.com/claude-code and run 'claude' once to log in."
fi

say "6/6  Optional modules (each one can be added or removed later)"
# set_cfg KEY VALUE: replace or append one line in config.env
set_cfg() {
  python3 - "$1" "$2" <<'PY'
import pathlib, re, sys
k, v = sys.argv[1], sys.argv[2]
p = pathlib.Path("config.env"); t = p.read_text() if p.exists() else ""
if re.search(rf"^{re.escape(k)}=", t, re.M):
    t = re.sub(rf"^{re.escape(k)}=.*$", lambda m: f"{k}={v}", t, flags=re.M)
else:
    t = t.rstrip("\n") + f"\n{k}={v}\n"
p.write_text(t)
PY
}
PREFIX="$(python3 scripts/pm_env.py PM_LABEL_PREFIX)"
HAS_CLAUDE=""; command -v claude >/dev/null && HAS_CLAUDE=1
# want NAME DEFAULT "what it does" "what it needs": 0 when the module should be installed now
want() {
  local name="$1" def="$2" state=""
  [ -f "$HOME/Library/LaunchAgents/$PREFIX.$name.plist" ] && state=" (installed; y updates it)"
  if [ -n "${PM_SETUP_MODULES+x}" ]; then [[ ",$PM_SETUP_MODULES," == *",$name,"* ]]; return; fi
  printf '\n  \033[1m%s\033[0m%s\n  %s\n  Needs: %s\n' "$name" "$state" "$3" "$4"
  [[ "$(ask "  Set up $name? (y/n)" "$def")" =~ ^[Yy] ]]
}
# Reminders (inbox, alerts) are read through EventKit: a venv with pyobjc, its python in REMINDERS_PY
ensure_eventkit() {
  grep -q '^REMINDERS_PY=' config.env && return 0
  echo "  installing pyobjc-framework-EventKit into .venv (for Reminders); macOS will ask for Reminders access: Allow."
  if { [ -x .venv/bin/python ] || python3 -m venv .venv; } && .venv/bin/python -m pip install -q pyobjc-framework-EventKit; then
    set_cfg REMINDERS_PY "$PWD/.venv/bin/python"
  else
    echo "  could not install it (offline?); re-run ./setup.sh later."; return 1
  fi
}
needs_claude() { [ -n "$HAS_CLAUDE" ] || { echo "  skipped: needs the Claude Code CLI (step 5)."; return 1; }; }
if [ -n "${PM_SETUP_DEFAULTS:-}" ] && [ -z "${PM_SETUP_MODULES:-}" ]; then
  echo "skipped (PM_SETUP_DEFAULTS). Re-run ./setup.sh in Terminal to pick modules, or see docs/modules.md."
elif [ ! -t 0 ] && [ -z "${PM_SETUP_MODULES:-}" ]; then
  echo "skipped: no terminal. Re-run ./setup.sh in Terminal, or see docs/modules.md."
else
  echo "Answer y to install. Nothing here is needed for the dashboard itself. Details: docs/modules.md"

  if want dashboard y "Keep the dashboard running (starts at login) and add a 'Personal Manager' app to ~/Applications." "nothing"; then
    ./scripts/install_dashboard.sh || echo "  failed; re-run ./scripts/install_dashboard.sh"
  fi
  if want state y "Refresh the computed part of state.md every hour (priorities, deadlines, open tasks)." "nothing"; then
    ./scripts/install_state.sh || echo "  failed; re-run ./scripts/install_state.sh"
  fi
  if want review n "Draft your weekly review every $(python3 scripts/pm_env.py PM_WEEKLY_REVIEW) (PM_WEEKLY_REVIEW); you answer and apply it on the Review page." "Claude Code"; then
    needs_claude && { ./scripts/install_review.sh || echo "  failed; re-run ./scripts/install_review.sh"; }
  fi
  if want mail-suggest n "Suggest events and tasks from new mail in Mail.app ($(python3 scripts/pm_env.py MAIL_ACCOUNTS)); you accept each one." "Claude Code; Mail.app with those accounts; macOS asks to allow automation of Mail"; then
    needs_claude && { ./scripts/install_mail_suggest.sh || echo "  failed; re-run ./scripts/install_mail_suggest.sh"; }
  fi
  if want inbox n "File what you capture on the phone: the Reminders list 'Manager Inbox' and files saved to iCloud Drive/Manager Inbox." "Claude Code; a Reminders list named 'Manager Inbox'; Reminders access (docs/phone.md)"; then
    needs_claude && ensure_eventkit && { ./scripts/install_inbox.sh || echo "  failed; re-run ./scripts/install_inbox.sh"; }
  fi
  if [ -z "$(python3 scripts/pm_env.py PM_PHONE_LIST)" ] && \
     want alerts n "Important alerts on your phone, as reminders with an alarm in a Reminders list (otherwise Mac only)." "iCloud Reminders on the phone"; then
    ensure_eventkit || true
    set_cfg PM_PHONE_LIST "$(ask '  Reminders list for alerts (created on first alert)' 'Manager Alerts')"
    echo "  set PM_PHONE_LIST in config.env."
  fi
  if want vault n "Use an Obsidian vault: chat memory, project notes kept in step with registry/, gym plan and food log." "an Obsidian vault (folder layout: docs/vault.md)"; then
    V="$(ask '  Vault folder' "$(python3 scripts/pm_env.py VAULT_DIR)")"
    V="${V/#\~/$HOME}"
    if [ -d "$V" ]; then
      set_cfg VAULT_DIR "$V"
      ./scripts/install_vault.sh || echo "  failed; re-run ./scripts/install_vault.sh"
    else
      echo "  $V does not exist: create the vault first, then re-run ./setup.sh."
    fi
  fi
  if want phone n "Ask the dashboard from your iPhone with Siri, through a private Tailscale link." "Claude Code; Tailscale on the Mac and the phone; a Shortcut (docs/phone.md)"; then
    needs_claude && { ./scripts/install_phone.sh && echo "  Next: docs/phone.md (Tailscale and the 'Ask Planner' Shortcut)." || echo "  failed; re-run ./scripts/install_phone.sh"; }
  fi
  if want gym n "Gym tracker: a phone web app for workouts, a plan in your vault, sessions planned after your classes." "a vault note with the plan; your own free Netlify site (docs/gym.md)"; then
    U="$(ask '  Your gym site URL (empty = set it later as GYM_SITE_URL)' "$(python3 scripts/pm_env.py GYM_SITE_URL)")"
    [ -z "$U" ] || set_cfg GYM_SITE_URL "$U"
    ./scripts/install_gym.sh && echo "  Next: docs/gym.md (deploy the app, the token, the plan note)." || echo "  failed; re-run ./scripts/install_gym.sh"
  fi
  echo
  echo "Change this later: re-run ./setup.sh, or ./scripts/install_<module>.sh (add --remove to uninstall)."
fi

say "Done"
echo "Start the dashboard:  python3 dashboard/server.py     then open http://127.0.0.1:8765"
echo "Check everything:     python3 scripts/health.py"
echo "Next: edit CLAUDE.md (your priorities) and registry/ (your projects). Guide: docs/getting-started.md"
