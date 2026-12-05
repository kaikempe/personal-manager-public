"""Moving an exam must reach the calendar, not only the dashboard.

On 2026-11-16 a presentation moved to another session was written into BB Tracker's files by hand: the dashboard
showed the new date, Apple Calendar kept the old one (BB Tracker publishes to it only from the running app).
`bb_move_exam` now does every step, and `health.moved_exam_checks` says when the calendar disagrees.

    python3 -m unittest discover -s tests
"""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bb_move_exam  # noqa: E402
import health  # noqa: E402

ROWS = [
    {"source": "exam", "course_id": "c1", "course": "COMPUTER PROGRAMMING 1", "title": "Final Project Presentation"},
    {"source": "exam", "course_id": "c1", "course": "COMPUTER PROGRAMMING 1", "title": "Final Project Presentation (Continuation)"},
    {"source": "exam", "course_id": "c1", "course": "COMPUTER PROGRAMMING 1", "title": "Final Exam"},
    {"source": "assignment", "course_id": "c1", "course": "COMPUTER PROGRAMMING 1", "title": "Final Project Presentation slides"},
    {"source": "exam", "course_id": "c2", "course": "CALCULUS", "title": "Final Project Presentation"},
]


class Rows(unittest.TestCase):
    def test_a_split_presentation_moves_together_and_nothing_else(self):
        got = bb_move_exam.rows_to_move(ROWS, "Computer Programming", "final project presentation")
        self.assertEqual([r["title"] for r in got], ["Final Project Presentation", "Final Project Presentation (Continuation)"])

    def test_a_vague_course_name_is_refused(self):
        with self.assertRaises(ValueError):
            bb_move_exam.rows_to_move(ROWS + [dict(ROWS[0], course_id="c3", course="COMPUTER PROGRAMMING 2")],
                                      "computer programming", "Final Project Presentation")


NOW = datetime(2026, 11, 16, 10, 0).astimezone()
BB = {"deadlines": [{"source": "exam", "moved": True, "course": "CP1", "title": "Final Project Presentation",
                     "due": "2026-11-23T09:00+01:00"}]}


def cal(start):
    return {"events": [{"calendar": "BB Tracker", "title": "Final Project Presentation — CP1", "start": start}]}


class CalendarCheck(unittest.TestCase):
    def run_check(self, calendar, minutes_ago=10):
        with mock.patch.object(health, "read_json", return_value={"exam_overrides": {"c1": {}}}):
            return health.moved_exam_checks(NOW, bb=BB, cal=calendar, cfg_mtime=NOW - timedelta(minutes=minutes_ago))

    def test_ok_when_the_calendar_shows_the_new_time(self):
        self.assertEqual(self.run_check(cal("2026-11-23T09:00+01:00"))[0][0], "ok")

    def test_old_time_is_a_warning_then_an_error(self):
        self.assertEqual(self.run_check(cal("2026-11-18T08:00+01:00"))[0][0], "warn")
        self.assertEqual(self.run_check(cal("2026-11-18T08:00+01:00"), minutes_ago=200)[0][0], "error")

    def test_silent_when_bb_tracker_publishes_nowhere(self):
        self.assertEqual(self.run_check({"events": []}), [])


if __name__ == "__main__":
    unittest.main()
