"""Log what the user decides about mails: data/mail_labels.jsonl (gitignored, private, headers only).

One line per decision: {"ts", "account", "sender", "subject", "label", "why"}.
label is "keep" (the user wanted this mail: accepted a suggestion, or rescued a mail the screen skipped)
or "skip" (the user did not: dismissed a suggestion, or blocked the sender).
Meant as training labels for a local mail-triage model. Never raises."""
import json
from datetime import datetime
from pathlib import Path

import pm_env

PATH = pm_env.DATA / "data" / "mail_labels.jsonl"


def record(account, sender, subject, label, why):
    try:
        row = {"ts": datetime.now().isoformat(timespec="seconds"), "account": account or "",
               "sender": sender or "", "subject": subject or "", "label": label, "why": why}
        with open(PATH, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass   # logging a label must never break the dashboard
