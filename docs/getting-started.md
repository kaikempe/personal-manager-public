# Getting started

From a fresh clone to your first "what should I do now?" in about 15 minutes.

## 1. Look before you install

```
python3 dashboard/server.py --demo      # http://127.0.0.1:8765, fictional data, writes nothing
```

## 2. Run the setup

```
./setup.sh
```

It asks a few questions and is safe to re-run: it keeps what exists.

| step | what happens | where it ends up |
|---|---|---|
| 1 | your private files are copied from `examples/` | `state.md`, `items.json`, `registry/`, `CLAUDE.md` (all gitignored) |
| 2 | name, timezone, calendar source, the one calendar the tools may add events to, mail accounts | `config.env` |
| 3 | your own lines for the chat (e.g. how you travel) | `config/chat_rules.md` |
| 4 | the calendar export, every 15 minutes | `data/calendar.json` |
| 5 | checks for the Claude Code CLI | (needed only for the AI features) |
| 6 | a menu of optional modules: mail, phone inbox, weekly review, vault, Siri, gym | see [modules.md](modules.md) |

Calendar empty afterwards? See "If the calendar stays empty" in the [README](../README.md#if-the-calendar-stays-empty).

## 3. Tell it about your life

| file | what to write | tip |
|---|---|---|
| `CLAUDE.md` | how you want to be helped: your priority rule, calendar rules, style | the planner and the dashboard chat both read it |
| `registry/*.md` | one file per project, course, job or venture, with a `status` | copy `registry/my-project.md`; statuses are listed in `CLAUDE.md` |
| `state.md` | this week: priorities, waiting on, decisions | leave the block between `auto:start` and `auto:end` alone (it is generated) |
| `items.json` | tasks and routines (events go in your calendar instead) | the chat and the inbox fill it for you; its `_doc` explains the fields |
| `ics_feeds.txt` | calendar links, if you chose the ICS source | the file explains where Google and Outlook hide the link |

## 4. Use it

- **Dashboard** (`python3 dashboard/server.py`, or the app if you installed the `dashboard` module):
  Today, This Week, Upcoming, Review (weekly review), Suggestions (from mail), Projects, Gym, Inbox, Notes (vault)
  and System (health of every job). Press ⌘K to ask the chat; every change it suggests is a button you click.
- **Claude Code in this folder** (`claude`): ask "what should I do today?", paste a screenshot or a forwarded mail
  to file it, or say "process inbox". It follows the rules in your `CLAUDE.md`.
- **Check health:** `python3 scripts/health.py` lists every job and data file, with what to fix.

## 5. Add more when you need it

- Optional modules (mail, phone, vault, gym, weekly review): [modules.md](modules.md)
- Your own tools and calendar sources: [connectors.md](connectors.md)
- Every setting with its default: [`scripts/pm_env.py`](../scripts/pm_env.py)

## Uninstall

Every background job has an installer with `--remove` (e.g. `./scripts/install_inbox.sh --remove`).
Your files stay in the folder; delete it when you are done.
