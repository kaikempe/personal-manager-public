"""ICS calendar source: feeds from Google, Outlook or a school become the same records as Apple Calendar's.

    python3 -m unittest discover -s tests
"""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import ics_source  # noqa: E402
import export_calendar  # noqa: E402

TZ = ZoneInfo("Europe/Berlin")
FEED = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0",
    # weekly Mon+Wed 09:00-10:30, 6 times, one Wednesday excluded, one Monday moved to 11:00
    "BEGIN:VEVENT", "UID:lecture-1", "SUMMARY:Statistics\\, lecture", "LOCATION:Room 2.1",
    "DTSTART;TZID=Europe/Berlin:20261102T090000", "DTEND;TZID=Europe/Berlin:20261102T103000",
    "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;COUNT=6", "EXDATE;TZID=Europe/Berlin:20261104T090000",
    "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-PT15M", "END:VALARM", "END:VEVENT",
    "BEGIN:VEVENT", "UID:lecture-1", "RECURRENCE-ID;TZID=Europe/Berlin:20261109T090000",
    "SUMMARY:Statistics\\, lecture (moved)", "DTSTART;TZID=Europe/Berlin:20261109T110000",
    "DTEND;TZID=Europe/Berlin:20261109T123000", "END:VEVENT",
    # all-day, folded description, Outlook's Windows zone name on a timed one
    "BEGIN:VEVENT", "UID:trip", "SUMMARY:Trip", "DTSTART;VALUE=DATE:20261106", "DTEND;VALUE=DATE:20261108",
    "DESCRIPTION:line one\\nline", "  two", "END:VEVENT",
    "BEGIN:VEVENT", "UID:call", "SUMMARY:Call", "DTSTART;TZID=W. Europe Standard Time:20261105T170000",
    "DURATION:PT30M", "END:VEVENT",
    "BEGIN:VEVENT", "UID:gone", "SUMMARY:Cancelled thing", "STATUS:CANCELLED",
    "DTSTART:20261105T080000Z", "DTEND:20261105T090000Z", "END:VEVENT",
    # monthly on the last Friday
    "BEGIN:VEVENT", "UID:review", "SUMMARY:Review", "DTSTART:20261030T150000Z", "DTEND:20261030T160000Z",
    "RRULE:FREQ=MONTHLY;BYDAY=-1FR;UNTIL=20270101T000000Z", "END:VEVENT",
    "END:VCALENDAR", ""])


def window():
    return datetime(2026, 11, 1, tzinfo=TZ), datetime(2027, 1, 31, tzinfo=TZ)


class Ics(unittest.TestCase):
    def setUp(self):
        self.evs = ics_source.raw_events("Uni", FEED, *window(), TZ)
        self.by = {}
        for e in self.evs:
            self.by.setdefault(e["title"], []).append(e)

    def starts(self, title):
        return [datetime.fromtimestamp(e["start_ts"], TZ).strftime("%a %d %H:%M") for e in self.by[title]]

    def test_weekly_rule_with_exdate_and_moved_occurrence(self):
        self.assertEqual(self.starts("Statistics, lecture"),
                         ["Mon 02 09:00", "Wed 11 09:00", "Mon 16 09:00", "Wed 18 09:00"])
        self.assertEqual(self.starts("Statistics, lecture (moved)"), ["Mon 09 11:00"])
        self.assertEqual(self.by["Statistics, lecture"][0]["location"], "Room 2.1")

    def test_all_day_folding_and_windows_zone(self):
        trip = self.by["Trip"][0]
        self.assertTrue(trip["all_day"])
        self.assertEqual(trip["notes"], "line one\nline two")
        end = datetime.fromtimestamp(trip["end_ts"], TZ)
        self.assertEqual((end.day, end.hour), (7, 23))           # like EventKit: 23:59:59 of the last day
        call = self.by["Call"][0]
        self.assertEqual(datetime.fromtimestamp(call["start_ts"], TZ).hour, 17)
        self.assertEqual(call["end_ts"] - call["start_ts"], 1800)

    def test_cancelled_is_dropped_and_monthly_last_friday(self):
        self.assertNotIn("Cancelled thing", self.by)
        self.assertEqual([s[:6] for s in self.starts("Review")], ["Fri 27", "Fri 25"])

    def test_same_shape_as_the_apple_export(self):
        rec = export_calendar.shape_event(self.by["Call"][0], TZ)
        self.assertEqual(set(rec), {"id", "title", "start", "end", "all_day", "calendar", "account", "location", "notes"})
        self.assertEqual((rec["start"], rec["calendar"], rec["account"]), ("2026-11-05T17:00+01:00", "Uni", "ics"))

    def test_feed_file_and_local_path(self):
        with tempfile.TemporaryDirectory() as t:
            ics = Path(t, "uni.ics")
            ics.write_text(FEED)
            lst = Path(t, "feeds.txt")
            lst.write_text(f"# comment\nUni | {ics}\n\nbroken line\n")
            feeds = ics_source.read_feeds(lst)
            self.assertEqual(feeds, [("Uni", str(ics))])
            evs, cals = ics_source.read_ics(feeds, *window())
        self.assertEqual(cals[0]["title"], "Uni")
        self.assertEqual(len(evs), len(self.evs))

    def test_runaway_rule_is_capped(self):
        feed = FEED.replace("RRULE:FREQ=WEEKLY;BYDAY=MO,WE;COUNT=6", "RRULE:FREQ=DAILY")
        evs = ics_source.raw_events("Uni", feed, datetime(2026, 11, 1, tzinfo=TZ), datetime(2036, 1, 1, tzinfo=TZ), TZ)
        self.assertLessEqual(len([e for e in evs if e["title"].startswith("Statistics")]), ics_source.MAX_INSTANCES + 1)


if __name__ == "__main__":
    unittest.main()


class PluginSource(unittest.TestCase):
    """A plugin's CALENDAR_SOURCES entry is read like the built-in sources (plugins/_calendar_example.py)."""

    def setUp(self):
        import importlib.util
        import os
        import plugins_load
        self.tmp = tempfile.TemporaryDirectory()
        csv = Path(self.tmp.name) / "c.csv"
        csv.write_text("title,start,end,location\nSync,2026-12-07 10:00,2026-12-07 10:30,Room 4\n"
                       "Trip,2026-12-09,2026-12-10,Lisbon\nOld,2025-01-01 09:00,2025-01-01 10:00,\n")
        self.env = {k: os.environ.get(k) for k in ("PM_CSV_CALENDAR", "PM_CALENDAR_SOURCES")}
        os.environ.update(PM_CSV_CALENDAR=str(csv), PM_CALENDAR_SOURCES="csv")
        spec = importlib.util.spec_from_file_location("pm_plugin_csv_test", ROOT / "plugins/_calendar_example.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.saved, plugins_load._cache = plugins_load._cache, [mod]

    def tearDown(self):
        import os
        import plugins_load
        plugins_load._cache = self.saved
        for k, v in self.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.tmp.cleanup()

    def test_csv_plugin_events_shape_like_the_others(self):
        now = datetime(2026, 12, 5, 12, tzinfo=TZ)
        events, cals = export_calendar.read_sources(now - timedelta(days=1), now + timedelta(days=30))
        out = export_calendar.build_payload(events, cals, now, now, now + timedelta(days=30))["events"]
        self.assertEqual([e["title"] for e in out], ["Sync", "Trip"])           # "Old" is outside the window
        self.assertEqual((out[0]["start"], out[0]["end"], out[0]["calendar"]), ("2026-12-07T10:00+01:00", "2026-12-07T10:30+01:00", "CSV"))
        self.assertEqual((out[1]["start"], out[1]["end"], out[1]["all_day"]), ("2026-12-09", "2026-12-10", True))
        self.assertEqual(cals[0]["writable"], False)

    def test_unknown_source_names_the_fix(self):
        import os
        os.environ["PM_CALENDAR_SOURCES"] = "nosuch"
        now = datetime(2026, 12, 5, 12, tzinfo=TZ)
        with self.assertRaises(export_calendar.ExportError) as cm:
            export_calendar.read_sources(now, now + timedelta(days=1))
        self.assertIn("CALENDAR_SOURCES", str(cm.exception))
