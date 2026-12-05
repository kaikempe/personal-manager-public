"""Adding an exam the syllabus does not list (bb_add_exam).

Technology With Impact's Final Exam (40%) has no session in the syllabus, so BB Tracker had no row and the calendar no
event. `bb_add_exam` stores it in config's `exam_additions` (which a syllabus refresh never rewrites) and puts the row in
data.json and the .ics. These tests run on temp copies only: they never read or write BB Tracker's real files and never
press anything in the app (`refresh_app` is faked).

    python3 -m unittest discover -s tests
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bb_add_exam  # noqa: E402
import bb_move_exam as bm  # noqa: E402
import pm_env  # noqa: E402

try:
    bm.bbcore()
except Exception:  # BB Tracker source not on this machine
    bm = None

COURSE = {"name": "TECHNOLOGY WITH IMPACT", "course_id": "_175814_1", "enabled": True,
          "exam_sessions": [{"session": 2, "kind": "quiz", "title": "IN-CLASS QUIZ"}],
          "grade_weights": {"Final Exam": 40.0}}
OTHER = {"name": "TECHNOLOGY WITH IMPACT LAB", "course_id": "_9_1", "enabled": True}
CAL = {"events": [{"calendar": "IE", "title": "TECHNOLOGY WITH IMPACT (SES. 13-13) Live in-person BBABCSAI SEP-2026",
                   "start": "2026-11-26T11:30:00+01:00", "end": "2026-11-26T12:50:00+01:00", "location": "T-08.04"}]}


@unittest.skipIf(bm is None, "BB Tracker source not available")
class AddExam(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        self.d = d
        (d / "config.json").write_text(json.dumps({"exam_overrides": {}}))
        (d / "data.json").write_text(json.dumps({"deadlines": [
            {"source": "exam", "course_id": "_175814_1", "course": COURSE["name"], "title": "IN-CLASS QUIZ",
             "due": "2026-10-01T10:00+02:00", "session": 2}]}))
        (d / "courses.json").write_text(json.dumps([COURSE]))
        (d / "calendar.json").write_text(json.dumps(CAL))
        (d / "x.ics").write_text("")
        self.refresh = mock.Mock(return_value="started")
        for p in (
            mock.patch.object(bm, "CONFIG", d / "config.json"), mock.patch.object(bm, "ICS", d / "x.ics"),
            mock.patch.object(bm, "CALENDAR", d / "calendar.json"), mock.patch.object(bm, "refresh_app", self.refresh),
            mock.patch.object(pm_env, "BB_DATA", d / "data.json"), mock.patch.object(pm_env, "CLASS_CALENDARS", []),
            mock.patch.object(bb_add_exam, "COURSES", d / "courses.json"),
        ):
            p.start()
            self.addCleanup(p.stop)

    def files(self):
        return {n: (self.d / n).read_text() for n in ("config.json", "data.json", "x.ics")}

    def test_dry_run_changes_nothing_and_presses_nothing(self):
        before = self.files()
        msg = bb_add_exam.add("technology with impact", "Final Exam", 13)
        self.assertIn("Would add", msg)
        self.assertIn("session 13", msg)
        self.assertIn("T-08.04", msg)
        self.assertEqual(self.files(), before)
        self.assertEqual(sorted(p.name for p in self.d.iterdir()),
                         ["calendar.json", "config.json", "courses.json", "data.json", "x.ics"])
        self.refresh.assert_not_called()

    def test_write_stores_the_addition_adds_the_row_and_the_ics_event(self):
        before = self.files()
        msg = bb_add_exam.add("Technology With Impact", "Final Exam", 13, write=True)
        self.assertIn("syncing", msg)
        self.refresh.assert_called_once()
        cfg = json.loads((self.d / "config.json").read_text())
        [entry] = cfg["exam_additions"]["_175814_1"]
        self.assertEqual((entry["title"], entry["kind"], entry["session"], entry["due"]),
                         ("Final Exam", "final", 13, "2026-11-26T11:30:00+01:00"))
        rows = json.loads((self.d / "data.json").read_text())["deadlines"]
        row = next(r for r in rows if r["title"] == "Final Exam")
        self.assertTrue(row["added"] and row["estimated"])
        self.assertEqual((row["due"], row["location"], row["component_pct"]), (entry["due"], "T-08.04", 40.0))
        self.assertIn("Final Exam", (self.d / "x.ics").read_text())
        for name in before:  # backups of all three files
            self.assertEqual(len(list(self.d.glob(name + ".bak-*"))), 1)

    def test_adding_again_replaces_instead_of_duplicating(self):
        bb_add_exam.add("Technology With Impact", "Final Exam", 13, write=True)
        bb_add_exam.add("Technology With Impact", "final exam", due="2026-12-02T16:00+01:00", write=True)
        cfg = json.loads((self.d / "config.json").read_text())
        self.assertEqual(len(cfg["exam_additions"]["_175814_1"]), 1)
        rows = [r for r in json.loads((self.d / "data.json").read_text())["deadlines"] if r.get("added")]
        self.assertEqual([r["due"] for r in rows], ["2026-12-02T16:00+01:00"])

    def test_refusals(self):
        with self.assertRaises(ValueError):
            bb_add_exam.add("Technology With Impact", "Final Exam", 99)       # not in the calendar
        with self.assertRaises(ValueError):
            bb_add_exam.add("Technology With Impact", "Final Exam")           # nothing to place it by
        with self.assertRaises(ValueError):
            bb_add_exam.add("Basket Weaving", "Final Exam", 13)               # no such course
        (self.d / "courses.json").write_text(json.dumps([COURSE, OTHER]))
        with self.assertRaises(ValueError):
            bb_add_exam.add("Technology With", "Final Exam", 13)              # ambiguous
        self.refresh.assert_not_called()

    def test_kind_is_guessed_from_the_title(self):
        self.assertEqual([bb_add_exam.guess_kind(t) for t in ("Final Exam", "Midterm 2", "Quiz", "Online exam")],
                         ["final", "midterm", "quiz", "exam"])


if __name__ == "__main__":
    unittest.main()
