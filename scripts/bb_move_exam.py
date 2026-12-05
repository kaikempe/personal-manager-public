#!/usr/bin/env python3
"""Move an exam or presentation to another class session in BB Tracker, and make the calendar follow.

    python3 scripts/bb_move_exam.py "Computer Programming" "Final Project Presentation" 26          # dry run
    python3 scripts/bb_move_exam.py "Computer Programming" "Final Project Presentation" 26 --write

Why one script: on 2026-11-16 a move was written to BB Tracker's config, data.json and .ics by hand. The dashboard
showed the new date, but Apple Calendar did not: BB Tracker's events reach it through its Outlook calendar, which only
the running app can write (its Outlook sign-in lives in the app). So a move has four steps, all done here:
  1. `exam_overrides` in BB Tracker's config.json (its own "move exam" format, so every later sync keeps it),
  2. data.json re-applied with `bbcore.exams.apply_overrides`,
  3. the .ics feed rebuilt with `bbcore.ics.build_ics`,
  4. BB Tracker's own "Refresh now" pressed, which applies the overrides and publishes to Outlook -> Apple Calendar.
health.py then checks that the calendar shows every moved row at its new time and says so when it does not.

Every exam row of the course whose title starts with TITLE moves, so a split one ("Presentation" and
"Presentation (Continuation)") lands on the same slot. The slot (start, end, room) is read from the class calendars in
data/calendar.json. Backups of the three files are written next to them first (.bak-<time>).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pm_env  # noqa: E402

BB_DIR = pm_env.BB_DATA.parent
CONFIG, ICS = BB_DIR / "config.json", BB_DIR / "bb-tracker-deadlines.ics"
CALENDAR = pm_env.DATA / "data" / "calendar.json"


def bbcore():
    src = pm_env.setting("BB_TRACKER_SRC")
    if not src:
        raise RuntimeError("BB_TRACKER_SRC is not set in config.env (the BB Tracker source folder)")
    sys.path.insert(0, os.path.expanduser(src))
    from bbcore import exams, ics
    return exams, ics


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", str(s or "").lower())).strip()


def rows_to_move(deadlines, course, title):
    c, t = norm(course), norm(title)
    rows = [d for d in deadlines if d.get("source") == "exam" and c in norm(d.get("course"))
            and norm(d.get("title")).startswith(t)]
    if len({d.get("course_id") for d in rows}) > 1:
        raise ValueError(f'"{course}" matches more than one course; name it more exactly')
    return rows


def meetings():
    """(start, end, title, location) of every class event, the shape bbcore.exams.course_slots reads."""
    cals = set(pm_env.CLASS_CALENDARS)
    evs = json.loads(CALENDAR.read_text()).get("events", [])
    return [(e["start"], e.get("end"), e["title"], e.get("location") or "") for e in evs
            if (not cals or e.get("calendar") in cals) and "T" in e["start"]]


def plan(course, title, session):
    """What would change: (course_id, {syllabus session: override}, rows). Raises with a plain reason."""
    exams, _ = bbcore()
    data = json.loads(pm_env.BB_DATA.read_text())
    rows = rows_to_move(data.get("deadlines") or [], course, title)
    if not rows:
        raise ValueError(f'no exam "{title}" in a course named like "{course}" in BB Tracker')
    ov = exams.make_override(exams.course_slots(meetings(), rows[0].get("course") or course), session=session)
    if ov is None:
        raise ValueError(f"session {session} of {rows[0].get('course')} is not in the calendar")
    return rows[0]["course_id"], {str(exams.syllabus_session(r)): dict(ov) for r in rows}, rows


def atomic(path, text):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:   # Path.write_text has no newline= before Python 3.10
        f.write(text)
    os.replace(tmp, path)


def refresh_app():
    """Press "Refresh now" in BB Tracker's menu-bar menu: the app applies the overrides and publishes to Outlook.
    Returns "started" or why not (then the next timed sync does it, within the app's refresh interval)."""
    script = '''tell application "System Events"
  if not (exists process "BB Tracker") then return "BB Tracker is not running"
  tell process "BB Tracker"
    set mi to menu bar item 1 of menu bar 2
    click mi
    delay 0.8
    if (name of every menu item of menu 1 of mi) contains "Refresh now" then
      click menu item "Refresh now" of menu 1 of mi
      return "started"
    end if
    key code 53
    return "no Refresh now item in BB Tracker's menu"
  end tell
end tell'''
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"could not reach BB Tracker ({e})"
    return r.stdout.strip() or f"could not reach BB Tracker ({r.stderr.strip()[:120]})"


def move(course, title, session, write=False):
    """Plan, and with write=True apply, a move. Returns a short message."""
    exams, ics = bbcore()
    cid, new, rows = plan(course, title, session)
    slot = next(iter(new.values()))
    when = datetime.fromisoformat(slot["due"]).strftime("%a %d %b %H:%M")
    what = f'{rows[0]["course"]}: {", ".join(r["title"] for r in rows)} -> session {session}, {when}, {slot.get("location") or "no room"}'
    if not write:
        return "Would move " + what
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for f in (CONFIG, pm_env.BB_DATA, ICS):
        if f.exists():
            shutil.copy2(f, f.with_name(f"{f.name}.bak-{stamp}"))
    cfg = json.loads(CONFIG.read_text())
    cfg.setdefault("exam_overrides", {}).setdefault(cid, {}).update(new)
    atomic(CONFIG, json.dumps(cfg, indent=2, ensure_ascii=False))
    data = json.loads(pm_env.BB_DATA.read_text())
    data["deadlines"] = exams.apply_overrides(data.get("deadlines") or [], cfg["exam_overrides"])
    atomic(pm_env.BB_DATA, json.dumps(data, indent=2, ensure_ascii=False))
    atomic(ICS, ics.build_ics(data["deadlines"]))
    app = refresh_app()
    tail = ("BB Tracker is syncing it to your calendar now." if app == "started"
            else f"Calendar not updated yet: {app}. Open BB Tracker and press Refresh now.")
    return f"Moved {what}. {tail}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("course")
    ap.add_argument("title")
    ap.add_argument("session", type=int)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    try:
        print(move(a.course, a.title, a.session, a.write))
    except (ValueError, RuntimeError, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
