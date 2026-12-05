# Your phone

There are three ways the phone works with the Mac. Each one works without the others.

| | direction | needs |
|---|---|---|
| [Capture](#capture-from-the-phone-inbox) | phone → Mac, filed later | Reminders or Files (iCloud) |
| [Alerts](#alerts-on-the-phone-alerts) | Mac → phone | Reminders (iCloud) |
| [Ask with Siri](#ask-with-siri-phone) | phone ↔ Mac, live | Tailscale and a Shortcut |

## Capture from the phone (inbox)

Write a note in a Reminders list or save a screenshot, and the Mac files it: tasks go into `items.json`, events into
your writable calendar, facts into `state.md`. When it is not sure, the item waits on the dashboard's Inbox page.

1. In Reminders, create a list named exactly **Manager Inbox** (in your iCloud account, so the phone sees it).
2. Run `./setup.sh` and answer y to `inbox`, or run `./scripts/install_inbox.sh`. The installer links `inbox/` to
   iCloud Drive/Manager Inbox. macOS asks for Reminders access once: allow it.
3. On the phone: add a reminder to "Manager Inbox" ("Dentist Tue 15:00", "Buy a birthday present for Sam"), or
   share a screenshot or PDF to Files > iCloud Drive > Manager Inbox.

It runs every 5 minutes, and at once when a file lands. A handled reminder is ticked off and a handled file moves to
`inbox/done/`. Nothing is deleted. Log: `~/Library/Logs/personal-manager-inbox.log`.

## Alerts on the phone (alerts)

Without this, alerts are macOS notifications only. With it, the things that need you away from the Mac (a
suggestion due soon, an inbox item that needs an answer, a job failing twice) become reminders with an alarm.

1. Set `PM_PHONE_LIST=Manager Alerts` in `config.env` (or answer y to `alerts` in `./setup.sh`). The list is created
   on the first alert.
2. Optional: `PM_QUIET_HOURS=23:00-07:30`. Alerts raised then ring at the end of that window.

Alerts older than 48 hours are ticked off, never deleted. The inbox never reads this list.

## Ask with Siri (phone)

"Hey Siri, Ask Planner" → you speak your question → the dashboard's chat answers aloud. A plain "yes" confirms what
it proposed (adding a task or an event). Deleting stays on the dashboard.

The Mac's endpoint listens only on 127.0.0.1. The phone reaches it through **Tailscale**, a private network between
your own devices. It is never on the open internet.

1. **Mac:** `./scripts/install_phone.sh`. It starts the endpoint (port 8766) and creates a token in `data/phone_token`.
2. **Tailscale:** install it on the Mac (`brew install --cask tailscale` or the App Store) and on the iPhone (App
   Store), and sign in to the same account on both.
3. **Mac:** `tailscale serve --bg 8766`. It prints your address, `https://<mac-name>.<tailnet>.ts.net`.
   Use `serve`, never `funnel`: funnel would put it on the internet.
4. **iPhone, Shortcuts app:** make a new shortcut named **Ask Planner** with three actions:
   1. **Dictate Text**
   2. **Get Contents of URL**: URL `https://<your address>/ask`, Method `POST`, Headers
      `Authorization` = `Bearer <token>` (print it with `./scripts/install_phone.sh --token`), Request Body `JSON`
      with one field `text` = *Dictated Text*
   3. **Speak Text**: *Contents of URL*
5. Say "Hey Siri, Ask Planner".

Why "Ask Planner"? Siri hears "Ask Manager" as the Reminders list "Manager Inbox".
Five wrong tokens lock the endpoint for an hour. Every exchange is logged in `data/phone_log.jsonl`.
A proposal waits 5 minutes for your "yes". When the Mac is asleep or offline the shortcut fails; add the note to
"Manager Inbox" instead and it is filed when the Mac is back.

Plugins can add their own phone routes (e.g. `/book`): see [connectors.md](connectors.md).

## Steps from Apple Health

Steps are sent to your gym site, so this needs the [gym module](gym.md#steps-from-apple-health).
