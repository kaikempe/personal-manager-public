# Gym module

A phone web app for logging workouts, a training plan in your vault, gym sessions in your calendar right after your
last class, and food and steps next to the training. Every part is optional except the app and the plan.

```
phone app (your Netlify site)  ──workouts──▶  Mac (every 15 min)  ──plan, history, reviews──▶  phone app
                                                  │
                     vault: plan note, food log ──┘──▶ dashboard Gym page
```

## 1. The plan note

One note in your vault (`PM_GYM_NOTE`, default `05 Areas/Gym.md`). One `## Day N: title` heading per training day,
each followed by a table with exactly these three columns:

```markdown
## Day 1: Push

| Exercise | Sets x Reps | Weight |
|---|---|---|
| Bench Press | 4 x 6–8 | 60 kg |
| Lateral Raises | 3 x 12–15 | 8 kg |

## Day 2: Pull
...
```

Any text outside those tables is yours and is ignored. If the note stops matching this shape, the last good plan is
kept and the problem is printed. The tools change the note in one case only: you accept a "+1 step" weight proposal
from a review, and then only that weight cell, and only if it still shows the old weight.

## 2. Your gym site (Netlify, free)

The app is static, plus two small functions that pass data between the phone and the Mac. Both need a token, so only
your devices can read your history.

```
npm install -g netlify-cli && netlify login
./scripts/install_gym.sh                         # creates data/gym_token and the iCloud folder "Manager Gym"
cd app && npm install --prefix gym-functions
netlify sites:create --name <your-site-name>     # gives https://<your-site-name>.netlify.app
netlify env:set GYM_TOKEN "$(../scripts/install_gym.sh --token)"
netlify env:set GYM_TZ Europe/Berlin             # your timezone: steps are dated with it
netlify deploy --prod --dir gym --functions gym-functions
```

Then set `GYM_SITE_URL=https://<your-site-name>.netlify.app` in `config.env`. Redeploy after changing anything in
`app/gym`, and raise `CACHE` in `app/gym/sw.js` each time so the installed app picks it up.

## 3. The phone

1. Open your site in Safari > Share > **Add to Home Screen**.
2. In the app: Home > **Turn on upload**, paste the token (`./scripts/install_gym.sh --token`).
3. Log a workout and save it. Within 15 minutes the Mac picks it up (`data/gym_log.jsonl`), reviews it, and the
   review shows on the app's Home and the dashboard's Gym page.

No Netlify? The app can also save each workout to iCloud Drive through a Shortcut: see
[`app/gym/SHORTCUT.md`](../app/gym/SHORTCUT.md).

## 4. Gym days after class (optional)

To get "Gym · Day N" events in your writable calendar, 10 minutes after your last in-person class:

1. Set `PM_CLASS_CALENDARS` (the calendars whose events are classes) and, if needed, `PM_CLASS_TITLE` (a regex a
   class title matches) and `PM_CLASS_SKIP` (online sessions that do not count).
2. Add the routine to `items.json`. The days are weekdays in training order, Monday to Friday; the last one keeps its
   day, the others move to the next class day when theirs has no class:

```json
{"id": "gym-weekly", "type": "recurring", "title": "Gym", "status": "open",
 "recurrence": {"days": ["Mon", "Tue", "Thu", "Fri"], "duration_h": [1.5, 1.5]},
 "details": {"split": {"Mon": "Day 1 push", "Tue": "Day 2 pull", "Thu": "Day 3 arms", "Fri": "Day 4 legs"}}}
```

3. Preview with `python3 scripts/add_gym.py`, create with `python3 scripts/add_gym.py --write`. After that the gym job
   keeps those events on the plan by itself (`PM_GYM_AUTOSYNC=1`). It moves only events it created, and never deletes.
   An all-day event titled "Online day" (`PM_OFF_CAMPUS`) means no class that day, so no gym.

The full rules are in the docstring of [`scripts/add_gym.py`](../scripts/add_gym.py).

## 5. Food log (optional)

A vault note (`PM_FOOD_NOTE`, default `05 Areas/Food/Food log.md`) that you or an assistant with access to the folder
keep. The app's Food tab and the dashboard show it read-only. Totals are summed from the rows.

```markdown
| Target | Value |
|---|---|
| Protein | 160 g |
| Calories | 2800 kcal |

### 2026-12-05
| Meal | Food | Amount | kcal | Protein g | Note |
|---|---|---|---|---|---|
| Breakfast | Oats with milk | 80 g + 300 ml | 480 | 22 | |
```

`PM_ASSISTANT_NAME` is the name the app shows for whoever keeps the log (e.g. `Gemini`).

## Steps from Apple Health

An iPhone Shortcut sends the day's steps to your site, and the Mac files them in `data/health.json`.

1. Shortcuts > Automation > **+** > Time of Day (e.g. 22:00, Daily, Run Immediately).
2. **Find Health Samples** where Type is Steps and Start Date is Today.
3. **Calculate Statistics**: Sum of the Health Samples.
4. **Get Contents of URL**: `https://<your site>/api/session`, Method `POST`, Header `Authorization` =
   `Bearer <token>`, Request Body `JSON`: `kind` = `health`, `steps` = *Statistics* (Number).

To send past days once, add a `date` field (`YYYY-MM-DD`). A later sample for the same day replaces the earlier one.
Calories burned are estimated from steps, gym time and your body (`PM_BODYWEIGHT`, `PM_HEIGHT_CM`, `PM_AGE`,
`PM_SEX`), not read from Health.

## Strength compared with other lifters (optional)

The body map can compare your estimated one-rep max with strength standards for your bodyweight. The standards
table is third-party data and is not in this repository. To use it, add `scripts/gym_standards.json` in this shape:

```json
{"sex": "male",
 "standards": {"bench-press": {"unit": "kg", "per": "barbell",
                               "rows": {"70": [47, 66, 89, 116, 145], "80": [56, 76, 101, 130, 161]}}}}
```

Each row is a bodyweight in kg with the 1RM thresholds for Beginner, Novice, Intermediate, Advanced and Elite. The
keys are the `std` slugs in `scripts/gym_muscles.json`. Without the file the body map shows weekly sets per muscle.

## What runs, and where

| | |
|---|---|
| job | `./scripts/install_gym.sh` (every 15 min, at once when a file lands, and when the food note changes) |
| log | `~/Library/Logs/personal-manager-gym.log` |
| data | `data/gym_log.jsonl` (every set), `data/gym_review.json`, `data/gym_proposals.json`, `data/health.json` |
| reviews | `scripts/gym_review.py`: after each session, and a weekly recap on Monday morning (uses Claude Code; `--no-llm` for numbers only) |
| new exercise names | tagged with muscles by `scripts/gym_classify.py` (Claude Code), written to `scripts/gym_muscles.json` with `"auto"` |
| export | `python3 scripts/gym_export.py` (text to paste into an AI chat) or `--csv` |
