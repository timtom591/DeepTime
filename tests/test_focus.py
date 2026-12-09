"""Tests for focus tools (no UI)."""
import random
import unittest
from datetime import datetime, timedelta

from deepwork.focus import (parse_ics, parse_app_list, parse_schedule, due_items, next_due, badge_metrics,
                            earned_badges, make_samples, running_processes)

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART;TZID=Europe/London:20261207T100000
DTEND;TZID=Europe/London:20261207T110000
RRULE:FREQ=WEEKLY;COUNT=4;BYDAY=MO,WE
EXDATE;TZID=Europe/London:20261209T100000
SUMMARY:EC2C1 Lecture\\, OLD.1.18
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20261210
SUMMARY:All day thing
END:VEVENT
BEGIN:VEVENT
DTSTART:20261211T140000
DURATION:PT1H30M
SUMMARY:MA221 class with a very long title that is folded
  onto the next line
END:VEVENT
BEGIN:VEVENT
DTSTART:20261212T090000
DTEND:20261212T100000
STATUS:CANCELLED
SUMMARY:Cancelled
END:VEVENT
END:VCALENDAR
"""


class FocusTests(unittest.TestCase):
    def test_parse_ics(self):
        ev = parse_ics(ICS)
        names = [e[2] for e in ev]
        lect = [e for e in ev if e[2].startswith("EC2C1")]
        self.assertEqual([e[0] for e in lect], [datetime(2026, 12, 7, 10), datetime(2026, 12, 14, 10),
                                                datetime(2026, 12, 16, 10)])   # 4 by COUNT, one excluded
        self.assertEqual(lect[0][2], "EC2C1 Lecture, OLD.1.18")
        cls = [e for e in ev if e[2].startswith("MA221")][0]
        self.assertEqual(cls[1] - cls[0], timedelta(hours=1, minutes=30))
        self.assertIn("folded onto the next line", cls[2])
        self.assertNotIn("All day thing", names)
        self.assertNotIn("Cancelled", names)

    def test_parse_app_list(self):
        self.assertEqual(parse_app_list("Discord, steam.exe;  chrome discord"), ["discord.exe", "steam.exe", "chrome.exe"])
        self.assertEqual(parse_app_list(""), [])

    def test_schedule(self):
        items = parse_schedule('[{"days": [0,1,2,3,4,5,6], "time": "9:30", "tag": "MA221", "minutes": 50},'
                               ' {"days": [6], "time": "25:00"}, "junk"]')
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["time"], "09:30")
        d = datetime(2026, 12, 9)
        self.assertEqual(len(due_items(items, d.replace(hour=9, minute=29, second=50), d.replace(hour=9, minute=30, second=5))), 1)
        self.assertEqual(due_items(items, d.replace(hour=9, minute=30, second=5), d.replace(hour=9, minute=30, second=25)), [])
        t, it = next_due(items, d.replace(hour=10))
        self.assertEqual(t, datetime(2026, 12, 10, 9, 30))

    def test_badges(self):
        base = datetime(2026, 12, 1, 6, 30)
        ss = [(base + timedelta(days=i), 3700, "X", 5 if i == 2 else None, i, 0, None) for i in range(7)]
        m = badge_metrics(ss, week_goal_s=6 * 3600)
        self.assertEqual(m["streak"], 7)
        self.assertEqual((m["early"], m["five"], m["goal"]), (1, 1, 1))
        ids = {b[0] for b in earned_badges(m)}
        self.assertTrue({"first", "st3", "st7", "early", "five", "clean60", "goal"} <= ids)
        self.assertNotIn("s10", ids)

    def test_samples_in_range(self):
        for kind in ("white", "brown", "pink", "rain"):
            s = make_samples(kind, 5000, random.Random(1))
            self.assertLessEqual(max(abs(v) for v in s), 1.0 + 1e-9)

    def test_running_processes_names_only(self):
        import os
        procs = running_processes()
        self.assertIn(os.getpid(), procs)
        self.assertTrue(procs[os.getpid()].endswith(".exe"))


if __name__ == "__main__":
    unittest.main()
