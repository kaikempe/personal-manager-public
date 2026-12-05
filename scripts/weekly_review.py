#!/usr/bin/env python3
"""The weekly review, drafted on its own; nothing changes until the user applies it on the dashboard.

Runs hourly from launchd (scripts/install_review.sh) and does work only when a review is due: the last
PM_WEEKLY_REVIEW slot (default Sunday 18:00) has passed, no draft was made for it, and state.md was not reviewed
since. A Mac that slept through the slot, or a run stopped by the model's usage limit, is caught up an hour later.

A run:
  1. scripts/check_status.py --write (registry flags; answered on the Projects page, not here);
  2. one `claude -p` pass that rewrites the manual part of state.md (everything after the auto block): drops what has
     passed, carries the rest, and asks at most 6 questions (always "anything not in the calendar this week?");
  3. saves the draft to data/weekly_review.json and sends one phone alert.
On the dashboard's Review page the user answers the questions ("Update the draft" runs `--fold`, a second model pass
that works the answers in), edits the text and presses Apply: `apply()` writes the manual part, sets `Last reviewed:`,
and logs the old text to data/weekly_review_log.jsonl. Apply refuses when the manual part of state.md changed after the
draft was made (the inbox job files facts there); a new draft then starts from the current file and keeps the answers.

Lines matching PM_SENSITIVE_EXTRA never reach the model: they become placeholders and are put back as they were.
The vault part of the review (inbox, chat learnings) stays a step for a Claude session; the draft lists this week's
chat saves so it is not forgotten.

    python3 scripts/weekly_review.py            # hourly entry point: drafts only when due
    python3 scripts/weekly_review.py --now      # draft now, whatever the schedule
    python3 scripts/weekly_review.py --fold     # work the saved answers into the draft
    python3 scripts/weekly_review.py --print    # show the current draft
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pm_env  # noqa: E402
import notify  # noqa: E402

DATA = pm_env.DATA
STATE_MD = DATA / "state.md"
DOC = DATA / "data/weekly_review.json"
LOG = DATA / "data/weekly_review_log.jsonl"
LOCK = DATA / "data/.weekly_review.lock"
SAVES = DATA / "data/chat_saves.jsonl"
START, END = "<!-- auto:start -->", "<!-- auto:end -->"
CLAUDE = os.environ.get("CLAUDE_BIN") or str(Path.home() / ".local/bin/claude")
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
STALE_DRAFT_H = 48      # a draft unanswered this long gets one reminder (scripts/state_refresh.py)
MAX_QUESTIONS = 6


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def load():
    return read_json(DOC, {})


def save(doc):
    tmp = DOC.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    os.replace(tmp, DOC)


# ---------- schedule ----------
def slot_setting():
    """(weekday 0-6, hour, minute) from PM_WEEKLY_REVIEW, e.g. "Sun 18:00"."""
    m = re.match(r"\s*([a-z]{3})\w*\s+(\d{1,2}):(\d{2})", pm_env.setting("PM_WEEKLY_REVIEW").lower())
    if not m or m.group(1) not in DAYS:
        return 6, 18, 0
    return DAYS.index(m.group(1)), int(m.group(2)), int(m.group(3))


def last_slot(now):
    wd, h, mi = slot_setting()
    s = (now - timedelta(days=(now.weekday() - wd) % 7)).replace(hour=h, minute=mi, second=0, microsecond=0)
    return s if s <= now else s - timedelta(days=7)


def last_reviewed(text):
    m = re.search(r"^Last reviewed:\s*(\d{4}-\d{2}-\d{2})", text, re.M)
    return m.group(1) if m else None


def due(now, doc, text):
    """True when the newest slot has no draft yet and state.md was not reviewed on or after its day."""
    slot = last_slot(now)
    if doc.get("week_of") == slot.date().isoformat() and doc.get("status") in ("draft", "applied", "dismissed"):
        return False
    rev = last_reviewed(text)
    if rev and rev >= slot.date().isoformat():
        return False
    tried = doc.get("attempted_at")
    if tried and doc.get("attempt_week") == slot.date().isoformat() and now - datetime.fromisoformat(tried) < timedelta(minutes=50):
        return False   # failed less than an hour ago (usage limit): the next hourly run tries again
    return True


# ---------- state.md ----------
def split(text):
    """(head with the auto block, manual part). The manual part is everything after the auto block's end marker."""
    if END not in text:
        i = text.find("\n## ")
        return (text, "") if i < 0 else (text[:i + 1], text[i + 1:])
    head, _, rest = text.partition(END)
    return head + END + "\n", rest.lstrip("\n")


def sha(s):
    return hashlib.sha256(s.strip().encode()).hexdigest()[:16]


def sensitive():
    pat = pm_env.get("PM_SENSITIVE_EXTRA")
    return re.compile(pat, re.I) if pat else None


def mask(manual):
    """Replace lines the model must not see with [[keep:N]] placeholders. Returns (masked text, {placeholder: line})."""
    rx, kept, out = sensitive(), {}, []
    for line in manual.splitlines():
        if rx and rx.search(line):
            ph = f"[[keep:{len(kept) + 1}]]"
            kept[ph] = line
            out.append(ph)
        else:
            out.append(line)
    return "\n".join(out), kept


def unmask(text, kept):
    """Put the masked lines back. One the model dropped goes back at the end of the section it was in."""
    for ph, line in kept.items():
        if ph in text:
            text = text.replace(ph, line)
        else:
            text = text.rstrip("\n") + "\n" + line
    return text


def clean_manual(md):
    """The model's manual part, made safe to write: no auto markers, starts at a heading, sane length."""
    md = md.replace(START, "").replace(END, "").strip()
    md = re.sub(r"^Last reviewed:.*\n?", "", md, flags=re.M)
    if not md.startswith("## "):
        i = md.find("\n## ")
        if i < 0:
            raise RuntimeError("the draft has no ## sections")
        md = md[i + 1:]
    if len(md) > 20000:
        raise RuntimeError("the draft is implausibly long")
    return md.strip() + "\n"


# ---------- inputs ----------
def status_report():
    try:
        subprocess.run([sys.executable, str(ROOT / "scripts/check_status.py"), "--write"], capture_output=True,
                       text=True, timeout=180, cwd=str(ROOT))
    except (OSError, subprocess.TimeoutExpired):
        return []
    try:
        lines = (DATA / "data/status_report.md").read_text().splitlines()
    except OSError:
        return []
    rx = sensitive()
    flags = [l for l in lines if re.search(r"\b(STALE-ACTIVE|ACTIVE-ARCHIVED|REVISIT-DUE|NO-REVISIT|NO-OUTCOME|UNCONFIRMED)\b", l)]
    return [" ".join(l.split()) for l in flags if not (rx and rx.search(l))]


def chat_saves(now):
    """Facts the chat saved to the vault in the last 7 days (still saved), for the vault step of the review."""
    state = {}
    try:
        for line in SAVES.read_text().splitlines():
            r = json.loads(line)
            state.setdefault(r["id"], {}).update(r)
    except (OSError, ValueError):
        return []
    since = (now - timedelta(days=7)).isoformat()
    return [f'{r.get("note")}: {r.get("fact")}' for r in state.values()
            if r.get("status") == "saved" and str(r.get("ts", ""))[:19] >= since[:19]]


def week_events(now):
    """The next 8 days of the calendar export, one line each (for the 'not in the calendar' and gym lines)."""
    cal = read_json(DATA / "data/calendar.json", {})
    lim, rx, out = (now + timedelta(days=8)).isoformat()[:10], sensitive(), []
    for e in cal.get("events", []):
        s = str(e.get("start", ""))
        if now.isoformat()[:10] <= s[:10] <= lim and not (rx and rx.search(str(e.get("title", "")))):
            out.append(f'{s[:16].replace("T", " ")} {e.get("title")}')
    return sorted(out)[:120]


# ---------- model ----------
SYSTEM = """You prepare a personal planner's weekly review. You get the manual part of the user's state.md (written by
hand, dated facts), the computed block (deadlines and tasks, regenerated hourly: never copy it into the manual part),
the coming week's calendar, and registry flags. Return ONLY a JSON object:
{"manual_md": "<the new manual part: markdown starting with the first ## heading>",
 "changes": ["<one short line per change you made, e.g. 'Dropped: Calculus Quiz 2 note (was Mon 16 Nov)'>"],
 "questions": ["<what only the user can answer>"]}
Rules:
- Keep the existing ## headings and their order. Rewrite only their content.
- Drop lines about days that have passed and are settled. A past item that may still be open (waiting on someone, a
  task with no result written) stays, and you ask about it.
- Never invent a fact. Do not restate deadlines or tasks the computed block already lists.
- The study plan and "Not in the calendar" sections describe the coming week; write what the calendar and deadlines
  show for it, briefly, and say "not asked yet" where only the user knows.
- Keep dates on facts as written; new text says where it came from.
- Lines like [[keep:N]] are private lines: copy each one unchanged into the same section.
- Questions: at most %d, short, concrete, one thing each. Always include "Anything not in the calendar this week?".
  Do not ask about project statuses: the registry flags are answered on the Projects page.""" % MAX_QUESTIONS

FOLD = """You update a weekly-review draft of a planner's state.md with the user's answers. You get the draft (markdown)
and the questions with the user's answers. Return ONLY a JSON object:
{"manual_md": "<the updated draft, same ## headings>", "changes": ["<one short line per change from the answers>"]}
Rules: work each answer into the right section as a dated fact ("(%s, %s)"); an answer that settles a waiting-on item
removes or updates it; an empty answer changes nothing; never invent anything beyond the answers; keep [[keep:N]] lines
unchanged; keep everything else as it is."""


def ask_claude(prompt, system):
    cmd = [CLAUDE, "-p", "--model", "sonnet", "--tools", "", "--no-session-persistence", "--setting-sources", "",
           "--system-prompt", system, "--output-format", "json"]
    res = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=300, cwd=tempfile.gettempdir())
    try:
        out = json.loads(res.stdout)
    except ValueError:
        raise RuntimeError((res.stderr or res.stdout or "claude gave no output").strip()[:300])
    if out.get("is_error"):
        raise RuntimeError(str(out.get("result"))[:300])
    text = out.get("result", "")
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j < i:
        raise RuntimeError("the model did not return JSON")
    return json.loads(text[i:j + 1])


def locked():
    try:
        pid, ts = LOCK.read_text().split()
        os.kill(int(pid), 0)
        return time.time() - float(ts) < 900
    except (ValueError, OSError):
        return False


def with_lock(fn):
    if locked():
        print("another weekly_review run is busy")
        return None
    LOCK.write_text(f"{os.getpid()} {time.time()}")
    try:
        return fn()
    finally:
        LOCK.unlink(missing_ok=True)


def owner():
    return pm_env.OWNER or "the user"


def draft(now=None, ask=ask_claude, report=status_report, send=notify.send):
    """Make this week's draft. Answers from an earlier draft that was not applied are carried over and worked in."""
    now = now or datetime.now()
    doc, text = load(), STATE_MD.read_text()
    week = last_slot(now).date().isoformat()
    old_answers = [q for q in doc.get("questions", []) if (q.get("answer") or "").strip()] if doc.get("status") == "draft" else []
    doc.update({"attempt_week": week, "attempted_at": now.isoformat(timespec="seconds"), "error": None})
    save(doc)
    head, manual = split(text)
    masked, kept = mask(manual)
    flags = report()
    rx = sensitive()
    auto = "\n".join(l for l in head.splitlines() if not (rx and rx.search(l)))
    prompt = (f"Today: {now:%A %Y-%m-%d %H:%M}. Last reviewed: {last_reviewed(text) or 'never'}.\n\n"
              f"=== Manual part of state.md ===\n{masked}\n\n=== Computed block (read-only) ===\n{auto}\n\n"
              f"=== Calendar, next 8 days ===\n" + ("\n".join(week_events(now)) or "(empty)") +
              "\n\n=== Registry flags ===\n" + ("\n".join(flags) or "(none)"))
    try:
        got = ask(prompt, SYSTEM)
        md = clean_manual(str(got.get("manual_md", "")))
        if old_answers:
            qa = "\n".join(f"Q: {q['text']}\nA: {q['answer']}" for q in old_answers)
            got2 = ask(f"=== Draft ===\n{md}\n\n=== Answers ===\n{qa}", FOLD % (owner(), now.date().isoformat()))
            md = clean_manual(str(got2.get("manual_md", "")))
            got["changes"] = list(got.get("changes", [])) + list(got2.get("changes", []))
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
        doc["error"] = str(e)[:300]
        save(doc)
        print(f"draft failed: {e}", file=sys.stderr)
        return doc
    qs = [str(q).strip() for q in got.get("questions", []) if str(q).strip()][:MAX_QUESTIONS]
    doc.update({
        "status": "draft", "week_of": week, "created": now.isoformat(timespec="seconds"), "base_sha": sha(manual),
        "manual_md": unmask(md, kept),
        "changes": [str(c) for c in got.get("changes", [])][:30],
        "questions": [{"id": f"q{i + 1}", "text": q, "answer": ""} for i, q in enumerate(qs)],
        "answered": [{"text": q["text"], "answer": q["answer"]} for q in old_answers],
        "status_flags": flags, "chat_saves": chat_saves(now), "error": None,
    })
    save(doc)
    send(f"Weekly review draft is ready: {len(qs)} question{'s' if len(qs) != 1 else ''} on the dashboard's Review page.",
         phone=True, key=f"weekly-review:{week}")
    print(f"draft for week of {week}: {len(doc['changes'])} changes, {len(qs)} questions")
    return doc


def fold(now=None, ask=ask_claude):
    """Work the saved answers into the draft (model pass). The answered questions move to `answered`."""
    now = now or datetime.now()
    doc = load()
    if doc.get("status") != "draft":
        raise ValueError("no open draft")
    open_q = [q for q in doc["questions"] if (q.get("answer") or "").strip()]
    if not open_q:
        return doc
    masked, kept = mask(doc["manual_md"])
    qa = "\n".join(f"Q: {q['text']}\nA: {q['answer']}" for q in open_q)
    try:
        got = ask(f"=== Draft ===\n{masked}\n\n=== Answers ===\n{qa}", FOLD % (owner(), now.date().isoformat()))
        md = clean_manual(str(got.get("manual_md", "")))
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
        doc["error"] = f"updating the draft failed: {str(e)[:250]}"
        save(doc)
        return doc
    doc["manual_md"] = unmask(md, kept)
    doc["changes"] = doc.get("changes", []) + [str(c) for c in got.get("changes", [])][:20]
    doc["answered"] = doc.get("answered", []) + [{"text": q["text"], "answer": q["answer"]} for q in open_q]
    doc["questions"] = [q for q in doc["questions"] if q not in open_q]
    doc["error"] = None
    save(doc)
    return doc


# ---------- dashboard actions ----------
def set_answers(answers):
    doc = load()
    if doc.get("status") != "draft":
        raise ValueError("no open draft")
    for q in doc["questions"]:
        if isinstance(answers.get(q["id"]), str):
            q["answer"] = answers[q["id"]].strip()[:1000]
    save(doc)
    return doc


def apply(manual_md, now=None):
    """Write the (possibly edited) draft as the manual part of state.md and date it. Refuses if the manual part changed
    since the draft was made, so nothing filed in between is lost."""
    now = now or datetime.now()
    doc = load()
    if doc.get("status") != "draft":
        raise ValueError("no open draft")
    text = STATE_MD.read_text()
    head, manual = split(text)
    if sha(manual) != doc.get("base_sha"):
        raise ValueError("state.md changed after this draft was made. Press 'Make a new draft': it starts from the "
                         "current file and keeps your answers.")
    md = clean_manual(manual_md if isinstance(manual_md, str) and manual_md.strip() else doc["manual_md"])
    stamp = f"Last reviewed: {now.date().isoformat()} (weekly review of {doc['week_of']}, applied on the dashboard)"
    if re.search(r"^Last reviewed:", head, re.M):
        head = re.sub(r"^Last reviewed:\s*\d{4}-\d{2}-\d{2}(\s*\([^)]*\))?", lambda m: stamp, head, count=1, flags=re.M)
    else:
        head = head.replace("\n", f"\n\n{stamp}\n", 1)
    with LOG.open("a") as f:
        f.write(json.dumps({"ts": now.isoformat(timespec="seconds"), "week_of": doc["week_of"], "old_manual": manual,
                            "new_manual": md}, ensure_ascii=False) + "\n")
    STATE_MD.write_text(head.rstrip("\n") + "\n\n" + md)
    doc.update({"status": "applied", "applied_at": now.isoformat(timespec="seconds")})
    save(doc)
    return doc


def dismiss():
    doc = load()
    if doc.get("status") != "draft":
        raise ValueError("no open draft")
    doc["status"] = "dismissed"
    save(doc)
    return doc


def start(flag):
    """Run --now or --fold in the background (dashboard buttons); the page polls `running`."""
    if pm_env.DEMO:
        raise ValueError("demo mode: no model runs")
    if not locked():
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), flag], cwd=str(ROOT), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return {"ok": True, "running": True}


def view():
    """What the dashboard shows."""
    d = load()
    return {**{k: d.get(k) for k in ("status", "week_of", "created", "manual_md", "changes", "questions", "answered",
                                      "status_flags", "chat_saves", "error", "attempted_at", "applied_at")},
            "running": locked(), "next_slot": (last_slot(datetime.now()) + timedelta(days=7)).isoformat(timespec="minutes")}


def main():
    args = sys.argv[1:]
    if "--print" in args:
        print(json.dumps(view(), indent=1, ensure_ascii=False))
        return
    if pm_env.DEMO:
        return
    if "--fold" in args:
        with_lock(fold)
        return
    if "--now" in args or due(datetime.now(), load(), STATE_MD.read_text()):
        with_lock(draft)


if __name__ == "__main__":
    main()
