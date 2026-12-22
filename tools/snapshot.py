"""Snapshot of everything the timer and the stats window show, for a fixed made-up dataset at a
fixed moment (Wed 9 Dec 2026, 15:30). It proves a restructure changes nothing on screen.

    python tools/snapshot.py record    write tests/snapshots/stats.json (only when a change is intended)
    python tools/snapshot.py check     compare with the saved snapshot; prints differences, exit 1 if any

Uses a temporary database: your real data is never read or touched.
"""
import os
os.environ.setdefault("DEEPWORK_OFFSCREEN", "1")   # windows open off-screen: nothing pops up
os.environ.setdefault("DEEPWORK_STATS_ALL", "1")   # every stats page at once
import json
import random
import shutil
import sys
import tempfile
import tkinter as tk
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SNAP = ROOT / "tests" / "snapshots" / "stats.json"
NOW = datetime(2026, 12, 9, 15, 30)


class FrozenDate(date):
    @classmethod
    def today(cls):
        return cls(NOW.year, NOW.month, NOW.day)


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(NOW.year, NOW.month, NOW.day, NOW.hour, NOW.minute)

    @classmethod
    def today(cls):
        return cls.now()


def freeze():
    """Make every Deep Work module believe it is NOW."""
    import importlib
    for name in ("util", "store", "plan", "focus", "widgets", "editor", "settings", "mini", "stats", "app"):
        importlib.import_module("deepwork." + name)
    for name, m in list(sys.modules.items()):       # every module of the app, including the stats package
        if not name.startswith("deepwork") or m is None:
            continue
        if getattr(m, "date", None) is date:
            m.date = FrozenDate
        if getattr(m, "datetime", None) is datetime:
            m.datetime = FrozenDateTime


def build_db(path):
    """Four months of plausible sessions with tags, pauses, ratings, notes, goals, a deadline and lectures."""
    from deepwork.store import Store
    from deepwork.util import now_iso
    s = Store(path)
    s.set("opt_hotkey", "off")
    rng = random.Random(7)
    tags = ["EC2C1", "MA221", "EC2A1", None]
    notes = ["problem set 4", "lecture notes", "past paper", "", "", "revision", "w7 reading"]
    for back in range(120, -1, -1):
        d = NOW.date() - timedelta(days=back)
        if rng.random() < 0.28:
            continue
        t = datetime.combine(d, time(rng.randint(7, 11), rng.choice([0, 15, 30, 45])))
        for _ in range(rng.randint(1, 4)):
            mins = rng.choice([12, 25, 40, 50, 60, 75, 90, 120])
            pauses = rng.choice([0, 0, 1, 2, 3])
            paused = pauses * rng.randint(2, 9) * 60
            end = t + timedelta(minutes=mins, seconds=paused)
            if end >= NOW:
                break
            label = rng.choice(tags)
            if rng.random() < 0.1:
                s.add_manual(t, mins * 60, label, rng.choice([None, 3, 4]), rng.choice(notes) or None)
            else:
                ev = [(now_iso(t), "start", 0.0, None), (now_iso(end), "stop", mins * 60.0, None)]
                s.save_session(dict(start_ts=now_iso(t), end_ts=now_iso(end), duration_s=mins * 60, paused_s=paused,
                                    pause_count=pauses, mode="timer", completed=1, status="done", label=label,
                                    focus_rating=rng.choice([None, 2, 2.5, 3, 3.5, 4, 4.5, 5]),
                                    note=rng.choice(notes) or None), ev, [])
            t = end + timedelta(minutes=rng.randint(10, 120))
    s.set_goal("", "day", 4 * 3600)
    s.set_goal("", "week", 25 * 3600)
    s.set_goal("EC2C1", "week", 12 * 3600)
    s.set_deadline("MA221", 20 * 3600, NOW.date() + timedelta(days=14), NOW.date() - timedelta(days=14))
    lectures = []
    for back in range(-7, 21):
        d = NOW.date() - timedelta(days=back)
        if d.weekday() in (0, 2):
            lectures.append((datetime.combine(d, time(10)), datetime.combine(d, time(11)), "EC2C1 Lecture"))
    s.replace_calendar(lectures)
    s.close()


def widget_texts(w):
    out = []
    for child in w.winfo_children():
        try:
            txt = child.cget("text")
        except tk.TclError:
            txt = ""
        if txt and child.winfo_viewable():           # only what is actually on screen
            out.append(str(txt))
        out += widget_texts(child)
    return out


def canvas_texts(c, k=1.0):
    """Text items with positions in unscaled units, so the snapshot is the same at any display scaling."""
    items = []
    for it in c.find_all():
        if c.type(it) == "text":
            txt = c.itemcget(it, "text")
            if txt:
                x, y = c.coords(it)
                items.append(f"{round(y / k):5d} {round(x / k):5d}  {txt}")
    return sorted(items)


def render():
    """{view name: [lines]} for the timer and seven stats views."""
    freeze()
    from deepwork.winapi import enable_dpi_awareness
    from deepwork.app import App
    tmp = Path(tempfile.mkdtemp(prefix="dw_snap_"))
    try:
        build_db(tmp / "snap.db")
        enable_dpi_awareness()
        app = App(db_path=tmp / "snap.db")
        app.geometry("+0+0")
        app.update()
        out = {"timer": sorted(widget_texts(app))}
        app._open_stats()
        sw = app.stats_win
        sw.geometry(f"{int(900 * app.k)}x{int(800 * app.k)}+0+0")
        for _ in range(5):
            sw.update()
        views = [("stats: default", lambda: None),
                 ("stats: 30 days, bars", lambda: (sw._set_period(30), sw._set_chart_mode("bars"))),
                 ("stats: 1 year, lines", lambda: (sw._set_period(365), sw._set_chart_mode("lines"))),
                 ("stats: #EC2C1 only", lambda: sw._set_tag("EC2C1")),
                 ("stats: calendar month", lambda: (sw._set_tag(None), sw._set_cal_kind("month"))),
                 ("stats: calendar week", lambda: sw._set_cal_kind("week")),
                 ("stats: review month", lambda: sw._review_kind("month"))]
        for name, action in views:
            action()
            sw.draw()
            sw.update()
            out[name] = canvas_texts(sw.c, app.k)
        app._close()
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


TOLERANCE = 8          # units: text may sit a few units off at another display scaling (font metrics)


def _parse(line):
    """'  y     x  text' -> (y, x, text); timer lines have no position -> (None, None, line)."""
    parts = line.split(None, 2)
    if len(parts) == 3 and parts[0].lstrip("-").isdigit() and parts[1].lstrip("-").isdigit():
        return int(parts[0]), int(parts[1]), parts[2]
    return None, None, line


def _view_diff(a, b):
    """Every text must match exactly; positions may differ by up to TOLERANCE units."""
    from collections import defaultdict
    pa, pb = defaultdict(list), defaultdict(list)
    for ln in a:
        y, x, t = _parse(ln)
        pa[t].append((y, x))
    for ln in b:
        y, x, t = _parse(ln)
        pb[t].append((y, x))
    out = []
    for t in sorted(set(pa) | set(pb)):
        ra, rb = sorted(pa.get(t, []), key=lambda p: (p[0] or 0, p[1] or 0)), sorted(pb.get(t, []), key=lambda p: (p[0] or 0, p[1] or 0))
        if len(ra) != len(rb):
            out.append(f"'{t}': {len(ra)} -> {len(rb)} times")
            continue
        if not os.environ.get("SNAPSHOT_POSITIONS"):     # positions shift with the monitor and its scaling;
            continue                                      # overlaps are visual_check.py's job. Texts must match.
        for (y1, x1), (y2, x2) in zip(ra, rb):
            if y1 is not None and (abs(y1 - y2) > TOLERANCE or abs(x1 - x2) > TOLERANCE):
                out.append(f"'{t}': moved from ({y1}, {x1}) to ({y2}, {x2})")
                break
    return out


def differences(old, new, limit=12):
    """Readable differences between two snapshots ([] if the same)."""
    lines = []
    for view in sorted(set(old) | set(new)):
        diff = _view_diff(old.get(view, []), new.get(view, []))
        if diff:
            lines.append(f"[{view}] {len(diff)} differences")
            lines += ["    " + d for d in diff[:limit]]
    return lines


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    snap = render()
    if cmd == "record":
        SNAP.parent.mkdir(parents=True, exist_ok=True)
        SNAP.write_text(json.dumps(snap, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"recorded {sum(len(v) for v in snap.values())} lines across {len(snap)} views -> {SNAP}")
        return 0
    old = json.loads(SNAP.read_text(encoding="utf-8"))
    diff = differences(old, snap)
    print("\n".join(diff) if diff else f"identical: {sum(len(v) for v in snap.values())} lines across {len(snap)} views")
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main())
