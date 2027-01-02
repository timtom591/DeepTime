"""Tests for the pure stats core (deepwork/insights.py): no window, plain data in and out."""
import unittest
from datetime import date, datetime, timedelta

from deepwork.insights import (week_progress, streaks, best_window, weekly_rhythm, rating_by_length, pauses_by_week,
                               first_starts, personal_records, length_bucket, LENGTH_NAMES)

WED = date(2026, 12, 9)                                   # a Wednesday


def sess(start, minutes, tag="X", rating=None, sid=1, pauses=0):
    return (start, minutes * 60, tag, rating, sid, pauses, None)


class InsightsTests(unittest.TestCase):
    def test_week_progress(self):
        by_day = {date(2026, 12, 7): 3 * 3600, date(2026, 12, 8): 2 * 3600, date(2026, 12, 6): 9 * 3600}  # Sun = last week
        wp = week_progress(by_day, WED, goal=20 * 3600)
        self.assertEqual(wp["total"], 5 * 3600)
        self.assertEqual(wp["days_in"], 3)
        self.assertAlmostEqual(wp["pace"], 5 * 3600 + 2.5 * 3600 * 5)       # Mon+Tue average for each day left
        self.assertAlmostEqual(wp["need_per_day"], 15 * 3600 / 5)        # Wed-Sun
        self.assertIsNone(week_progress(by_day, WED)["frac"])

    def test_streaks(self):
        by_day = {WED - timedelta(days=i): 3600 for i in range(1, 4)}   # Sun, Mon, Tue
        by_day[WED - timedelta(days=6)] = 3600                           # an older single day
        cur, best, end = streaks(by_day, WED, 3600)
        self.assertEqual((cur, best, end), (3, 3, WED - timedelta(days=1)))   # today not done yet: streak still alive
        by_day[WED] = 4000
        self.assertEqual(streaks(by_day, WED, 3600)[:2], (4, 4))

    def test_best_window_and_rhythm(self):
        iv = [(datetime(2026, 12, 7, 10), datetime(2026, 12, 7, 12), "X"),
              (datetime(2026, 12, 8, 15), datetime(2026, 12, 8, 15, 30), "X")]
        hours, bh, share = best_window(iv, datetime(2026, 12, 1))
        self.assertEqual(bh, 10)
        self.assertAlmostEqual(share, 2 / 2.5)
        sums, avg = weekly_rhythm(iv, datetime(2026, 12, 1), date(2026, 12, 1), 14)   # two Mondays in the period
        self.assertEqual(sums[(0, 10)], 3600)
        self.assertEqual(avg[(0, 10)], 1800)

    def test_rating_by_length(self):
        rated = [sess(datetime(2026, 12, 1, 9), 50, rating=5), sess(datetime(2026, 12, 2, 9), 55, rating=4),
                 sess(datetime(2026, 12, 3, 9), 100, rating=2), sess(datetime(2026, 12, 4, 9), 110, rating=3)]
        self.assertIsNone(rating_by_length(rated)[1])                     # two sessions each: no claim yet
        groups, best = rating_by_length(rated * 2)
        self.assertEqual(LENGTH_NAMES[best], "45–60m")
        self.assertEqual(length_bucket(10), 0)

    def test_pauses_and_first_starts(self):
        rows = [(datetime(2026, 12, 8, 9), 3600, 300, 2), (datetime(2026, 12, 1, 9), 1800, 0, 0)]
        weeks, agg = pauses_by_week(rows, date(2026, 11, 30), WED)
        self.assertEqual(weeks, [date(2026, 11, 30), date(2026, 12, 7)])
        self.assertEqual(agg[date(2026, 12, 7)], [3600, 300, 2])
        ss = [sess(datetime(2026, 12, 8, 14), 30), sess(datetime(2026, 12, 8, 9, 30), 30), sess(datetime(2026, 11, 1, 7), 30)]
        self.assertEqual(first_starts(ss, datetime(2026, 12, 1)), {date(2026, 12, 8): 9.5})

    def test_interruption_summary(self):
        from deepwork.insights import interruption_summary
        rows = [(datetime(2026, 12, 8, 9), "pause", None, 120), (datetime(2026, 12, 8, 10), "break", 300, 290),
                (datetime(2026, 12, 8, 11), "break", 300, 420)]
        s = interruption_summary(rows)
        self.assertEqual((s["pauses"], s["breaks"], s["over"], s["over_s"]), (1, 2, 1, 120))

    def test_pace_curves(self):
        from deepwork.insights import cumulative_curve, usual_curve, pace_verdict
        d = date(2026, 12, 9)
        iv = [(datetime(2026, 12, 9, 9), datetime(2026, 12, 9, 10), "X"),
              (datetime(2026, 12, 8, 8), datetime(2026, 12, 8, 10), "X"),
              (datetime(2026, 12, 7, 9), datetime(2026, 12, 7, 9, 30), "X")]
        cur = cumulative_curve(iv, d, 60, until=datetime(2026, 12, 9, 9, 30))
        self.assertEqual(len(cur), 25)
        self.assertEqual((cur[9], cur[10]), (0.0, 1800.0))               # 09:00 nothing yet, 10:00 point = now (09:30)
        self.assertIsNone(cur[12])                                        # the future
        usual, n = usual_curve(iv, [date(2026, 12, 8), date(2026, 12, 7), date(2026, 12, 6)], 60)
        self.assertEqual(n, 2)                                            # the empty day doesn't count
        self.assertEqual(usual[10], (7200 + 1800) / 2)
        self.assertEqual(pace_verdict(3000, 2000)[0], "above")
        self.assertEqual(pace_verdict(2000, 3000)[0], "below")
        self.assertEqual(pace_verdict(2000, 2300)[0], "on")

    def test_unfinished_today_helpers(self):
        from deepwork.insights import finished_days, studied_denominator, so_far_on, weekly_rhythm
        mon, tue, wed = date(2026, 12, 7), date(2026, 12, 8), WED
        self.assertEqual(finished_days([mon, tue, wed], wed), [mon, tue])
        self.assertEqual(finished_days([mon], mon), [mon])                    # Monday: today stands in
        by_day = {mon: 3600, tue: 3600}
        self.assertEqual(studied_denominator([mon, tue, wed], by_day, wed), 2)  # not studied today yet
        by_day[wed] = 600
        self.assertEqual(studied_denominator([mon, tue, wed], by_day, wed), 3)  # studied today: it counts
        iv = [(datetime(2026, 12, 2, 9), datetime(2026, 12, 2, 12), "X")]    # last Wednesday 09:00-12:00
        self.assertEqual(so_far_on(iv, date(2026, 12, 2), datetime(2026, 12, 9, 10, 30)), 1.5 * 3600)
        iv2 = [(datetime(2026, 12, 9, 9), datetime(2026, 12, 9, 10), "X"), (datetime(2026, 12, 2, 9), datetime(2026, 12, 2, 10), "X")]
        _, avg = weekly_rhythm(iv2, datetime(2026, 12, 1), date(2026, 12, 1), 9, today=WED)
        self.assertEqual(avg[(2, 9)], 3600)                                  # today's Wednesday left out entirely

    def test_streak_rest_days(self):
        from deepwork.insights import streaks
        mon = date(2026, 12, 7)
        days = {mon + timedelta(days=i): 7200 for i in range(6)}            # Mon-Sat met, Sunday off
        days[mon + timedelta(days=7)] = 7200                                  # and the next Monday
        today = mon + timedelta(days=7)
        self.assertEqual(streaks(days, today, 3600)[:2], (1, 6))             # without rest days Sunday breaks it
        self.assertEqual(streaks(days, today, 3600, rest={6})[:2], (7, 7))    # Sunday as a rest day: kept

    def test_streak_with_goal_history(self):
        from deepwork.insights import goal_on, streaks
        mon, tue, wed = date(2026, 12, 7), date(2026, 12, 8), WED
        hist = [(None, 4 * 3600), (wed, 6 * 3600)]                 # 4h goal, raised to 6h on Wednesday
        self.assertEqual(goal_on(hist, mon), 4 * 3600)
        self.assertEqual(goal_on(hist, wed), 6 * 3600)
        by_day = {mon: 4.5 * 3600, tue: 4.2 * 3600, wed: 6.5 * 3600}
        cur, best, _ = streaks(by_day, wed, lambda d: goal_on(hist, d))
        self.assertEqual((cur, best), (3, 3))                       # Mon-Tue met the old 4h goal, Wed the new 6h
        self.assertEqual(streaks(by_day, wed, 6 * 3600)[:2], (1, 1))   # judged by today's goal alone: just Wed
        self.assertIsNone(goal_on([(None, 3600), (tue, 0)], wed))     # goal removed

    def test_calendar_review_fixes(self):
        from deepwork.focus import parse_ics
        ics = "\n".join([
            "BEGIN:VCALENDAR",
            "BEGIN:VEVENT", "UID:lec1", "DTSTART:20261201T100000", "DTEND:20261201T110000",
            "RRULE:FREQ=WEEKLY;COUNT=3", "SUMMARY:Lecture", "END:VEVENT",
            "BEGIN:VEVENT", "UID:lec1", "RECURRENCE-ID:20261208T100000", "DTSTART:20261208T140000",
            "DTEND:20261208T150000", "SUMMARY:Lecture (moved)", "END:VEVENT",
            "BEGIN:VEVENT", "UID:m1", "DTSTART:20261215T090000", "DTEND:20261215T093000",
            "RRULE:FREQ=MONTHLY;COUNT=3", "SUMMARY:Monthly", "END:VEVENT",
            "END:VCALENDAR"])
        evs = parse_ics(ics)
        lectures = [(s.strftime("%d %H"), name) for s, _, name in evs if name.startswith("Lecture")]
        self.assertEqual(lectures, [("01 10", "Lecture"), ("08 14", "Lecture (moved)"), ("15 10", "Lecture")])
        self.assertEqual(len([e for e in evs if e[2] == "Monthly"]), 3)

    def test_session_segments(self):
        from deepwork.insights import session_segments, segment_counts
        t = lambda m: (datetime(2026, 12, 9, 9) + timedelta(minutes=m)).isoformat()
        ev = [(t(0), "start", None), (t(20), "pause", None), (t(30), "resume", None),
              (t(50), "gap", 300), (t(60), "pause", 600), (t(70), "resume", None), (t(90), "stop", None)]
        segs = [(k, a / 60, b / 60) for k, a, b in session_segments(ev)]
        self.assertEqual(segs, [("focus", 0, 20), ("pause", 20, 30), ("focus", 30, 45), ("sleep", 45, 50),
                                ("focus", 50, 60), ("break", 60, 70), ("focus", 70, 90)])
        self.assertEqual(segment_counts(session_segments(ev))[:4:2], (1, 1))
        # sleep inside a pause is sleep, not pause
        ev2 = [(t(0), "start", None), (t(10), "pause", None), (t(40), "gap", 1200), (t(41), "resume", None), (t(60), "stop", None)]
        segs2 = [(k, round(a / 60), round(b / 60)) for k, a, b in session_segments(ev2)]
        self.assertEqual(segs2, [("focus", 0, 10), ("pause", 10, 20), ("sleep", 20, 40), ("pause", 40, 41), ("focus", 41, 60)])

    def test_personal_records(self):
        ss = [sess(datetime(2026, 12, 1, 9), 120, pauses=2), sess(datetime(2026, 12, 1, 14), 60),
              sess(datetime(2026, 12, 8, 6, 45), 30)]
        by_day = {date(2026, 12, 1): 180 * 60, date(2026, 12, 8): 30 * 60}
        r = personal_records(ss, by_day)
        self.assertEqual(r["longest"][1], 120 * 60)
        self.assertEqual(r["longest_clean"][1], 60 * 60)                    # the 2h one had pauses
        self.assertEqual(r["best_day"], (date(2026, 12, 1), 180 * 60))
        self.assertEqual(r["most_sessions"], (date(2026, 12, 1), 2))
        self.assertEqual(r["earliest"][0].hour, 6)
        self.assertEqual(r["best_month"][0], date(2026, 12, 1))


if __name__ == "__main__":
    unittest.main()
