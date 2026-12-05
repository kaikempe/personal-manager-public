#!/usr/bin/env python3
"""Add an exam BB Tracker does not know about (the syllabus names no session for it), and make the calendar follow.

    python3 scripts/bb_add_exam.py "Technology With Impact" "Final Exam" 13          # dry run
    python3 scripts/bb_add_exam.py "Technology With Impact" "Final Exam" 13 --write
    python3 scripts/bb_add_exam.py "Course" "Title" --due 2026-12-02T16:00+01:00 [--ends ...] --write

Why: a course's exam rows come only from the syllabus's `exam_sessions`, and a syllabus refresh rewrites those. The
Technology With Impact Final Exam (40%) has no session there, so it had no row and no calendar event. The addition is
stored in BB Tracker's config.json as `exam_additions` ({course_id: [entry]}), which no refresh touches, and every sync
turns it into an ordinary exam row (`bbcore.exams.added_rows`), so it reaches data.json, the .ics feed and Outlook ->
Apple Calendar like any other exam. With a SESSION the date follows that class in the timetable (row `estimated`).
Adding again under the same title replaces it (that is how to change it; `exam_overrides` does not apply to added exams).

Same steps and safety as bb_move_exam.py: the slot is read from data/calendar.json; backups of config.json, data.json
and the .ics (.bak-<time>) first; atomic writes; dry run unless --write; then BB Tracker's "Refresh now" is pressed.
The kind is guessed from the title (final / midterm / quiz / exam); --kind overrides it.
"""
import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pm_env  # noqa: E402
import bb_move_exam as bm  # noqa: E402

COURSES = pm_env.BB_DATA.parent / "courses.json"


def guess_kind(title):
    t = bm.norm(title)
    for word, kind in (("final", "final"), ("midterm", "midterm"), ("mid term", "midterm"), ("quiz", "quiz")):
        if word in t:
            return kind
    return "exam"


def find_course(courses, name):
    n = bm.norm(name)
    hits = [c for c in courses if isinstance(c, dict) and c.get("enabled", True) and n in bm.norm(c.get("name"))]
    if len({c.get("course_id") for c in hits}) > 1:
        raise ValueError(f'"{name}" matches more than one course; name it more exactly')
    if not hits:
        raise ValueError(f'no enabled course named like "{name}" in BB Tracker')
    return hits[0]


def plan(course_name, title, session=None, due=None, ends=None, kind=None):
    """(course, entry): the course dict and the `exam_additions` entry. Raises with a plain reason."""
    exams, _ = bm.bbcore()
    course = find_course(json.loads(COURSES.read_text()), course_name)
    slots = exams.course_slots(bm.meetings(), course["name"])
    entry = exams.make_addition(slots, title, kind or guess_kind(title), session=session, due=due, ends=ends)
    if entry is None:
        what = f"session {session} of {course['name']} is not in the calendar" if session is not None \
            else "give a session number, or --due with a UTC offset (e.g. 2026-12-02T16:00+01:00)"
        raise ValueError(what)
    return course, entry


def add(course_name, title, session=None, due=None, ends=None, kind=None, write=False):
    """Plan, and with write=True apply, an addition. Returns a short message."""
    exams, ics = bm.bbcore()
    course, entry = plan(course_name, title, session, due, ends, kind)
    when = datetime.fromisoformat(entry["due"]).strftime("%a %d %b %H:%M")
    what = (f'{course["name"]}: {entry["title"]} ({entry["kind"]}) -> '
            f'{"session %s, " % entry["session"] if "session" in entry else ""}{when}, {entry.get("location") or "no room"}')
    clash = [r["title"] for r in json.loads(bm.pm_env.BB_DATA.read_text()).get("deadlines") or []
             if r.get("source") == "exam" and r.get("course_id") == course["course_id"] and r.get("due") == entry["due"]
             and not r.get("added")]
    note = f" (same slot as the syllabus row {', '.join(clash)}; check it is not a duplicate)" if clash else ""
    if not write:
        return "Would add " + what + note
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for f in (bm.CONFIG, pm_env.BB_DATA, bm.ICS):
        if f.exists():
            shutil.copy2(f, f.with_name(f"{f.name}.bak-{stamp}"))
    cfg = json.loads(bm.CONFIG.read_text())
    mine = cfg.setdefault("exam_additions", {})
    mine[course["course_id"]] = exams.merge_addition(mine.get(course["course_id"]), entry)
    bm.atomic(bm.CONFIG, json.dumps(cfg, indent=2, ensure_ascii=False))
    data = json.loads(pm_env.BB_DATA.read_text())
    key = exams._title_key(entry["title"])
    dates = exams.session_dates(bm.meetings(), course["name"])
    data["deadlines"] = [d for d in data.get("deadlines") or []
                         if not (d.get("added") and d.get("course_id") == course["course_id"]
                                 and exams._title_key(d.get("title")) == key)]
    data["deadlines"] += exams.added_rows(course, dates, [entry])
    bm.atomic(pm_env.BB_DATA, json.dumps(data, indent=2, ensure_ascii=False))
    bm.atomic(bm.ICS, ics.build_ics(data["deadlines"]))
    app = bm.refresh_app()
    tail = ("BB Tracker is syncing it to your calendar now." if app == "started"
            else f"Calendar not updated yet: {app}. Open BB Tracker and press Refresh now.")
    return f"Added {what}{note}. {tail}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("course")
    ap.add_argument("title")
    ap.add_argument("session", type=int, nargs="?")
    ap.add_argument("--due", help="own date instead of a session, ISO with UTC offset")
    ap.add_argument("--ends")
    ap.add_argument("--kind", choices=["final", "midterm", "quiz", "exam", "assessment"])
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    try:
        print(add(a.course, a.title, a.session, a.due, a.ends, a.kind, a.write))
    except (ValueError, RuntimeError, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
