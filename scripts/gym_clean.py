#!/usr/bin/env python3
"""Clean a workout before it counts: variant names become the known exercise, and implausible sets are left out.

    python3 scripts/gym_clean.py --check     # list sets in the log the outlier rule would leave out (changes nothing)

Run by gym_ingest on every new session (the user's rule, 2026-12-04: "if one value is way higher or lower than all
others and does not fit the trend, don't add it"):
- aliases (gym_muscles.json "aliases": typed name -> known name, also written by gym_classify) rename the exercise;
- a weighted set whose estimated 1RM is above HIGH x the median best of the last RECENT sessions of that exercise
  (needs MIN_HISTORY of them) moves to the exercise's "dropped" list, with the reason, and is not counted anywhere.
Every change is recorded in data/gym_renames.json ("renames", "fixes") so the phone fixes its own copy of the session,
and the user is told what was left out (he can re-log a set that was real).
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAGS = ROOT / "scripts/gym_muscles.json"
FIXES = ROOT / "data/gym_renames.json"
HIGH, RECENT, MIN_HISTORY = 1.5, 8, 3


def e1rm(x):
    return x["w"] * (1 + x["reps"] / 30)


def aliases():
    try:
        return json.loads(TAGS.read_text()).get("aliases", {})
    except (OSError, ValueError):
        return {}


def record(kind, item):
    data = json.loads(FIXES.read_text()) if FIXES.exists() else {}
    rows = data.setdefault(kind, [])
    if item not in rows:
        rows.append(item)
    FIXES.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def usual(name, log, before):
    """Median best 1RM of the last RECENT sessions of this exercise before `before`, or None."""
    bests = [max(e1rm(x) for x in e["sets"] if x.get("w")) for s in sorted(log, key=lambda s: s["date"]) if s["date"] < before
             for e in s["exercises"] if e["name"] == name and any(x.get("w") for x in e["sets"])][-RECENT:]
    return statistics.median(bests) if len(bests) >= MIN_HISTORY else None


def clean(s, log):
    """Change session `s` in place; returns short lines for the user (empty when nothing changed)."""
    msgs, al = [], aliases()
    for e in s["exercises"]:
        if e["name"] in al:
            record("renames", {"id": s["id"], "from": e["name"], "to": al[e["name"]]})
            e["name"] = al[e["name"]]
    for e in s["exercises"]:
        m = usual(e["name"], log, s["date"])
        if not m:
            continue
        keep, drop = [], []
        for x in e["sets"]:
            (drop if x.get("w") and e1rm(x) > HIGH * m else keep).append(x)
        if drop:
            e["sets"], e["dropped"] = keep, e.get("dropped", []) + [{**x, "reason": f"1RM {e1rm(x):.0f} > {HIGH} x usual {m:.0f}"} for x in drop]
            record("fixes", {"id": s["id"], "name": e["name"], "sets": keep})
            sets = ", ".join("{:g}x{}".format(x["w"], x["reps"]) for x in drop)   # no nested quotes: Python < 3.12
            msgs.append(f'{e["name"]} {sets} (usual about {m / 1.27:.0f} kg x 8)')
    return msgs


def rename_in_log(old, new, log_path=ROOT / "data/gym_log.jsonl"):
    """Rename an exercise in every logged session (an alias found later); returns how many sessions changed."""
    out, n = [], 0
    for line in log_path.read_text().splitlines():
        if not line.strip():
            continue
        s = json.loads(line)
        for e in s["exercises"]:
            if e["name"] == old:
                e["name"] = new
                record("renames", {"id": s["id"], "from": old, "to": new})
                n += 1
        out.append(json.dumps(s, ensure_ascii=False))
    log_path.write_text("\n".join(out) + "\n")
    return n


if __name__ == "__main__" and "--check" in sys.argv:
    log = [json.loads(l) for l in (ROOT / "data/gym_log.jsonl").read_text().splitlines() if l.strip()]
    for s in log:
        for e in s["exercises"]:
            m = usual(e["name"], log, s["date"])
            for x in e["sets"]:
                if m and x.get("w") and e1rm(x) > HIGH * m:
                    print(s["date"], e["name"], f'{x["w"]}x{x["reps"]}', f"1RM {e1rm(x):.0f} vs usual {m:.0f}")
