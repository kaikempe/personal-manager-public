"""The weekly review job: when it drafts, what the model never sees, and that only Apply writes state.md.

    python3 -m unittest tests.test_weekly_review

Standard library only. No model, no notification: every file goes to a temporary folder and the model is a stub.
"""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ["PM_NO_NOTIFY"] = "1"

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import weekly_review as wr  # noqa: E402

STATE = """# State

Last reviewed: 2026-11-13 (Fri, updated by hand). Dates the manual sections below.

<!-- auto:start -->
Auto-updated: 2026-11-30 19:00
## Deadlines (next 14 days, from BB Tracker)
- 2026-12-02 09:30 | Cloud: Presentation
<!-- auto:end -->

## Study plan
- Quiz on Mon 16 Nov.

## Waiting on
- The advisor: reply about the meeting (2026-11-13).
- A secret-word line that must stay private.
"""

SUNDAY_EVENING = datetime(2026, 11, 29, 18, 30)   # a Sunday


class Base(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        (d / "data").mkdir()
        (d / "state.md").write_text(STATE)
        for name, val in (("STATE_MD", d / "state.md"), ("DOC", d / "data/weekly_review.json"),
                          ("LOG", d / "data/weekly_review_log.jsonl"), ("LOCK", d / "data/.weekly_review.lock"),
                          ("SAVES", d / "data/chat_saves.jsonl"), ("DATA", d)):
            p = mock.patch.object(wr, name, val)
            p.start()
            self.addCleanup(p.stop)
        env = mock.patch.dict(os.environ, {"PM_SENSITIVE_EXTRA": "secret-word", "PM_WEEKLY_REVIEW": "Sun 18:00"})
        env.start()
        self.addCleanup(env.stop)
        self.sent, self.prompts = [], []

    def send(self, text, **kw):
        self.sent.append((text, kw.get("key")))

    def model(self, reply):
        def ask(prompt, system):
            self.prompts.append(prompt)
            return reply(prompt) if callable(reply) else reply
        return ask

    def make_draft(self, reply=None):
        reply = reply or {"manual_md": "## Study plan\n- Nothing written for this week.\n\n## Waiting on\n"
                                       "- The advisor: reply about the meeting (2026-11-13).\n[[keep:1]]\n",
                          "changes": ["Dropped: quiz note (was Mon 16 Nov)"],
                          "questions": ["Anything not in the calendar this week?", "Did the advisor reply?"]}
        return wr.draft(SUNDAY_EVENING, ask=self.model(reply), report=lambda: [], send=self.send)


class Schedule(Base):
    def test_last_slot_is_the_latest_sunday_evening(self):
        self.assertEqual(wr.last_slot(datetime(2026, 12, 2, 10, 0)), datetime(2026, 11, 29, 18, 0))
        self.assertEqual(wr.last_slot(datetime(2026, 11, 29, 17, 59)), datetime(2026, 11, 22, 18, 0))
        self.assertEqual(wr.last_slot(datetime(2026, 11, 29, 18, 0)), datetime(2026, 11, 29, 18, 0))

    def test_due_once_per_week_and_not_after_a_review_by_hand(self):
        self.assertTrue(wr.due(SUNDAY_EVENING, {}, STATE))
        self.assertFalse(wr.due(SUNDAY_EVENING, {"week_of": "2026-11-29", "status": "draft"}, STATE))
        self.assertFalse(wr.due(SUNDAY_EVENING, {}, STATE.replace("2026-11-13", "2026-11-29")))
        # last week's applied draft does not block this week's
        self.assertTrue(wr.due(SUNDAY_EVENING, {"week_of": "2026-11-22", "status": "applied"}, STATE))

    def test_a_failed_run_is_retried_an_hour_later_not_at_once(self):
        doc = {"attempt_week": "2026-11-29", "attempted_at": "2026-11-29T18:10:00", "error": "usage limit"}
        self.assertFalse(wr.due(SUNDAY_EVENING, doc, STATE))
        self.assertTrue(wr.due(SUNDAY_EVENING + timedelta(hours=1), doc, STATE))

    def test_a_failed_attempt_does_not_count_as_this_weeks_draft(self):
        def boom(prompt, system):
            raise RuntimeError("You've hit your usage limit")
        doc = wr.draft(SUNDAY_EVENING, ask=boom, report=lambda: [], send=self.send)
        self.assertIn("usage limit", doc["error"])
        self.assertNotEqual(doc.get("status"), "draft")
        self.assertTrue(wr.due(SUNDAY_EVENING + timedelta(hours=1), wr.load(), STATE))
        self.assertEqual(self.sent, [])


class Draft(Base):
    def test_private_lines_never_reach_the_model_and_come_back(self):
        doc = self.make_draft()
        self.assertNotIn("secret-word", self.prompts[0])
        self.assertIn("[[keep:1]]", self.prompts[0])
        self.assertIn("A secret-word line that must stay private.", doc["manual_md"])
        self.assertNotIn("[[keep:", doc["manual_md"])

    def test_a_private_line_the_model_dropped_is_kept(self):
        doc = self.make_draft({"manual_md": "## Study plan\n- x\n", "changes": [], "questions": []})
        self.assertIn("A secret-word line that must stay private.", doc["manual_md"])

    def test_draft_alerts_once_and_saves_questions(self):
        doc = self.make_draft()
        self.assertEqual(doc["status"], "draft")
        self.assertEqual([q["id"] for q in doc["questions"]], ["q1", "q2"])
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][1], "weekly-review:2026-11-29")

    def test_model_output_cannot_carry_the_auto_markers(self):
        md = wr.clean_manual("Intro\n<!-- auto:end -->\nLast reviewed: 2099-01-01\n## Study plan\n- a\n")
        self.assertTrue(md.startswith("## Study plan"))
        self.assertNotIn("auto:end", md)
        self.assertNotIn("Last reviewed", md)
        with self.assertRaises(RuntimeError):
            wr.clean_manual("no headings at all")

    def test_state_md_is_not_touched_by_drafting(self):
        self.make_draft()
        self.assertEqual(wr.STATE_MD.read_text(), STATE)


class Apply(Base):
    def test_apply_writes_only_the_manual_part_and_dates_it(self):
        self.make_draft()
        wr.apply(None, now=datetime(2026, 11, 30, 9, 0))
        text = wr.STATE_MD.read_text()
        self.assertIn("Last reviewed: 2026-11-30 (weekly review of 2026-11-29, applied on the dashboard). Dates the manual", text)
        self.assertIn("- 2026-12-02 09:30 | Cloud: Presentation", text)   # auto block untouched
        self.assertIn("Nothing written for this week.", text)
        self.assertNotIn("Quiz on Mon 16 Nov", text)
        self.assertEqual(text.count("<!-- auto:end -->"), 1)
        log = json.loads(wr.LOG.read_text().splitlines()[0])
        self.assertIn("Quiz on Mon 16 Nov", log["old_manual"])
        self.assertEqual(wr.load()["status"], "applied")
        self.assertFalse(wr.due(datetime(2026, 11, 30, 10, 0), wr.load(), text))

    def test_apply_uses_the_users_edited_text(self):
        self.make_draft()
        wr.apply("## Study plan\n- Edited by hand.\n", now=datetime(2026, 11, 30, 9, 0))
        self.assertIn("- Edited by hand.", wr.STATE_MD.read_text())

    def test_apply_refuses_when_state_md_changed_after_the_draft(self):
        self.make_draft()
        wr.STATE_MD.write_text(STATE + "- Filed by the inbox meanwhile.\n")
        with self.assertRaises(ValueError):
            wr.apply(None)
        self.assertIn("Filed by the inbox meanwhile.", wr.STATE_MD.read_text())

    def test_an_auto_block_refresh_does_not_block_apply(self):
        self.make_draft()
        wr.STATE_MD.write_text(STATE.replace("Auto-updated: 2026-11-30 19:00", "Auto-updated: 2026-11-30 20:00"))
        wr.apply(None)
        self.assertEqual(wr.load()["status"], "applied")

    def test_no_apply_without_a_draft(self):
        with self.assertRaises(ValueError):
            wr.apply("## Study plan\n- x\n")


class Answers(Base):
    def test_fold_works_answers_in_and_moves_them(self):
        self.make_draft()
        wr.set_answers({"q2": "Yes, meeting on Thursday", "q1": ""})
        doc = wr.fold(datetime(2026, 11, 30, 9, 0), ask=self.model(lambda p: {
            "manual_md": "## Study plan\n- x\n\n## Waiting on\n- Nothing.\n[[keep:1]]\n", "changes": ["Advisor replied"]}))
        self.assertIn("Yes, meeting on Thursday", self.prompts[-1])
        self.assertNotIn("secret-word", self.prompts[-1])
        self.assertEqual([q["id"] for q in doc["questions"]], ["q1"])
        self.assertEqual(doc["answered"][0]["answer"], "Yes, meeting on Thursday")
        self.assertIn("A secret-word line that must stay private.", doc["manual_md"])

    def test_a_new_draft_keeps_unapplied_answers(self):
        self.make_draft()
        wr.set_answers({"q2": "She replied"})
        self.prompts.clear()
        self.make_draft()
        self.assertEqual(len(self.prompts), 2)   # the draft, then the answers worked in
        self.assertIn("She replied", self.prompts[1])


class Reminder(unittest.TestCase):
    def test_one_reminder_after_48_hours(self):
        sys.path.insert(0, str(ROOT / "dashboard"))
        import state_refresh
        sent = []
        doc = {"status": "draft", "created": "2026-11-29T18:30:00", "week_of": "2026-11-29", "questions": [{}, {}]}
        with mock.patch.object(state_refresh.server, "read_json", return_value=doc):
            self.assertFalse(state_refresh.review_reminder(datetime(2026, 11, 30, 18, 0), send=lambda *a, **k: sent.append(k)))
            self.assertTrue(state_refresh.review_reminder(datetime(2026, 12, 1, 19, 0), send=lambda *a, **k: sent.append(k)))
        self.assertEqual(sent[0]["key"], "review-waiting:2026-11-29")


if __name__ == "__main__":
    unittest.main()
