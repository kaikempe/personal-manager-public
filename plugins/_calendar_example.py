"""Example calendar source: events from a CSV file. Copy to plugins/csv_calendar.py and add `csv` to
PM_CALENDAR_SOURCES (e.g. PM_CALENDAR_SOURCES=eventkit,csv) to turn it on.

The file (PM_CSV_CALENDAR, default csv_calendar.csv in this folder's parent) has a header row and one event per line:

    title,start,end,location
    Team sync,2026-12-07 10:00,2026-12-07 10:30,Room 4
    Conference,2026-12-09,2026-12-10,Lisbon          <- dates without a time = all-day, end = last day

The same shape works for any source: an API, a database, a scraped timetable. scripts/export_calendar.py calls
read(window_start, window_end) every 15 minutes and expects (events, calendars) back. Read-only: the tools only ever
write to Apple Calendar (PM_WRITE_CALENDAR), never to a plugin's source.
"""
import csv
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pm_env  # noqa: E402

NAME = "CSV"   # calendar name shown on the dashboard


def _when(text, tz):
    """'2026-12-07 10:00' -> (aware datetime, False); '2026-12-07' -> (midnight, True)."""
    text = text.strip()
    if len(text) == 10:
        return datetime.combine(datetime.strptime(text, "%Y-%m-%d").date(), time(), tz), True
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=tz), False


def read(window_start, window_end):
    """Raw records, one per event, with exactly these keys (the same as the EventKit and ICS readers):
    id (stable per event), title, start_ts / end_ts (Unix seconds), all_day, calendar, source (account name),
    location, notes. For an all-day event, end_ts is on the last day (not the next midnight)."""
    f = Path(pm_env.path("PM_CSV_CALENDAR", str(pm_env.ROOT / "csv_calendar.csv")))
    tz = window_start.tzinfo
    events = []
    with f.open(newline="") as fh:
        for i, row in enumerate(csv.DictReader(fh)):
            start, all_day = _when(row["start"], tz)
            end, _ = _when(row.get("end") or row["start"], tz)
            if all_day:
                end = end + timedelta(hours=23, minutes=59, seconds=59)
            elif end <= start:
                end = start + timedelta(hours=1)
            if end < window_start or start > window_end:
                continue
            events.append({
                "id": f"csv-{i}-{row['title']}", "title": row["title"], "start_ts": start.timestamp(),
                "end_ts": end.timestamp(), "all_day": all_day, "calendar": NAME, "source": "CSV file",
                "location": row.get("location") or "", "notes": "",
            })
    calendars = [{"title": NAME, "account": "CSV file", "type": "other", "writable": False}]
    return events, calendars


CALENDAR_SOURCES = {"csv": read}
