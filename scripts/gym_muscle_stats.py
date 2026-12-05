#!/usr/bin/env python3
"""Sets per muscle and strength level per muscle, the same maths as the app's muscle map (app/gym/gymkit.js).

    python3 scripts/gym_muscle_stats.py      # this week's sets and current levels

sets(log, start, end): {muscle: sets}, main muscle 1 per set, helper 0.5.
strength(log, bw, today): {muscle: {"level", "beats", "lifts"}} from the best set of the last 12 weeks per exercise
(Epley 1RM x the `std.x` factor) against scripts/gym_standards.json; a muscle averages the lifts that target it.
"""
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIERS = ["Beginner", "Novice", "Intermediate", "Advanced", "Elite"]
PCT = [0, 5, 20, 50, 80, 95]


def _cfg():
    tags = json.loads((ROOT / "scripts/gym_muscles.json").read_text())["exercises"]
    f = ROOT / "scripts/gym_standards.json"
    return tags, (json.loads(f.read_text())["standards"] if f.exists() else {})


def sets(log, start, end):
    tags, _ = _cfg()
    out = {}
    for s in log:
        if not start <= s["date"] <= end:
            continue
        for e in s["exercises"]:
            t = tags.get(e["name"])
            if not t:
                continue
            for m in t["primary"]:
                out[m] = out.get(m, 0) + len(e["sets"])
            for m in t["secondary"]:
                out[m] = out.get(m, 0) + len(e["sets"]) * 0.5
    return out


def levels_at(st, bw):
    ks = sorted(float(k) for k in st["rows"])
    b = min(ks[-1], max(ks[0], bw))
    lo = max(k for k in ks if k <= b)
    hi = min(k for k in ks if k >= b)
    t = 0 if hi == lo else (b - lo) / (hi - lo)
    row = lambda k: st["rows"][str(int(k)) if k == int(k) else str(k)]
    return [a + (c - a) * t for a, c in zip(row(lo), row(hi))]


def score_of(v, L):
    if v < L[0]:
        return max(0.0, v / L[0])
    for i in range(1, 5):
        if v < L[i]:
            return i + (v - L[i - 1]) / (L[i] - L[i - 1])
    return 5.0


def beats(s):
    i = min(4, int(s))
    return round(PCT[i] + (PCT[i + 1] - PCT[i]) * min(1, s - i))


def tier(s):
    return "Below beginner" if s < 1 else TIERS[4 if s >= 5 else 3 if s >= 4 else 2 if s >= 3 else 1 if s >= 2 else 0]


def strength(log, bw, today=None):
    tags, stds = _cfg()
    since = ((today or date.today()) - timedelta(weeks=12)).isoformat()
    best = {}
    for s in log:
        if s["date"] < since:
            continue
        for e in s["exercises"]:
            t = tags.get(e["name"])
            st = t and t.get("std") and stds.get(t["std"]["slug"])
            if not st:
                continue
            for x in e["sets"]:
                if st["unit"] == "reps":
                    v = x.get("reps") or 0
                elif x.get("w"):
                    v = x["w"] * (1 + x["reps"] / 30) * t["std"].get("x", 1)
                else:
                    continue
                if v > best.get(e["name"], (0,))[0]:
                    best[e["name"]] = (v, score_of(v, levels_at(st, bw)))
    by = {}
    for name, (_, sc) in best.items():
        for k in ("primary", "secondary"):
            for m in tags[name][k]:
                by.setdefault(m, {"primary": [], "secondary": []})[k].append((name, sc))
    out = {}
    for m, o in by.items():
        use = o["primary"] or o["secondary"]
        s = sum(sc for _, sc in use) / len(use)
        out[m] = {"level": tier(s), "beats": beats(s), "score": round(s, 2), "lifts": [n for n, _ in use]}
    return out


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import pm_env
    log = [json.loads(l) for l in (ROOT / "data/gym_log.jsonl").read_text().splitlines() if l.strip()]
    today = date.today()
    mon = today - timedelta(days=today.weekday())
    print("sets this week:", {m: round(v, 1) for m, v in sorted(sets(log, mon.isoformat(), today.isoformat()).items())})
    bw = float(pm_env.setting("PM_BODYWEIGHT") or 0)
    if bw:
        for m, r in sorted(strength(log, bw).items(), key=lambda kv: kv[1]["score"]):
            print(f'{m:14} {r["level"]:13} beats {r["beats"]}%')
