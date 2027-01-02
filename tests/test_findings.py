"""What stands out: says something only when the data supports it, and says the right thing."""
import unittest
from datetime import date, datetime, timedelta

from deepwork.insights import findings

TODAY = date(2027, 1, 2)                                   # a Saturday


def at(days_ago, hour=10, mins=60, pauses=2, rating=None, first=None):
    d = TODAY - timedelta(days=days_ago)
    return (datetime(d.year, d.month, d.day, hour), mins * 60, pauses, rating, first * 60 if first else None)


def days(rows):
    out = {}
    for r in rows:
        out[r[0].date()] = out.get(r[0].date(), 0) + r[1]
    return out


def said(rows, by_day=None):
    return [f[1] for f in findings(sorted(rows), by_day if by_day is not None else days(rows), TODAY)]


class Findings(unittest.TestCase):
    def has(self, text, lines):
        self.assertTrue(any(text in l for l in lines), lines)

    def lacks(self, text, lines):
        self.assertFalse(any(text in l for l in lines), lines)

    def test_says_nothing_without_enough_data(self):
        self.assertEqual(findings([], {}, TODAY), [])
        self.assertEqual(said([at(1), at(2), at(3)]), [])

    def test_pausing_more_and_less(self):
        rows = [at(n, pauses=8 if n < 14 else 3) for n in range(1, 40)]
        self.has("pausing more: 8.0 times an hour", said(rows))
        self.has("pausing less: 3.0", said([at(n, pauses=3 if n < 14 else 8) for n in range(1, 40)]))
        self.lacks("pausing", said([at(n, pauses=4) for n in range(1, 40)]))             # steady: nothing to say

    def test_first_pause(self):
        f = findings([at(n, first=8) for n in range(1, 20)], {}, TODAY)
        self.assertIn("after 8 minutes", f[0][1])
        self.assertIn("Aim for 10", f[0][2])
        self.lacks("first pause", said([at(n, first=40) for n in range(1, 20)]))

    def test_early_starts(self):
        rows = [at(n, hour=8 if n % 2 else 14, mins=240 if n % 2 else 120) for n in range(1, 31)]
        self.has("Early starts make longer days: 4h 00m against 2h 00m", said(rows))
        self.lacks("Early starts", said([at(n, hour=8 if n % 2 else 14, mins=120) for n in range(1, 31)]))

    def test_time_of_day(self):
        rows = [at(n, hour=9, pauses=2) for n in range(1, 12)] + [at(n, hour=19, pauses=7) for n in range(1, 12)]
        self.has("steadiest in the morning: 2.0", said(rows))

    def test_quiet_weekday_counts_days_off(self):
        rows = [at(n) for n in range(1, 50) if (TODAY - timedelta(days=n)).weekday() != 4]
        self.has("Fridays are your quietest: 0m", said(rows))
        self.assertFalse([f for f in findings(sorted(rows), days(rows), TODAY, rest={4}) if "quietest" in f[1]])      # a rest day is meant to be

    def test_weekly_volume_uses_whole_weeks(self):
        rows = [at(n, mins=120 if n <= 33 else 60) for n in range(1, 62)]
        self.has("doing more", said(rows))
        self.lacks("doing", said([at(n, mins=60) for n in range(1, 62)]))

    def test_worth_changing_comes_first(self):
        rows = [at(n, pauses=8 if n < 14 else 3, first=6) for n in range(1, 40)]
        moods = [f[0] for f in findings(sorted(rows), days(rows), TODAY)]
        self.assertEqual(moods, sorted(moods, key=["watch", "note", "good"].index))


if __name__ == "__main__":
    unittest.main()
