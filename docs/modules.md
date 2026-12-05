# Modules: pick what to connect

The dashboard needs only your calendar. Everything else is a module you turn on when you want it, in the
`./setup.sh` menu or by running its installer yourself. Each installer is safe to re-run (it updates) and takes
`--remove`. `python3 scripts/health.py` and the dashboard's System page show what is on and whether it works.

| module | what you get | needs | turn on | settings |
|---|---|---|---|---|
| **calendar** (core) | your events on every page, every 15 min | Apple Calendar access, or ICS links | `./scripts/install_calendar_export.sh "$PWD/data"` | `PM_CALENDAR_SOURCES`, `PM_WRITE_CALENDAR`, `PM_READONLY_CALENDARS` |
| **dashboard** | the dashboard starts at login, plus a "Personal Manager" app | nothing | `./scripts/install_dashboard.sh` | `PM_PORT` |
| **state** | the computed part of `state.md` refreshed hourly | nothing | `./scripts/install_state.sh` | |
| **chat** | ⌘K on the dashboard: questions about your week, proposals you click | Claude Code CLI, logged in | nothing to install | `config/chat_rules.md` |
| **review** | a weekly review draft (`PM_WEEKLY_REVIEW`, default Sun 18:00), answered and applied on the Review page | Claude Code | `./scripts/install_review.sh` | `PM_WEEKLY_REVIEW`, `PM_SENSITIVE_EXTRA` |
| **mail-suggest** | events and tasks found in new mail, on the Suggestions page | Claude Code; Mail.app; macOS automation of Mail | `./scripts/install_mail_suggest.sh` | `MAIL_ACCOUNTS`, `scripts/mail_filter.json` |
| **inbox** | notes and screenshots from your phone filed for you | Claude Code; a Reminders list "Manager Inbox"; pyobjc (`REMINDERS_PY`, setup installs it) | `./scripts/install_inbox.sh` | [phone.md](phone.md#capture-from-the-phone-inbox) |
| **alerts** | important alerts as reminders with an alarm on your phone | iCloud Reminders; pyobjc (`REMINDERS_PY`, setup installs it) | set `PM_PHONE_LIST` in `config.env` | `PM_PHONE_LIST`, `PM_QUIET_HOURS` |
| **phone** | ask the dashboard with Siri | Claude Code; Tailscale; a Shortcut | `./scripts/install_phone.sh` | [phone.md](phone.md#ask-with-siri-phone) |
| **vault** | an Obsidian vault as memory: chat facts, project notes in step with `registry/`, a daily snapshot | an Obsidian vault | `./scripts/install_vault.sh` | `VAULT_DIR`, [vault.md](vault.md) |
| **gym** | a phone web app for workouts, a plan in your vault, sessions planned after your classes, food and steps | the vault; a free Netlify site | `./scripts/install_gym.sh` | [gym.md](gym.md) |
| **BB Tracker** | Blackboard deadlines and exams in your priorities | the separate [BB Tracker](https://github.com/kaikempe/bb-tracker) macOS app; only for schools on Blackboard Learn | set `BB_TRACKER_DATA` to its `data.json` | `BB_TRACKER_DATA`, `PM_BB_CALENDAR` |
| **plugins** | your own chat actions, phone routes, checks and calendar sources | Python | drop a file in `plugins/` | [connectors.md](connectors.md) |

## What each module may touch

- **Reads:** calendar, reminders in "Manager Inbox", mail headers of the listed accounts (and full text of the mails the
  model picks), your vault folders, BB Tracker's `data.json`.
- **Writes:** `items.json`, `state.md`, `data/`, new events in `PM_WRITE_CALENDAR` only, vault notes (only what
  [vault.md](vault.md) lists), the gym site you own.
- **Never:** deletes or moves an event without your click (one exception: the gym module keeps its own
  "Gym · Day N" events on the plan; `PM_GYM_AUTOSYNC=0` turns that off), writes to a read-only feed, sends mail.
- **Sent to Anthropic:** only by the modules that need Claude Code, under your own account. The README's Privacy
  table lists what each one sends.

## Turning a module off

```
./scripts/install_<module>.sh --remove      # e.g. install_mail_suggest.sh --remove
```

Alerts: delete the `PM_PHONE_LIST` line. BB Tracker: delete `BB_TRACKER_DATA`. A plugin: rename it to start with `_`.
