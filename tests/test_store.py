import tempfile
import unittest
from datetime import datetime, date, timedelta
from pathlib import Path

import sqlite3

from deepwork.store import Store
from deepwork.plan import todays_plan
from deepwork.util import (parse_duration, bar_color, clean_tag, now_iso, split, deadline_status, week_pace,
                           mix, stars, decreasing_weighted_avg)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def timed(self, start, mins, label=None, pause=False):
        """A timer session; with pause=True it has a 5-minute pause after 10 minutes."""
        ev, end = [(now_iso(start), "start", 0.0, None)], start + timedelta(minutes=mins)
        if pause:
            ev += [(now_iso(start + timedelta(minutes=10)), "pause", 600.0, None),
                   (now_iso(start + timedelta(minutes=15)), "resume", 600.0, None)]
            end += timedelta(minutes=5)
        ev.append((now_iso(end), "stop", mins * 60.0, None))
        return self.s.save_session(dict(start_ts=now_iso(start), end_ts=now_iso(end), duration_s=mins * 60,
                                        paused_s=300 if pause else 0, mode="timer", completed=1,
                                        status="done", label=label), ev, [])

    def focused(self):
        return sum((b - a).total_seconds() for a, b, _ in self.s.intervals())

    def test_intervals_exclude_pauses(self):
        self.timed(datetime(2026, 11, 2, 9), 60, "A", pause=True)
        self.assertAlmostEqual(self.focused(), 3600, delta=1)

    def test_manual_add_edit_delete(self):
        sid = self.s.add_manual(datetime(2026, 11, 3, 14), 5400, "MA221", 4, "problem set")
        r = self.s.get_session(sid)
        self.assertEqual((r["duration_s"], r["manual"], r["note"], r["label"]), (5400, 1, "problem set", "MA221"))
        self.assertIn("MA221", self.s.tags())
        self.assertAlmostEqual(self.focused(), 5400, delta=1)
        self.s.edit_session(sid, "EC2A1", 5, "moved", start=datetime(2026, 11, 3, 15))
        r = self.s.get_session(sid)
        self.assertTrue(r["start_ts"].startswith("2026-11-03T15:00"))
        self.assertEqual((r["duration_s"], r["label"], r["focus_rating"]), (5400, "EC2A1", 5))
        self.s.edit_session(sid, "EC2A1", 5, "shorter", focus_s=1800)
        self.assertEqual(self.s.get_session(sid)["duration_s"], 1800)
        self.assertAlmostEqual(self.focused(), 1800, delta=1)
        self.s.edit_session(sid, "EC2A1", 3.5, "half star")
        self.assertEqual(self.s.get_session(sid)["focus_rating"], 3.5)
        self.s.edit_session(sid, None, None, None)              # details only, times untouched
        self.assertEqual(self.s.get_session(sid)["duration_s"], 1800)
        self.s.delete_session(sid)
        self.assertIsNone(self.s.get_session(sid))
        self.assertEqual(self.s.c.execute("SELECT COUNT(*) FROM events").fetchone()[0], 0)

    def test_overlaps_and_manual_spans(self):
        a = self.timed(datetime(2026, 11, 29, 15), 47, "EC2C1")
        m = self.s.add_manual(datetime(2026, 11, 29, 15, 22), 300, "EC2C1")
        clash = self.s.overlapping(datetime(2026, 11, 29, 15, 22), datetime(2026, 11, 29, 15, 27), exclude=m)
        self.assertEqual([c[0] for c in clash], [a])
        self.assertEqual(self.s.overlapping(datetime(2026, 11, 29, 16), datetime(2026, 11, 29, 17)), [])
        spans = self.s.manual_spans(datetime(2026, 11, 29).date())
        self.assertEqual([(x.hour, x.minute, y.minute, t) for x, y, t in spans], [(15, 22, 27, "EC2C1")])

    def test_edit_keeps_pauses_when_times_unchanged(self):
        sid = self.timed(datetime(2026, 11, 4, 9), 60, "A", pause=True)
        self.s.edit_session(sid, "B", 3, "note only")
        self.assertEqual(self.s.get_session(sid)["pause_count"] or 0, 0)   # untouched column
        self.assertEqual(self.s.c.execute("SELECT COUNT(*) FROM events WHERE session_id=?", (sid,)).fetchone()[0], 4)

    def test_tags_rename_merge_remove(self):
        self.timed(datetime(2026, 11, 5, 9), 30, "old")
        self.timed(datetime(2026, 11, 5, 11), 30, "keep")
        self.s.set_goal("old", "week", 3600)
        self.s.rename_tag("old", "new")
        self.assertEqual(set(self.s.stat_tags()), {"new", "keep"})
        self.assertIn(("new", "week"), self.s.goals())
        self.s.rename_tag("new", "keep")                        # merge
        self.assertEqual(self.s.stat_tags(), ["keep"])
        self.s.remove_tag("keep")
        self.assertNotIn("keep", self.s.tags())
        self.assertEqual(self.s.stat_tags(), ["keep"])          # history stays

    def test_goals(self):
        self.s.set_goal("", "day", 4 * 3600)
        self.s.set_goal("MA221", "week", 6 * 3600)
        self.assertEqual(self.s.goals(), {("", "day"): 14400, ("MA221", "week"): 21600})
        self.s.set_goal("", "day", None)
        self.assertNotIn(("", "day"), self.s.goals())

    def test_settings_roundtrip(self):
        self.s.set("current_tag", "EC2A1")
        again = Store(self.s.path)
        self.assertEqual(again.get("current_tag"), "EC2A1")
        again.close()

    def test_export(self):
        self.timed(datetime(2026, 11, 6, 9), 45, "A")
        out = self.s.export_csv(Path(self.tmp.name) / "export")
        self.assertFalse((out / "samples.csv").exists())
        for t in ("sessions", "events", "tags", "goals", "deadlines"):
            self.assertTrue((out / f"{t}.csv").exists(), t)
        self.assertIn("duration_s", (out / "sessions.csv").read_text(encoding="utf-8-sig").splitlines()[0])

    def test_old_schema_migrates(self):
        p = Path(self.tmp.name) / "old.db"
        c = sqlite3.connect(p)
        c.execute("CREATE TABLE sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, start_ts TEXT NOT NULL, "
                  "end_ts TEXT NOT NULL, duration_s INTEGER NOT NULL, paused_s INTEGER NOT NULL DEFAULT 0, "
                  "mode TEXT NOT NULL, planned_s INTEGER, completed INTEGER NOT NULL, label TEXT)")
        c.execute("INSERT INTO sessions (start_ts, end_ts, duration_s, mode, completed, label) "
                  "VALUES ('2026-11-01T09:00:00', '2026-11-01T10:00:00', 3600, 'timer', 1, 'legacy')")
        c.commit()
        c.close()
        s = Store(p)
        cols = {r[1] for r in s.c.execute("PRAGMA table_info(sessions)")}
        self.assertTrue({"note", "manual", "edited_ts"} <= cols)
        self.assertIn("legacy", s.tags())
        s.close()


    def test_avg_uses_last_ten_newest_five_double(self):
        base = datetime(2026, 11, 1, 9)
        for i in range(2):                                      # old, should be ignored
            self.timed(base + timedelta(days=i), 120)
        for i in range(5):                                      # sessions 6-10 back
            self.timed(base + timedelta(days=2 + i), 30)
        for i in range(5):                                      # newest 5
            self.timed(base + timedelta(days=7 + i), 60)
        # newest five (60m) get weights 10..6, the five before (30m) 5..1, out of 55
        self.assertAlmostEqual(self.s.avg_duration(), (40 * 60 + 15 * 30) / 55 * 60)
        self.assertAlmostEqual(self.s.avg_duration(weighting="equal"), 45 * 60)

    def test_total_between_and_plan(self):
        self.timed(datetime(2026, 11, 30, 9), 120, "MA221")      # Monday: counts towards this week
        self.timed(datetime(2026, 12, 2, 9), 30, "MA221")        # today (Wednesday)
        self.assertEqual(self.s.total_between(date(2026, 11, 30), date(2026, 12, 1), "MA221"), 7200)
        self.assertEqual(self.s.total_between(date(2026, 12, 2), date(2026, 12, 1)), 0)
        self.s.set_goal("MA221", "week", 12 * 3600)
        self.s.set_goal("", "day", 3 * 3600)
        self.s.set_deadline("EC2A1", 10 * 3600, date(2026, 12, 11), date(2026, 12, 1))
        plan = {p["tag"]: p for p in todays_plan(self.s, date(2026, 12, 2))}
        self.assertEqual(list(plan)[0], None)                             # overall first
        self.assertEqual((plan[None]["need"], plan[None]["left"]), (3 * 3600, 2.5 * 3600))   # daily goal 3h, 30m done
        self.assertAlmostEqual(plan["MA221"]["need"], 2 * 3600)          # pace 10h / 5 days fits inside 3h
        self.assertAlmostEqual(plan["MA221"]["left"], 1.5 * 3600)
        self.assertAlmostEqual(plan["EC2A1"]["need"], 3600)              # deadline pace 10h / 10 days
        self.assertIsNone(plan[None]["note"])
        # a weekly goal far beyond the daily goal: the plan is scaled to 3h and a note explains
        self.s.set_goal("MA221", "week", 40 * 3600)
        plan = {p["tag"]: p for p in todays_plan(self.s, date(2026, 12, 2))}
        self.assertAlmostEqual(plan["MA221"]["need"] + plan["EC2A1"]["need"], 3 * 3600)
        self.assertAlmostEqual(sum(p["left"] for t, p in plan.items() if t), plan[None]["left"])
        self.assertIsNotNone(plan[None]["note"])

    def test_focus_paused(self):
        a = self.timed(datetime(2026, 12, 1, 9), 60, "X")
        self.s.update(a, paused_s=600)
        self.s.add_manual(datetime(2026, 12, 1, 12), 1800, "X")
        self.assertEqual(self.s.focus_paused(date(2026, 12, 1)), (3600, 600))      # hand-added excluded
        self.assertEqual(self.s.focus_paused(date(2026, 12, 2)), (0, 0))

    def test_calendar_store(self):
        self.s.replace_calendar([(datetime(2026, 12, 7, 10), datetime(2026, 12, 7, 11), "Lecture"),
                                 (datetime(2026, 12, 7, 14), datetime(2026, 12, 7, 15), "Class")])
        self.assertEqual(self.s.calendar_count(), 2)
        got = self.s.calendar_between(datetime(2026, 12, 7, 10, 30), datetime(2026, 12, 7, 12))
        self.assertEqual([g[2] for g in got], ["Lecture"])
        self.s.replace_calendar([])
        self.assertEqual(self.s.calendar_count(), 0)

    def test_trash_restore_search(self):
        a = self.timed(datetime(2026, 12, 1, 9), 60, "X")
        self.s.update(a, note="problem set 4")
        self.timed(datetime(2026, 12, 1, 11), 30, "Y")
        self.assertEqual(self.s.total(), 90 * 60)
        self.s.trash_session(a)
        self.assertEqual(self.s.total(), 30 * 60)                       # trashed sessions stop counting
        self.assertEqual([r[0] for r in self.s.trashed()], [a])
        self.assertEqual(self.s.search_sessions("problem"), [])
        self.s.restore_session(a)
        self.assertEqual(self.s.total(), 90 * 60)
        self.assertEqual([r[0] for r in self.s.search_sessions("PROBLEM")], [a])   # case-insensitive
        self.assertEqual(len(self.s.search_sessions("y")), 1)               # tags too
        self.s.trash_session(a)
        self.s.empty_trash()
        self.assertEqual(self.s.trashed(), [])
        self.assertEqual(self.s.total(), 30 * 60)

    def test_search_is_literal(self):
        a = self.timed(datetime(2026, 12, 1, 9), 60, "X")
        self.s.update(a, note="50% done")
        b = self.timed(datetime(2026, 12, 1, 11), 30, "X")
        self.s.update(b, note="reading")
        self.assertEqual([r[0] for r in self.s.search_sessions("50%")], [a])
        self.assertEqual(self.s.search_sessions("_"), [])

    def test_interruptions(self):
        from deepwork.util import now_iso
        t = datetime(2026, 12, 8, 9)
        at = lambda m: now_iso(t + timedelta(minutes=m))
        ev = [(at(0), "start", 0.0, None), (at(20), "pause", 1200.0, None), (at(23), "resume", 1200.0, None),
              (at(40), "pause", 2220.0, 300), (at(47), "resume", 2220.0, None), (at(60), "stop", 3000.0, None)]
        self.s.save_session(dict(start_ts=at(0), end_ts=at(60), duration_s=3000, paused_s=600, pause_count=2, mode="timer",
                                 completed=1, status="done", label="X"), ev, [])
        rows = self.s.interruptions(t.date())
        self.assertEqual([(r[1], r[2], r[3]) for r in rows], [("pause", None, 180.0), ("break", 300, 420.0)])

    def test_avg_per_tag(self):
        for i in range(5):
            self.timed(datetime(2026, 12, 1 + i, 9), 90, "LONG")
        for i in range(6):
            self.timed(datetime(2026, 12, 1 + i, 14), 30, "SHORT")
        self.assertAlmostEqual(self.s.avg_duration(weighting="equal", tag="LONG", min_count=5), 90 * 60)
        self.assertIsNone(self.s.avg_duration(tag="LONG", min_count=6))       # not enough of its own yet

    def test_export_neutralises_formulas(self):
        import csv
        self.s.add_manual(datetime(2026, 12, 1, 9), 3600, "X", note="=1+1")
        out = self.s.export_csv(Path(self.tmp.name) / "exp")
        rows = list(csv.reader(open(out / "sessions.csv", encoding="utf-8-sig")))
        self.assertIn("'=1+1", [c for r in rows for c in r])

    def test_damaged_file_and_restore(self):
        self.s.daily_backup()
        path = self.s.path
        self.s.close()
        data = bytearray(path.read_bytes()); data[4096:6144] = b"\xff" * 2048; path.write_bytes(bytes(data))
        s = Store(path)
        self.assertFalse(s.healthy)
        backups = s.healthy_backups()
        self.assertTrue(backups)
        s.restore(backups[0])
        self.assertTrue(s.healthy)
        self.assertTrue(list(path.parent.glob("deepwork-damaged-*.db")))
        self.s = s

    def test_pause_points(self):
        now = datetime(2026, 12, 1, 9)
        ev = [(now.isoformat(), "start", 0.0, None), ((now + timedelta(minutes=25)).isoformat(), "pause", 1500.0, None),
              ((now + timedelta(minutes=30)).isoformat(), "resume", 1500.0, None),
              ((now + timedelta(minutes=70)).isoformat(), "pause", 3900.0, 300),
              ((now + timedelta(minutes=75)).isoformat(), "resume", 3900.0, None),
              ((now + timedelta(minutes=90)).isoformat(), "stop", 4800.0, None)]
        sid = self.s.save_session(dict(start_ts=now.isoformat(), end_ts=(now + timedelta(minutes=90)).isoformat(),
                                       duration_s=4800, paused_s=600, status="done", label="X"), ev, [])
        self.assertEqual(self.s.pause_points()[sid], [1500.0, 3900.0])     # a plain pause and a break

    def test_best_stretch_of_the_day(self):
        from datetime import date, datetime
        for day, hour, stretch in ((9, 9, 1500), (9, 14, 2400), (8, 10, 5000)):
            sid = self.s.add_manual(datetime(2026, 12, day, hour), 6000, "Maths")
            self.s.update(sid, longest_stretch_s=stretch)
        self.assertEqual(self.s.best_stretch(date(2026, 12, 9)), 2400)
        self.assertEqual(self.s.best_stretch(date(2026, 12, 7)), 0)

    def test_marks(self):
        from datetime import datetime
        from deepwork.util import parse_mark, fmt_mark, is_paper
        self.assertEqual([parse_mark(t) for t in ("34/50", " 68% ", "68", "45 out of 60", "67,5", "", None)],
                         [68.0, 68.0, 68.0, 75.0, 67.5, None, None])
        for bad in ("60/50", "abc", "120", "5/0", "-3", "3/"):
            self.assertRaises(ValueError, parse_mark, bad)
        self.assertEqual((fmt_mark(68.0), fmt_mark(67.5)), ("68%", "67.5%"))
        self.assertTrue(all(is_paper(t) for t in ("2024 paper", "marked 2023", "Mock exam", "past papers Q1")))
        self.assertFalse(any(is_paper(t) for t in ("ps5 q4", "wallpaper", "chapter 5 summary", "", None)))
        a = self.s.add_manual(datetime(2026, 12, 9, 10, 0), 5400, "Maths", None, "2024 paper")
        b = self.s.add_manual(datetime(2026, 12, 8, 10, 0), 5400, "Maths", None, "2023 paper")
        self.s.add_manual(datetime(2026, 12, 10, 10, 0), 3600, "Maths", None, "notes")
        self.s.update(a, score=72)
        self.s.update(b, score=65.5)
        self.assertEqual([(r[0], r[5]) for r in self.s.papers()], [(b, 65.5), (a, 72)])      # oldest first, marked only
        self.assertEqual(self.s.papers("Reading"), [])

    def test_pause_reasons(self):
        from datetime import datetime
        sid = self.s.add_manual(datetime(2026, 12, 9, 10, 0), 3600, "Maths")
        self.s.save_pause_reasons(sid, [("2026-12-09T10:20:00", "Phone", 120), ("2026-12-09T10:40:00", "Phone", 60),
                                        ("2026-12-09T10:50:00", "Food", 300)])
        from datetime import date
        self.assertEqual(self.s.pause_reason_totals(date(2026, 12, 1)), [("Food", 1, 300), ("Phone", 2, 180)])
        self.assertEqual(self.s.pause_reason_totals(date(2026, 12, 1), "Reading"), [])      # another subject
        self.assertEqual(self.s.pause_reason_totals(date(2026, 12, 10)), [])                # outside the period

    def test_undo_pause_sleep_repair(self):
        now = datetime(2026, 12, 1, 9)
        iso = lambda m: (now + timedelta(minutes=m)).isoformat()
        ev = [(iso(0), "start", 0.0, None), (iso(20), "pause", 1200.0, None), (iso(60), "gap", 1200.0, 2400.0),
              (iso(61), "resume", 1200.0, None), (iso(90), "stop", 2940.0, None)]
        sid = self.s.save_session(dict(start_ts=iso(0), end_ts=iso(90), duration_s=2940, paused_s=60, gap_s=2400,
                                       status="done", label="X"), ev, [])
        # as v3.37 left it: the sleep moved into pause time, and marked as repaired
        self.s.c.execute("UPDATE sessions SET paused_s = 2460, gap_s = 0 WHERE id = ?", (sid,))
        self.s.set("pause_sleep_repaired", "1")
        self.assertEqual(self.s.undo_pause_sleep_repair(), (1, 2400.0))  # and undone: sleep isn't pause
        row = self.s.c.execute("SELECT paused_s, gap_s FROM sessions WHERE id = ?", (sid,)).fetchone()
        self.assertEqual(row, (60, 2400))
        self.assertEqual(self.s.undo_pause_sleep_repair(), (0, 0.0))

    def test_goal_history(self):
        self.s.set_goal("", "day", 4 * 3600, since=date(2026, 12, 1))
        self.s.set_goal("", "day", 6 * 3600, since=date(2026, 12, 9))
        hist = self.s.goal_history("", "day")
        self.assertEqual([t for _, t in hist][-2:], [4 * 3600, 6 * 3600])
        self.assertEqual(self.s.goals()[("", "day")], 6 * 3600)

    def test_pause_rows(self):
        a = self.timed(datetime(2026, 12, 1, 9), 60, "X")
        self.s.update(a, paused_s=300, pause_count=2)
        self.s.add_manual(datetime(2026, 12, 1, 12), 1800, "Y")
        rows = self.s.pause_rows(date(2026, 12, 1))
        self.assertEqual([(r[1], r[2], r[3]) for r in rows], [(3600, 300, 2)])
        self.assertEqual(self.s.pause_rows(date(2026, 12, 1), "Y"), [])

    def test_session_at_and_short_sessions(self):
        a = self.timed(datetime(2026, 12, 1, 9), 60, "X")
        m = self.s.add_manual(datetime(2026, 12, 1, 9, 30), 600, "X")
        self.assertEqual(self.s.session_at(datetime(2026, 12, 1, 9, 15)), a)
        self.assertEqual(self.s.session_at(datetime(2026, 12, 1, 9, 35), manual=True), m)
        self.assertEqual(self.s.session_at(datetime(2026, 12, 1, 9, 35), manual=False), a)
        self.assertIsNone(self.s.session_at(datetime(2026, 12, 1, 11)))
        self.timed(datetime(2026, 12, 1, 12), 5, "X")                     # a false start
        self.assertLess(self.s.avg_duration(weighting="equal"), 60 * 60)
        self.assertAlmostEqual(self.s.avg_duration(weighting="equal", min_s=600), (60 + 10) / 2 * 60)

    def test_plan_counts_live_session(self):
        self.s.set_goal("", "day", 3 * 3600)
        self.s.set_goal("MA221", "week", 7 * 3600)
        before = {p["tag"]: p for p in todays_plan(self.s, date(2026, 12, 7))}
        after = {p["tag"]: p for p in todays_plan(self.s, date(2026, 12, 7), live=("MA221", 1800))}
        self.assertEqual(after["MA221"]["done"] - before["MA221"]["done"], 1800)
        self.assertEqual(after[None]["done"] - before[None]["done"], 1800)

    def test_tag_colours_and_deadlines(self):
        self.s.add_tag("A")
        self.s.add_tag("B")
        cols = self.s.tag_colors()
        self.assertTrue(cols["A"] and cols["B"] and cols["A"] != cols["B"])
        self.s.set_tag_color("A", "#123456")
        self.s.set_deadline("A", 40 * 3600, date(2027, 1, 15), date(2026, 11, 1))
        self.s.rename_tag("A", "A2")
        self.assertEqual(self.s.tag_colors()["A2"], "#123456")
        self.assertEqual(self.s.deadlines()["A2"], (144000, date(2027, 1, 15), date(2026, 11, 1)))
        self.s.set_deadline("A2", None)
        self.assertEqual(self.s.deadlines(), {})

    def test_v6_erases_window_samples(self):
        p = Path(self.tmp.name) / "v5.db"
        old = Store(p)
        old.save_session(dict(start_ts="2026-11-01T09:00:00", end_ts="2026-11-01T10:00:00", duration_s=3600,
                              mode="timer", completed=1, status="done"), [],
                         [("2026-11-01T09:00:30", "focus", 30.0, "chrome.exe", "a private tab")])
        old.c.execute("PRAGMA user_version = 5")
        old.c.commit()
        old.close()
        new = Store(p)
        self.assertEqual(new.c.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 0)
        new.close()
        self.assertNotIn(b"a private tab", p.read_bytes())


class UtilTests(unittest.TestCase):
    def test_deadline_and_pace(self):
        st = deadline_status(10 * 3600, 40 * 3600, date(2026, 11, 23), date(2026, 12, 2), 3 * 3600)
        self.assertEqual((st["days_left"], st["left"], st["state"]), (10, 30 * 3600, "on_track"))
        self.assertEqual(deadline_status(0, 3600, date(2026, 11, 23), date(2026, 11, 22), 0)["state"], "overdue")
        self.assertEqual(deadline_status(5000, 3600, date(2026, 11, 23), date(2026, 11, 30), 0)["state"], "done")
        self.assertEqual(deadline_status(0, 36000, date(2026, 11, 23), date(2026, 11, 27), 3600)["state"], "behind")
        # Wednesday, 6h done on Mon-Tue (3h a day), nothing yet today: 6h + 5 x 3h = 21h, not 6/3 x 7 = 14h
        self.assertEqual(week_pace(6 * 3600, 20 * 3600, 2), (21 * 3600, 14 * 3600 / 5, 5))
        # today already beats the usual day: it counts as it is, plus 4 more usual days
        self.assertEqual(week_pace(10 * 3600, 20 * 3600, 2, today_s=4 * 3600)[0], (10 + 4 * 3) * 3600)

    def test_decreasing_weighted_avg(self):
        self.assertIsNone(decreasing_weighted_avg([]))
        self.assertEqual(decreasing_weighted_avg([40]), 40)
        self.assertAlmostEqual(decreasing_weighted_avg([60, 30]), 50)          # (2*60 + 1*30) / 3
        ten = [43.2, 28.0, 50.4, 93.5, 49.9, 52.4, 5.0, 30.6, 21.6, 8.3]       # the worked example
        self.assertAlmostEqual(decreasing_weighted_avg(ten), 44.84, places=2)

    def test_stats_layout(self):
        from deepwork.stats import parse_layout, format_layout, SECTIONS
        default = parse_layout("")
        self.assertEqual([k for k, _ in default], [k for k, _, _ in SECTIONS])
        order = parse_layout("calendar,-today,bogus,calendar")
        keys = [k for k, _ in order]
        self.assertLess(keys.index("calendar"), keys.index("today"))
        self.assertIn(("today", False), order)
        keys = [k for k, _ in parse_layout("calendar,today")]
        self.assertEqual(keys[keys.index("today") + 1], "goals")           # a new section lands after its usual neighbour
        old = parse_layout("hourly,-ratings,plan,-notes,tags,alltime,tagquality,today")       # retired sections are dropped
        self.assertFalse({"hourly", "ratings", "plan", "notes", "tags", "alltime", "tagquality"} & {k for k, _ in old})
        self.assertIn(("when", True), old)
        self.assertEqual(len(order), len(SECTIONS))                       # missing ones appended, dupes dropped
        self.assertEqual(parse_layout(format_layout(order)), order)

    def test_stars(self):
        self.assertEqual([stars(v) for v in (None, 0.5, 1, 3.5, 5)], ["", "½", "★", "★★★½", "★★★★★"])

    def test_mix(self):
        self.assertEqual(mix("#000000", "#ffffff", 0.5), "#808080")

    def test_parse_duration(self):
        cases = [("90", "m", 5400), ("90m", "m", 5400), ("1h30", "m", 5400), ("1h 30m", "m", 5400),
                 ("1.5h", "m", 5400), ("1:30", "m", 5400), ("4", "h", 14400), ("4h30", "h", 16200),
                 ("90m", "h", 5400), ("", "h", None), ("1h05m", "m", 3900)]
        for text, unit, want in cases:
            self.assertEqual(parse_duration(text, unit), want, text)
        with self.assertRaises(ValueError):
            parse_duration("soon")

    def test_bar_color_stops(self):
        from deepwork.config import ACCENT, RED, GREEN                    # whatever the theme
        self.assertEqual(bar_color(0.1).lower(), RED.lower())
        self.assertEqual(bar_color(1.0).lower(), GREEN.lower())
        self.assertEqual(bar_color(3.0).lower(), ACCENT.lower())

    def test_clean_tag(self):
        self.assertEqual(clean_tag("  EC2A1   maths "), "EC2A1 maths")
        self.assertIsNone(clean_tag("   "))

    def test_split_quarters(self):
        parts = split(datetime(2026, 11, 1, 9, 10), datetime(2026, 11, 1, 9, 50), "quarter")
        self.assertEqual([(s.minute, round(sec / 60)) for s, sec in parts], [(10, 5), (15, 15), (30, 15), (45, 5)])

    def test_split_across_midnight(self):
        parts = split(datetime(2026, 11, 1, 23, 30), datetime(2026, 11, 2, 0, 30), "day")
        self.assertEqual([round(s) for _, s in parts], [1800, 1800])


if __name__ == "__main__":
    unittest.main()
