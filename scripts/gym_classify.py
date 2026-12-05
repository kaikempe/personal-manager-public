#!/usr/bin/env python3
"""Tag exercises the user typed in by hand: muscles, and which strength standard they compare against.

    python3 scripts/gym_classify.py            # tag every logged or planned exercise that has no tags yet
    python3 scripts/gym_classify.py --dry-run  # show what the model proposes, write nothing

An exercise added on the phone ("+ Add exercise", "New exercise") arrives in a session with a name nothing knows. Without
tags it counts for nothing in the muscle map, the strength map and the fatigue rule (gym_load). This asks `claude -p`
once per new name and checks the answer in code: muscles only from `muscle_names`, a standard only from the slugs in
scripts/gym_standards.json (or none), factor 1 or 2. A valid answer is written to scripts/gym_muscles.json with
"auto": <date>, so a wrong one can be found and fixed by hand. A name that fails is retried at most 3 times a day
(data/gym_classify.json). Run from gym_ingest after each ingest, before plan.json is rebuilt.
"""
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAGS = ROOT / "scripts/gym_muscles.json"
STANDARDS = ROOT / "scripts/gym_standards.json"
STATE = ROOT / "data/gym_classify.json"
CLAUDE = os.environ.get("CLAUDE_BIN") or str(Path.home() / ".local/bin/claude")
TRIES_PER_DAY = 3


def load_tags():
    return json.loads(TAGS.read_text())


def save_tags(cfg):
    """Write gym_muscles.json with one line per exercise, as it is kept by hand."""
    head = {k: v for k, v in cfg.items() if k != "exercises"}
    lines = ["{"] + [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}," for k, v in head.items()] + ['  "exercises": {']
    ex = list(cfg["exercises"].items())
    width = max(len(json.dumps(n, ensure_ascii=False)) for n, _ in ex) + 1
    for i, (name, t) in enumerate(ex):
        key = (json.dumps(name, ensure_ascii=False) + ":").ljust(width + 1)
        lines.append(f"    {key} {json.dumps(t, ensure_ascii=False)}{',' if i < len(ex) - 1 else ''}")
    lines += ["  }", "}"]
    TAGS.write_text("\n".join(lines) + "\n")


def names_in_use():
    """Exercise names from the log (sets done) and the plan."""
    out = set()
    log = ROOT / "data/gym_log.jsonl"
    if log.exists():
        for line in log.read_text().splitlines():
            if line.strip():
                out |= {e["name"] for e in json.loads(line)["exercises"] if e.get("sets")}
    plan = ROOT / "gym/plan.json"
    if plan.exists():
        out |= {e["name"] for d in json.loads(plan.read_text())["days"].values() for e in d["exercises"]}
    return out


def prompt_for(name, cfg, standards):
    examples = "\n".join(f"- {n}: {json.dumps(t)}" for n, t in list(cfg["exercises"].items())[:12])
    slugs = ", ".join(sorted(standards))
    return f"""Classify one gym exercise for a training log. The name was typed by the lifter, so it may be informal or misspelled.

Exercise: {json.dumps(name)}

If it is the SAME exercise as one the lifter already has (other spelling, word order, "laying" for "lying", plural,
a short form), answer ONLY {{"same_as": "<exact existing name>"}}. Existing exercises: {", ".join(sorted(cfg["exercises"]))}

Otherwise answer with ONLY a JSON object, no prose:
{{"primary": [...], "secondary": [...], "std": {{"slug": "...", "x": 1}} or null, "note": "one short line on what you assumed"}}

Rules:
- primary = the main target muscles, secondary = muscles that clearly help. Use ONLY these names: {", ".join(cfg["muscle_names"])}.
- std = the strength standard whose movement AND loading match closely enough to compare a 1-rep max, from ONLY these slugs:
  {slugs}. Use null when none is a fair match (different movement, machine vs free weight that changes the load a lot).
- x = 2 when the exercise is done with one arm or one leg on a cable/machine and the standard is the two-arm version; else 1.
  Dumbbell standards are per dumbbell, so a one-arm dumbbell exercise keeps x = 1.

Examples of existing tags:
{examples}
"""


def check(ans, cfg, standards):
    """The model's answer, or None when anything is outside the allowed values."""
    if not isinstance(ans, dict):
        return None
    if "same_as" in ans:   # a variant name of a known exercise: merged, not tagged
        return {"same_as": ans["same_as"]} if ans["same_as"] in cfg["exercises"] else None
    vocab = set(cfg["muscle_names"])
    prim, sec = ans.get("primary"), ans.get("secondary", [])
    if not (isinstance(prim, list) and prim and isinstance(sec, list)) or not set(prim + sec) <= vocab:
        return None
    out = {"primary": prim, "secondary": [m for m in sec if m not in prim]}
    std = ans.get("std")
    if std is not None:
        if not isinstance(std, dict) or std.get("slug") not in standards or std.get("x", 1) not in (1, 2):
            return None
        out["std"] = {"slug": std["slug"], "x": std.get("x", 1)}
    out["auto"] = date.today().isoformat()
    return out


def ask(name, cfg, standards):
    res = subprocess.run([CLAUDE, "-p", "--model", "sonnet"], input=prompt_for(name, cfg, standards),
                         capture_output=True, text=True, timeout=120)
    m = re.search(r"\{.*\}", res.stdout, re.S)
    if res.returncode != 0 or not m:
        return None, None
    try:
        ans = json.loads(m.group(0))
    except ValueError:
        return None, None
    return check(ans, cfg, standards), ans.get("note", "") if isinstance(ans, dict) else ""


def main(dry=False, _ask=ask):
    cfg = load_tags()
    standards = json.loads(STANDARDS.read_text())["standards"] if STANDARDS.exists() else {}
    new = sorted(n for n in names_in_use() if n not in cfg["exercises"])
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    today, done = date.today().isoformat(), []
    for name in new:
        tries = state.get(name, {})
        if tries.get("day") == today and tries.get("n", 0) >= TRIES_PER_DAY:
            continue
        try:
            tags, note = _ask(name, cfg, standards)
        except (OSError, subprocess.TimeoutExpired):
            tags, note = None, None
        if not tags:
            state[name] = {"day": today, "n": (tries.get("n", 0) if tries.get("day") == today else 0) + 1}
            print(f"could not classify {name!r}; retried later")
            continue
        state.pop(name, None)
        if "same_as" in tags:
            line = f'{name} = {tags["same_as"]} (merged)'
            print(("would merge " if dry else "merged ") + line)
            if not dry:
                import gym_clean
                cfg.setdefault("aliases", {})[name] = tags["same_as"]
                save_tags(cfg)
                gym_clean.rename_in_log(name, tags["same_as"])
                done.append(line)
            continue
        std = f', compared with {tags["std"]["slug"]}{" x2" if tags["std"]["x"] == 2 else ""}' if tags.get("std") else ", no strength standard"
        line = f'{name}: {", ".join(tags["primary"])}{" (+ " + ", ".join(tags["secondary"]) + ")" if tags["secondary"] else ""}{std}'
        print(("would tag " if dry else "tagged ") + line + (f"  [{note}]" if note else ""))
        if not dry:
            cfg["exercises"][name] = tags
            done.append(line)
    if done:
        save_tags(cfg)
        try:
            import notify
            notify.send("New exercise tagged: " + "; ".join(done), title="Gym")
        except Exception:  # noqa: BLE001  (a missing notification must not undo the tags)
            pass
    if not dry:
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps(state, indent=1) + "\n")
    return done


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main(dry="--dry-run" in sys.argv)
