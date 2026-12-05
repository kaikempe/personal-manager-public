"""The food log written in the vault (by the user or an assistant) is parsed for the gym app (scripts/food_log.py), and the body map knows every
muscle the tags use (app/gym/gymkit.js vs scripts/gym_muscles.json).

    python3 -m unittest tests.test_food_log
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import food_log  # noqa: E402
import gym_muscle_stats as ms  # noqa: E402

NOTE = """# Food log
| Target | Per day |
|---|---|
| Protein | 160 g |
| Calories | 3100 kcal (estimated) |

## Log

### 2026-12-01
| Meal | Food | Amount | kcal | Protein g | Note |
|---|---|---|---|---|---|
| meal | Chicken thighs | ~400 g | 640 | 72 | |
| evening | Rice | 130 g | 468 | 10 | |
| Total | | | 999 | 99 | stale |

### 2026-11-30
Total: 100 kcal · 5 g protein
"""


class Parse(unittest.TestCase):
    def test_targets_rows_and_summed_totals(self):
        d = food_log.parse(NOTE)
        self.assertEqual(d["targets"], {"p": 160, "kcal": 3100})
        day = d["days"]["2026-12-01"]
        self.assertEqual([r["food"] for r in day["rows"]], ["Chicken thighs", "Rice"])   # a meal named "meal" is a row
        self.assertEqual((day["kcal"], day["p"]), (1108, 82))   # summed from rows, not a stale written total
        self.assertNotIn("2026-11-30", d["days"])   # a day without rows is left out


class Muscles(unittest.TestCase):
    def test_body_map_draws_every_tagged_muscle(self):
        names = json.loads((ROOT / "scripts/gym_muscles.json").read_text())["muscle_names"]
        js = (ROOT / "app/gym/gymkit.js").read_text()
        drawn = set(re.findall(r'^\s+"?([a-z ]+)"?: "M', js, re.M))
        self.assertEqual(set(names) - drawn, set())

    def test_optional_muscles_match(self):
        cfg = json.loads((ROOT / "scripts/gym_muscles.json").read_text())
        js = (ROOT / "app/gym/gymkit.js").read_text()
        got = json.loads(re.search(r"const OPTIONAL = (\[[^\]]*\])", js).group(1))
        self.assertEqual(got, cfg["optional_muscles"])

    def test_every_tag_uses_a_known_muscle_and_standard(self):
        cfg = json.loads((ROOT / "scripts/gym_muscles.json").read_text())
        f = ROOT / "scripts/gym_standards.json"
        if not f.exists():   # not in the public export
            self.skipTest("no standards file")
        stds = json.loads(f.read_text())["standards"]
        for name, t in cfg["exercises"].items():
            self.assertLessEqual(set(t["primary"] + t["secondary"]), set(cfg["muscle_names"]), name)
            if "std" in t:
                self.assertIn(t["std"]["slug"], stds, name)

    def test_strength_levels(self):
        st = {"rows": {"80": [10, 20, 30, 40, 50], "90": [20, 30, 40, 50, 60]}}
        self.assertEqual(ms.levels_at(st, 85), [15, 25, 35, 45, 55])
        self.assertEqual(ms.tier(ms.score_of(35, [10, 20, 30, 40, 50])), "Intermediate")
        self.assertEqual(ms.beats(3.0), 50)


if __name__ == "__main__":
    unittest.main()


class Steps(unittest.TestCase):
    def test_health_sample_is_filed_one_row_per_day(self):
        import tempfile
        from unittest import mock
        import gym_pull
        with tempfile.TemporaryDirectory() as t:
            f = Path(t, "health.json")
            with mock.patch.object(gym_pull, "HEALTH", f):
                self.assertEqual(gym_pull.store_health({"date": "2026-12-01", "steps": "8,412"}), "8412 steps")   # thousands separator
                self.assertEqual(gym_pull.store_health({"date": "2026-12-01", "steps": "8412.0"}), "8412 steps")
                gym_pull.store_health({"date": "2026-12-01", "steps": 9120})
                self.assertIn("ignored", gym_pull.store_health({"date": "yesterday", "steps": 5}))
                self.assertIn("ignored", gym_pull.store_health({"date": "2026-12-02", "steps": -3}))
                self.assertEqual(json.loads(f.read_text())["2026-12-01"]["steps"], 9120)


class Energy(unittest.TestCase):
    def test_burn_estimate(self):
        import energy
        p = {"kg": 75, "cm": 180, "age": 30, "sex": "male"}
        rest, gym = energy.burn(3000, 0, p), energy.burn(10000, 75, p)
        self.assertEqual(rest["total"], rest["base"])              # up to 3,000 steps is in the 1.2 factor
        self.assertTrue(2400 < gym["total"] < 2650, gym)          # 10k steps + 75 min weights
        self.assertEqual(energy.minutes({"started": "13:40", "ended": "14:55"}), 75)
        self.assertEqual(energy.minutes({}), energy.GYM_DEFAULT_MIN)
