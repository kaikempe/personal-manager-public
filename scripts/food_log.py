#!/usr/bin/env python3
"""Read the food log note in the vault (written by you or an assistant, e.g. Gemini, with access to it) for the gym app and the weekly review. Read-only.

    python3 scripts/food_log.py            # print the parsed days as JSON

The note (pm_env PM_FOOD_NOTE) has a targets table (rows "Protein | 160 g", "Calories | 3100 kcal") and one
"### YYYY-MM-DD" block per day with a table: Meal | Food | Amount | kcal | Protein g | Note. A "Total" row or line is
ignored: totals are summed from the rows, so a stale total written by an assistant never shows.
parse(text) -> {"targets": {"kcal", "p"}, "days": {date: {"rows": [...], "kcal", "p"}}}; load() adds "assistant"
(PM_ASSISTANT_NAME), the name the app shows for whoever keeps the log.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pm_env  # noqa: E402

NUM = re.compile(r"-?\d+(?:[.,]\d+)?")


def num(cell):
    m = NUM.search(cell.replace("~", ""))
    return float(m.group(0).replace(",", ".")) if m else None


def parse(text):
    targets, days, day = {}, {}, None
    for line in text.splitlines():
        h = re.match(r"^###\s+(\d{4}-\d{2}-\d{2})", line)
        if h:
            day = days.setdefault(h.group(1), {"rows": [], "kcal": 0, "p": 0})
            continue
        if line.startswith("## "):
            day = None
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells or set(cells[0]) <= set("-: "):
            continue
        if day is None:   # targets table
            key = cells[0].lower()
            if len(cells) > 1 and key.startswith("protein") and num(cells[1]):
                targets["p"] = num(cells[1])
            elif len(cells) > 1 and key.startswith("calorie") and num(cells[1]):
                targets["kcal"] = num(cells[1])
            continue
        if len(cells) < 5 or cells[0].lower() == "total" or (cells[0].lower() == "meal" and cells[1].lower() == "food"):
            continue
        kcal, p = num(cells[3]), num(cells[4])
        if kcal is None and p is None:
            continue
        day["rows"].append({"meal": cells[0], "food": cells[1], "amount": cells[2], "kcal": round(kcal or 0),
                            "p": round(p or 0), "note": cells[5] if len(cells) > 5 else ""})
        day["kcal"] += round(kcal or 0)
        day["p"] += round(p or 0)
    return {"targets": targets, "days": {d: v for d, v in days.items() if v["rows"]}}


def load():
    """The parsed note, or None when there is no vault note."""
    f = pm_env.VAULT / pm_env.setting("PM_FOOD_NOTE")
    try:
        out = parse(f.read_text())
    except OSError:
        return None
    out["assistant"] = pm_env.setting("PM_ASSISTANT_NAME")
    return out


if __name__ == "__main__":
    print(json.dumps(load(), indent=1, ensure_ascii=False))
