"""Implausible sets are left out and variant names merged before a workout counts (scripts/gym_clean.py).

    python3 -m unittest tests.test_gym_clean
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import gym_clean  # noqa: E402


def sess(d, name, sets, sid=None):
    return {"id": sid or f"{d}-x", "date": d, "exercises": [{"name": name, "sets": [{"w": w, "reps": r} for w, r in sets]}]}


class Clean(unittest.TestCase):
    def run_clean(self, s, log, aliases=None):
        with tempfile.TemporaryDirectory() as t:
            tags, fixes = Path(t, "m.json"), Path(t, "f.json")
            tags.write_text(json.dumps({"aliases": aliases or {}}))
            with mock.patch.multiple(gym_clean, TAGS=tags, FIXES=fixes):
                msgs = gym_clean.clean(s, log)
                return msgs, json.loads(fixes.read_text()) if fixes.exists() else {}

    def test_far_too_heavy_set_is_left_out_and_recorded(self):
        log = [sess(f"2026-11-0{i}", "Row", [(35, 8), (35, 9)]) for i in range(1, 5)]
        s = sess("2026-11-10", "Row", [(35, 10), (65, 8)])
        msgs, fixes = self.run_clean(s, log)
        self.assertEqual([x["w"] for x in s["exercises"][0]["sets"]], [35])
        self.assertEqual(s["exercises"][0]["dropped"][0]["w"], 65)
        self.assertTrue(msgs and fixes["fixes"][0]["sets"] == [{"w": 35, "reps": 10}])

    def test_normal_progress_and_thin_history_are_kept(self):
        log = [sess(f"2026-11-0{i}", "Row", [(35, 8)]) for i in range(1, 5)]
        s = sess("2026-11-10", "Row", [(40, 8), (42.5, 6)])
        self.assertEqual(self.run_clean(s, log)[0], [])
        s2 = sess("2026-11-10", "New", [(100, 5)])
        self.assertEqual(self.run_clean(s2, log[:2])[0], [])   # under 3 earlier sessions: no judgement

    def test_alias_renames(self):
        s = sess("2026-12-04", "Laying leg raises", [(None, 3)])
        _, fixes = self.run_clean(s, [], {"Laying leg raises": "Bench Leg Raises"})
        self.assertEqual(s["exercises"][0]["name"], "Bench Leg Raises")
        self.assertEqual(fixes["renames"][0]["to"], "Bench Leg Raises")


if __name__ == "__main__":
    unittest.main()
