# Build your own connector

Most new tools fit into one of four places. Pick the first one that does what you need.

| you want to… | build | example |
|---|---|---|
| show events from another calendar or system | a **calendar source** (plugin) | events from a CSV file, an API, a booking system |
| let the chat do something for you, after your click | a **chat action** (plugin) | log a reading, book a room, add to a to-do app |
| ask or command it from the phone | a **phone route** or **inbox command** (plugin) | `/reading`, "Book gym Thursday" |
| watch something and warn you | a **check** or an **hourly job** (plugin) | a booking you have not made yet |

Every one of these is a **plugin**: one Python file in `plugins/`. Files whose names start with `_` are templates and
are not loaded. The full interface is in [`plugins/README.md`](../plugins/README.md). Two templates:

- [`plugins/_example.py`](../plugins/_example.py): a chat action, a chat rule and a phone route
- [`plugins/_calendar_example.py`](../plugins/_calendar_example.py): a calendar source

## A calendar source in five minutes

1. `cp plugins/_calendar_example.py plugins/my_calendar.py`
2. Change `read(window_start, window_end)` to fetch your events. Return `(events, calendars)`:

   ```python
   events = [{
       "id": "abc123",                 # stable per event (an occurrence's start is added to it)
       "title": "Team sync",
       "start_ts": 1765098000.0,       # Unix seconds
       "end_ts": 1765099800.0,         # for an all-day event: a time on its last day, not the next midnight
       "all_day": False,
       "calendar": "Work board",       # shown on the dashboard; can be listed in PM_READONLY_CALENDARS
       "source": "My system",          # the account name
       "location": "Room 4",
       "notes": "",
   }]
   calendars = [{"title": "Work board", "account": "My system", "type": "other", "writable": False}]
   ```

3. Name it in the dict at the bottom: `CALENDAR_SOURCES = {"myboard": read}`.
4. Add it to `config.env`: `PM_CALENDAR_SOURCES=eventkit,myboard` (or `ics,myboard`).
5. Check it: `python3 scripts/export_calendar.py --out /tmp/pm-test` and look at `/tmp/pm-test/calendar.json`.

The calendar export runs it every 15 minutes. When `read` raises an exception, that run fails and the last good
`calendar.json` stays in place. `data/export_status.json` and the System page show the error. Sources are read-only:
new events are only ever written to `PM_WRITE_CALENDAR` in Apple Calendar.

A source with a URL and a secret is better kept in `config.env` (read it with `pm_env.get("MY_KEY")`) than in code.
If the system can publish an ICS link, you need no code at all: put it in `ics_feeds.txt`.

## A chat action in ten minutes

1. `cp plugins/_example.py plugins/my_tool.py`
2. Write `run(action)`. The action comes from the model's output, so **check every field** and raise `ValueError` to
   refuse. Return one short line for the toast.
3. Describe it in `ACTIONS` with a `label` (button text) and one `example` line, so the chat knows the exact shape.
4. Tell the chat when to propose it, in `CHAT_RULES`.
5. Restart the dashboard. Ask the chat something that should trigger it: it proposes the action, and nothing runs
   until you click the button.

Set `"voice": True` only for actions that are harmless to run on a spoken "yes". Never for anything that deletes,
pays or sends.

## Phone routes and inbox commands

- `ROUTES = {"/reading": fn}` adds `POST /reading` to the phone endpoint (token required). `fn(cmd, phone)` returns
  the text Siri speaks. See [phone.md](phone.md#ask-with-siri-phone) for the Shortcut.
- `INBOX_LINE` (a regex) and `INBOX(text, created)`: a line in the Reminders list "Manager Inbox" that matches is run
  by your code before any model sees it. Use it for commands queued while the Mac was asleep, and resolve "today" from
  `created`, not from now.

## Checks and hourly jobs

- `CHECKS()` returns rows `(level, name, detail)` with level `ok`, `warn` or `error`. They show in
  `python3 scripts/health.py` and on the System page.
- `HOURLY()` runs once an hour. To tell the user, call `notify.send(text, phone=True, key="unique-key")`: the key
  makes sure the same alert is sent only once.

## Rules for every plugin

- The model only proposes. Your code decides, and the user's click (or a "yes" checked by code) is the consent.
- Write calendar events only through `scripts/cal_write.py`. It writes to `PM_WRITE_CALENDAR` only and refuses
  duplicates.
- A plugin runs with your user's rights. Read any plugin before you install it.
- Add a test in `tests/` for every rule that must not break, and run `python3 -m unittest discover -s tests`.
  Fake every network call and every real booking in tests.

## Contributing a connector

If others could use it (CalDAV, Google Calendar through its API, Todoist, Notion…), open a pull request. Keep the
standard library only (`pyobjc` is the one exception), keep personal values in settings, and see
[CONTRIBUTING.md](../CONTRIBUTING.md).
