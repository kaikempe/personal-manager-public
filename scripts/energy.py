#!/usr/bin/env python3
"""Estimated calories burned per day, from steps (Apple Health via the phone Shortcut) and logged gym sessions.

    python3 scripts/energy.py        # last 14 days: burned, eaten, balance

burn = BMR x 1.2 (Mifflin-St Jeor; the 1.2 covers daily life up to about 3,000 steps and digestion)
     + steps above 3,000 x 0.5 kcal per kg per km x stride (0.415 x height)
     + gym: session minutes x (3.5 - 1) MET x 3.5 x kg / 200   (moderate weight training, net of resting)
Needs PM_BODYWEIGHT, PM_HEIGHT_CM, PM_AGE and PM_SEX (male/female) in config.env; without them there is no estimate.
An estimate (about +-10%): the scale over weeks is the real check.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pm_env  # noqa: E402

BASE_STEPS, GYM_MET, GYM_DEFAULT_MIN = 3000, 3.5, 75


def profile():
    try:
        p = {"kg": float(pm_env.setting("PM_BODYWEIGHT")), "cm": float(pm_env.setting("PM_HEIGHT_CM")),
             "age": float(pm_env.setting("PM_AGE")), "sex": pm_env.setting("PM_SEX").lower()}
    except ValueError:
        return None
    return p if p["sex"] in ("male", "female") else None


def bmr(p):
    return 10 * p["kg"] + 6.25 * p["cm"] - 5 * p["age"] + (5 if p["sex"] == "male" else -161)


def minutes(s):
    try:
        a, b = (datetime.strptime(s[k], "%H:%M") for k in ("started", "ended"))
        m = (b - a).seconds / 60
        return m if 10 <= m <= 180 else GYM_DEFAULT_MIN
    except (KeyError, TypeError, ValueError):
        return GYM_DEFAULT_MIN


def burn(steps, gym_minutes, p):
    """-> {"total", "base", "steps", "gym"} in kcal for one day."""
    base = bmr(p) * 1.2
    walk = max(0, steps - BASE_STEPS) * 0.5 * p["kg"] * (0.415 * p["cm"] / 100) / 1000
    gym = gym_minutes * (GYM_MET - 1) * 3.5 * p["kg"] / 200
    return {"total": round(base + walk + gym), "base": round(base), "steps": round(walk), "gym": round(gym)}


def days(steps_by_day, log, p=None):
    """{date: burn} for every day with steps."""
    p = p or profile()
    if not p:
        return {}
    gym = {}
    for s in log:
        gym[s["date"]] = gym.get(s["date"], 0) + minutes(s)
    return {d: burn(n, gym.get(d, 0), p) for d, n in steps_by_day.items()}


def load():
    h = ROOT / "data/health.json"
    steps = {d: v["steps"] for d, v in (json.loads(h.read_text()) if h.exists() else {}).items()}
    lp = ROOT / "data/gym_log.jsonl"
    log = [json.loads(l) for l in lp.read_text().splitlines() if l.strip()] if lp.exists() else []
    return days(steps, log)


if __name__ == "__main__":
    import food_log
    f = (food_log.load() or {"days": {}})["days"]
    for d, b in sorted(load().items())[-14:]:
        ate = f.get(d, {}).get("kcal")
        print(f'{d}  burned ~{b["total"]} (base {b["base"]}, steps {b["steps"]}, gym {b["gym"]})' + (f'  ate {ate}  balance {ate - b["total"]:+}' if ate else ""))
