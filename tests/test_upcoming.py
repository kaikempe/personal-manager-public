"""The Upcoming page's two rules: a deadline whose date is unclear is never shown on a day, and a task's `start` is
never a deadline.

    python3 -m unittest discover -s tests

Standard library only. No network, no Calendar, no Reminders.
"""
import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

os.environ["PM_NO_NOTIFY"] = "1"   # a test must never notify the real user

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "dashboard"))

import server  # noqa: E402
import state_refresh  # noqa: E402

ZONE = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 11, 10, 10, 0, tzinfo=ZONE)
QUIZ = {"course": "CALCULUS FOR COMPUTER SCIENCE", "source": "exam", "kind": "quiz", "title": "Quiz", "done": False,
        "status": "open", "due": "2026-11-09T09:00+01:00", "ends": "2026-11-09T10:20+01:00",
        "timetable_due": "2026-11-10T09:00+01:00", "timetable_ends": "2026-11-10T10:20+01:00",
        "date_source": "announcement", "date_from": {"title": "Quiz 2 and Problem Set 4", "created": "2026-11-09T10:15:39.504Z"}}


def event(title, start, calendar="Private", end=None):
    return {"title": title, "start": start, "end": end or start, "calendar": calendar, "all_day": False}


class UnclearDates(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(server, "TZ", ZONE)
        p.start()
        self.addCleanup(p.stop)

    def rows(self, events=(), now=NOW, rows=None):
        return server.open_deadlines(rows or [QUIZ], now, events, "Private")

    def test_the_users_own_calendar_settles_it(self):
        ev = [event("Calculus quiz", "2026-11-16T12:00+01:00", end="2026-11-16T13:20+01:00")]
        [row] = self.rows(ev)
        self.assertIsNone(row["unclear"])
        self.assertEqual((row["due"][:16], row["ends"][:16]), ("2026-11-16T12:00", "2026-11-16T13:20"))
        self.assertEqual(row["flag"], 'date from your calendar: "Calculus quiz"')

    def test_only_a_fitting_event_in_the_writable_calendar_counts(self):
        for ev in ([event("Calculus quiz", "2026-11-16T12:00+01:00", calendar="School")],      # not the writable calendar
                   [event("Calculus lecture", "2026-11-16T12:00+01:00")],                        # not the kind of exam
                   [event("Algebra quiz", "2026-11-16T12:00+01:00")],                            # not the course
                   [event("Calculus quiz", "2026-11-08T12:00+01:00")],                           # before the announcement
                   [event("Calculus quiz", "2026-12-20T12:00+01:00")],                           # long after it
                   [event("Calculus quiz", "2026-11-16T12:00+01:00"), event("Quiz calculus", "2026-11-17T12:00+01:00")]):  # two fit
            with self.subTest(ev=ev):
                [row] = self.rows(ev)
                self.assertTrue(row["unclear"])

    def test_an_unsettled_row_has_no_day_but_stays_for_two_weeks(self):
        [row] = self.rows()
        self.assertEqual(row["unclear"]["timetable"][:16], "2026-11-10T09:00")
        later = datetime(2026, 11, 20, 12, 0, tzinfo=ZONE)          # the timetable slot is long past
        self.assertEqual(len(self.rows(now=later)), 1)
        self.assertEqual(self.rows(now=datetime(2026, 11, 24, 12, 0, tzinfo=ZONE)), [])

    def test_a_plausible_announcement_date_still_says_it_moved(self):
        moved = {**QUIZ, "due": "2026-11-16T12:00+01:00", "ends": "2026-11-16T13:20+01:00"}
        [row] = self.rows(rows=[moved])
        self.assertIsNone(row["unclear"])
        self.assertTrue(row["flag"].startswith("moved by announcement"))
        self.assertIn("was Tue 10 Nov 09:00", row["flag"])

    def test_overview_keeps_unclear_rows_out_of_every_dated_list(self):
        with mock.patch.object(server, "calendar_events", return_value=({}, [])), \
             mock.patch.object(server, "read_json", side_effect=lambda p, d=None: {"deadlines": [QUIZ]} if p == server.BB_DATA else d), \
             mock.patch.object(server, "load_items", return_value={"items": []}), \
             mock.patch.object(server, "registry", return_value=[]), mock.patch.object(server, "health_rows", return_value=[]), \
             mock.patch.object(server, "datetime", wraps=datetime) as dt:
            dt.now.return_value = NOW
            o = server.overview()
        self.assertEqual(o["bb"]["deadlines"], [])
        self.assertEqual(len(o["bb"]["unclear"]), 1)

    def test_state_block_and_alert(self):
        o = {"now": NOW.isoformat(), "calendar": {}, "items": [], "proposals": [], "health": [],
             "bb": {"deadlines": [], "unclear": self.rows()}}
        text = state_refresh.build(o)
        self.assertIn("DATE UNCLEAR", text)
        self.assertNotIn("Today:", text)
        self.assertIn("Nothing graded or due", text)
        sent = []
        state_refresh.alerts(o, datetime(2026, 11, 10, 10, 0), send=lambda t, phone=False, key=None: sent.append((key, t)))
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][1], "Calculus for Computer Science quiz: the date is unclear (timetable says Tue 10 Nov 09:00, "
                                     "an announcement changed it). Read the announcement.")

    def test_a_settled_row_sends_no_alert(self):
        ev = [event("Calculus quiz", "2026-11-16T12:00+01:00")]
        o = {"now": NOW.isoformat(), "items": [], "proposals": [], "health": [],
             "bb": {"deadlines": self.rows(ev), "unclear": []}}
        sent = []
        state_refresh.alerts(o, datetime(2026, 11, 10, 10, 0), send=lambda t, phone=False, key=None: sent.append(t))
        self.assertEqual(sent, [])


class StartAfterTasks(unittest.TestCase):
    TASK = {"type": "task", "title": "Start prep", "status": "open", "start": "2026-11-07", "created": "2026-10-25"}

    def test_start_is_never_a_deadline(self):
        self.assertEqual(server.task_when(self.TASK, "2026-11-10"),
                         {"kind": "open", "date": None, "hint": "can start since 7 Nov"})
        self.assertEqual(server.task_when(self.TASK, "2026-11-07")["hint"], "can start today")
        self.assertEqual(server.task_when(self.TASK, "2026-11-05"),
                         {"kind": "later", "date": "2026-11-07", "hint": "from 7 Nov"})

    def test_due_keeps_its_meaning(self):
        self.assertEqual(server.task_when({**self.TASK, "due": "2026-11-08"}, "2026-11-10")["kind"], "due")
        self.assertEqual(server.task_when({"type": "task", "title": "x"}, "2026-11-10")["kind"], "none")

    def test_state_block_never_calls_it_a_deadline(self):
        o = {"now": NOW.isoformat(), "calendar": {}, "proposals": [], "bb": {"deadlines": []},
             "items": [{**self.TASK, "when": server.task_when(self.TASK, "2026-11-10")}]}
        text = state_refresh.build(o)
        self.assertIn("- Start prep | can start since 7 Nov", text)
        self.assertNotIn("due 2026-11-07", text)

    def test_a_task_that_cannot_start_yet_is_not_called_undated(self):
        self.assertIsNone(state_refresh.undated_days({**self.TASK, "start": "2026-11-20"}, NOW.date()))
        self.assertEqual(state_refresh.undated_days(self.TASK, NOW.date()), 16)


if __name__ == "__main__":
    unittest.main()


class ExamInClass(unittest.TestCase):
    """The overlap rule lives in dashboard/index.html (`examInClass`); it is run here in node, with the real function text."""

    def run_rule(self, ev, cls):
        import json
        import re
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node not installed")
        html = (ROOT / "dashboard/index.html").read_text()
        fn = re.search(r"function examInClass\(ev, cls\) \{.*?\n\}\n", html, re.S).group(0)
        js = ("const D = {write_calendar: 'Private', course_filler: %s};\nconst hm = t => +t.slice(0, 2) * 60 + +t.slice(3, 5);\n%s"
              "console.log(JSON.stringify(examInClass(%s, %s)));") % (json.dumps(sorted(server.COURSE_FILLER)), fn, json.dumps(ev), json.dumps(cls))
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)

    CLASS = {"cat": "class", "kind": "calendar", "cal": "School", "t": "12:00", "te": "13:20", "base": "CALCULUS FOR COMPUTER SCIENCE", "title": "x"}
    QUIZ = {"cat": "meeting", "kind": "calendar", "cal": "Private", "t": "12:00", "te": "13:20", "full": "Calculus quiz", "title": "Calculus quiz"}

    def test_an_exam_in_its_own_class_is_no_overlap(self):
        self.assertTrue(self.run_rule(self.QUIZ, self.CLASS))
        self.assertTrue(self.run_rule({**self.QUIZ, "t": "12:10", "te": "13:00"}, self.CLASS))

    def test_everything_else_still_clashes(self):
        for ev, cls in ((self.QUIZ, {**self.CLASS, "base": "ALGEBRA I"}),                    # another course's class
                        ({**self.QUIZ, "full": "Flight LH1804"}, self.CLASS),                  # a flight
                        ({**self.QUIZ, "full": "Gym - Day 2"}, self.CLASS),                    # a gym session
                        ({**self.QUIZ, "cal": "School"}, self.CLASS),                          # not the writable calendar
                        ({**self.QUIZ, "t": "13:00", "te": "14:00"}, self.CLASS),              # sticks out of the slot
                        ({**self.QUIZ, "full": "Computer meetup"}, self.CLASS)):               # only a filler word
            with self.subTest(ev=ev["full"], cls=cls["base"]):
                self.assertFalse(self.run_rule(ev, cls))


class DuplicateRows(unittest.TestCase):
    def test_the_same_tracker_row_twice_is_one_row(self):
        row = {"course": "C", "source": "exam", "kind": "assessment", "title": "Presentations", "done": False, "status": "open",
               "due": "2026-11-30T10:30+01:00", "ends": "2026-11-30T13:20+01:00"}
        self.assertEqual(len(server.open_deadlines([row, dict(row)], NOW, (), "Private")), 1)
        self.assertEqual(len(server.open_deadlines([row, {**row, "due": "2026-11-30T14:00+01:00"}], NOW, (), "Private")), 2)


class OneRowPerClassSlot(unittest.TestCase):
    """On 2026-11-16 the week showed the Calculus class, the user's "Calculus quiz" and BB's "Quiz" as three blocks in one
    slot, and the quiz and BB's row counted as an overlap. `collect()` (with `inClassMerge`) is run here in node, with the
    real function text: everything of the course inside its class slot is one row, graded if BB has an item."""

    def collect(self, events, deadlines):
        import json
        import re
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node not installed")
        html = (ROOT / "dashboard/index.html").read_text()
        grab = lambda pat: re.search(pat, html, re.S | re.M).group(0)
        parts = [grab(r"^const dateOf.*?^const dowOf[^\n]*\n"), grab(r"^const nice = [^\n]*\n"), grab(r"^const dur = [^\n]*\n"),
                 grab(r"^const baseTitle[^\n]*\n"), grab(r"^function examInClass\(ev, cls\) \{.*?\n\}\n"),
                 grab(r"^function inClassMerge\(rows\) \{.*?\n\}\n"), grab(r"^function collect\(from, to\) \{.*?\n\}\n")]
        d = {"calendar": {"events": events}, "bb": {"deadlines": deadlines}, "items": [], "write_calendar": "Private",
             "course_filler": sorted(server.COURSE_FILLER), "owner": ""}
        js = "const D = %s;\nconst DAYS = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];\n%s" % (json.dumps(d), "".join(parts)) + \
             "console.log(JSON.stringify(collect('2026-11-16', '2026-11-17')));"
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)

    CLASS = {"calendar": "Calendar", "title": "CALCULUS FOR COMPUTER SCIENCE (Ses. 24-24)", "start": "2026-11-16T12:00+01:00",
             "end": "2026-11-16T13:20+01:00", "location": "T-06.04"}
    OWN = {"calendar": "Private", "title": "Calculus quiz", "start": "2026-11-16T12:00+01:00", "end": "2026-11-16T13:20+01:00"}
    BB = {"course": "CALCULUS FOR COMPUTER SCIENCE", "title": "Quiz", "due": "2026-11-16T12:00+01:00", "ends": "2026-11-16T13:20+01:00",
          "location": "T-06.04", "from_calendar": None}

    def test_class_own_event_and_bb_item_are_one_graded_row(self):
        rows = self.collect([self.CLASS, self.OWN], [self.BB])
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r["title"], r["cat"], r["t"], r["te"], r["loc"]), ("Calculus quiz", "deadline", "12:00", "13:20", "T-06.04"))
        self.assertIn("Session 24", r["sub"])
        self.assertFalse(r.get("clash"))

    def test_two_bb_items_in_one_class_are_one_row_without_overlap(self):
        cont = {**self.BB, "title": "Quiz (Continuation)"}
        rows = self.collect([self.CLASS], [self.BB, cont])
        self.assertEqual([(r["title"], bool(r.get("clash"))) for r in rows], [("Calculus for Computer Science: Quiz", False)])

    def test_own_event_alone_takes_the_class_slot_but_is_not_graded(self):
        rows = self.collect([self.CLASS, {**self.OWN, "title": "Calculus presentation"}], [])
        self.assertEqual([(r["title"], r["cat"]) for r in rows], [("Calculus presentation", "meeting")])

    def test_other_courses_and_events_outside_the_slot_stay_separate(self):
        rows = self.collect([self.CLASS, {**self.OWN, "title": "Country presentation"},
                             {**self.OWN, "title": "Calculus review", "start": "2026-11-16T13:00+01:00", "end": "2026-11-16T14:00+01:00"}],
                            [{**self.BB, "course": "MACROECONOMICS"}])
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r.get("clash") for r in rows))
