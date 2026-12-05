"""New exercises typed on the phone are tagged by a model, but only within fixed values (scripts/gym_classify.py).

    python3 -m unittest tests.test_gym_classify
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import gym_classify as gc  # noqa: E402

CFG = {"_doc": "x", "muscle_names": ["chest", "triceps", "front delt"], "exercises": {
    "Bench": {"primary": ["chest"], "secondary": ["triceps"], "std": {"slug": "bench", "x": 1}}}}
STD = {"bench": {"unit": "kg", "rows": {"80": [1, 2, 3, 4, 5]}}}


class Check(unittest.TestCase):
    def test_valid_answer_is_kept_and_marked_auto(self):
        got = gc.check({"primary": ["triceps"], "secondary": ["chest", "triceps"], "std": {"slug": "bench", "x": 2}}, CFG, STD)
        self.assertEqual(got["primary"], ["triceps"])
        self.assertEqual(got["secondary"], ["chest"])          # a muscle is not both
        self.assertEqual(got["std"], {"slug": "bench", "x": 2})
        self.assertIn("auto", got)

    def test_unknown_muscle_or_slug_or_factor_is_refused(self):
        self.assertIsNone(gc.check({"primary": ["pecs"], "secondary": []}, CFG, STD))
        self.assertIsNone(gc.check({"primary": ["chest"], "secondary": [], "std": {"slug": "made-up", "x": 1}}, CFG, STD))
        self.assertIsNone(gc.check({"primary": ["chest"], "secondary": [], "std": {"slug": "bench", "x": 3}}, CFG, STD))
        self.assertIsNone(gc.check({"primary": [], "secondary": []}, CFG, STD))

    def test_no_standard_is_allowed(self):
        self.assertNotIn("std", gc.check({"primary": ["chest"], "secondary": [], "std": None}, CFG, STD))


class Main(unittest.TestCase):
    def run_main(self, names, answer, dry=False):
        with tempfile.TemporaryDirectory() as t:
            tags, std, state = Path(t, "m.json"), Path(t, "s.json"), Path(t, "st.json")
            tags.write_text(json.dumps(CFG)); std.write_text(json.dumps({"standards": STD}))
            with mock.patch.multiple(gc, TAGS=tags, STANDARDS=std, STATE=state, names_in_use=lambda: set(names)), \
                    mock.patch.dict(sys.modules, {"notify": mock.Mock()}):
                calls = []
                done = gc.main(dry=dry, _ask=lambda n, c, s: (calls.append(n), answer)[1])
                return done, calls, json.loads(tags.read_text()), json.loads(state.read_text()) if state.exists() else {}

    def test_only_unknown_names_are_asked_and_written(self):
        tagged = {"primary": ["triceps"], "secondary": [], "auto": "2026-12-01"}
        done, calls, cfg, _ = self.run_main(["Bench", "Skull crusher"], (tagged, ""))
        self.assertEqual(calls, ["Skull crusher"])
        self.assertEqual(cfg["exercises"]["Skull crusher"], tagged)
        self.assertEqual(cfg["exercises"]["Bench"], CFG["exercises"]["Bench"])   # hand tags untouched

    def test_dry_run_writes_nothing(self):
        _, _, cfg, _ = self.run_main(["Skull crusher"], ({"primary": ["triceps"], "secondary": []}, ""), dry=True)
        self.assertNotIn("Skull crusher", cfg["exercises"])

    def test_failure_is_counted_for_the_daily_retry_cap(self):
        _, _, cfg, state = self.run_main(["Skull crusher"], (None, None))
        self.assertNotIn("Skull crusher", cfg["exercises"])
        self.assertEqual(state["Skull crusher"]["n"], 1)


if __name__ == "__main__":
    unittest.main()


class SameAs(unittest.TestCase):
    def test_variant_name_must_be_an_existing_exercise(self):
        self.assertEqual(gc.check({"same_as": "Bench"}, CFG, STD), {"same_as": "Bench"})
        self.assertIsNone(gc.check({"same_as": "Made up"}, CFG, STD))
