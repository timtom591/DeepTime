"""Bug hunt: edge-case datasets + random actions. Prints every exception with where it happened.
Uses temporary databases only."""
import os
os.environ.setdefault("DEEPWORK_OFFSCREEN", "1")   # windows open off-screen: nothing pops up
os.environ.setdefault("DEEPWORK_STATS_ALL", "1")   # every stats page at once
import random
import shutil
import sys
import tempfile
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from deepwork.winapi import enable_dpi_awareness          # noqa: E402
from deepwork.app import App                              # noqa: E402
from deepwork.store import Store                          # noqa: E402
from deepwork.util import now_iso                         # noqa: E402

ERRS = []


def timed(s, start, minutes, label=None, pauses=0, rating=None, note=None):
    end = start + timedelta(minutes=minutes)
    ev = [(now_iso(start), "start", 0.0, None), (now_iso(end), "stop", minutes * 60.0, None)]
    return s.save_session(dict(start_ts=now_iso(start), end_ts=now_iso(end), duration_s=minutes * 60, paused_s=0,
                               pause_count=pauses, mode="timer", completed=1, status="done", label=label,
                               focus_rating=rating, note=note), ev, [])


def dataset(kind, path):
    s = Store(path)
    s.set("opt_hotkey", "off")
    now = datetime.now()
    if kind == "single":
        timed(s, now - timedelta(hours=3), 25, "A")
    elif kind == "midnight":
        y = (now - timedelta(days=1)).replace(hour=23, minute=20, second=0, microsecond=0)
        timed(s, y, 100, "A", rating=4)                                   # crosses midnight into today
        timed(s, now - timedelta(days=3, hours=1), 26 * 60, "B")          # a 26-hour session
    elif kind == "manual_only":
        for i in range(5):
            s.add_manual(now - timedelta(days=i, hours=2), 45 * 60, "M" if i % 2 else None, 3, "note")
    elif kind == "future":
        timed(s, now + timedelta(days=2), 60, "F")                        # clock was wrong once
        timed(s, now - timedelta(hours=2), 30, "F")
    elif kind == "goals_no_sessions":
        s.set_goal("", "day", 3600)
        s.set_goal("", "week", 5 * 3600)
        s.set_goal("X", "week", 2 * 3600)
        s.set_deadline("X", 10 * 3600, now.date() + timedelta(days=3), now.date() - timedelta(days=3))
    s.close()


def sweep(app, label):
    """Open stats and walk every period, mode, calendar kind, review kind and tag."""
    app._open_stats()
    sw = app.stats_win
    sw.geometry(f"{int(720 * app.k)}x700+0+0")
    sw.update()
    for period in [d for _, d in sw.PERIODS]:
        for mode in ("bars", "lines"):
            for step in (lambda: sw._set_period(period), lambda: sw._set_chart_mode(mode)):
                try:
                    step()
                    sw.update()
                except Exception:
                    ERRS.append((label, f"period {period} {mode}", traceback.format_exc()))
    for kind in ("year", "month", "week"):
        for act in (lambda: sw._set_cal_kind(kind), lambda: sw._cal_step(-1), lambda: sw._cal_step(1)):
            try:
                act()
                sw.update()
            except Exception:
                ERRS.append((label, f"calendar {kind}", traceback.format_exc()))
    for rk in ("week", "month"):
        try:
            sw._review_kind(rk)
            sw._review_step(-1)
            sw.update()
        except Exception:
            ERRS.append((label, f"review {rk}", traceback.format_exc()))
    for tag in [None] + list(app.store.tags())[:3]:
        try:
            sw._set_tag(tag)
            sw.update()
        except Exception:
            ERRS.append((label, f"tag {tag}", traceback.format_exc()))
    for act, name in ((lambda: sw._set_search("note"), "search"), (lambda: sw._set_search(""), "clear search"),
                      (sw._customise, "sections dialog")):
        try:
            act()
            sw.update()
        except Exception:
            ERRS.append((label, name, traceback.format_exc()))
    sw.destroy()


def run_case(kind, monkey_seconds=0, db=None):
    tmp = Path(tempfile.mkdtemp(prefix="dw_bug_"))
    path = tmp / "t.db"
    if db:
        shutil.copy(db, path)
        s = Store(path)
        s.set("opt_hotkey", "off")
        s.close()
    else:
        dataset(kind, path)
    app = App(db_path=path)
    app.report_callback_exception = lambda *a: ERRS.append((kind, "callback", "".join(traceback.format_exception(*a))))
    app.geometry("+0+0")
    app.update()
    try:
        sweep(app, kind)
    except Exception:
        ERRS.append((kind, "sweep", traceback.format_exc()))
    if monkey_seconds:
        monkey(app, kind, monkey_seconds)
    try:
        app._close()
    except Exception:
        ERRS.append((kind, "close", traceback.format_exc()))
    shutil.rmtree(tmp, ignore_errors=True)


def monkey(app, kind, seconds):
    rng = random.Random(3)
    tags = list(app.store.tags())[:4] + [None]
    actions = [
        ("toggle", app._toggle), ("stop", lambda: app._stop("manual")), ("undo", app._undo_stop),
        ("tag", lambda: app._choose_tag(rng.choice(tags)) if rng.choice(tags) else None),
        ("mode", lambda: setattr(app, "mode", rng.choice(["timer", "countdown"])) or app.refresh()),
        ("mini", lambda: app.enter_mini() if app.mini is None else app.exit_mini()),
        ("settings", lambda: (app._open_settings(), app.settings_win.destroy())),
        ("stats", lambda: (app._open_stats(), app.stats_win.destroy())),
        ("plan pick", lambda: app._plan_pick(rng.choice(tags), rng.choice([0, 600, 3600]))),
        ("end post", app._end_post), ("tick", app._tick),
        ("rate", lambda: app.stars.set(rng.choice([None, 1, 3.5, 5])) if app.post_visible else None),
        ("fake elapsed", lambda: setattr(app, "elapsed", app.elapsed + rng.choice([5, 300, 1800])) if app.running else None),
    ]
    end, n = time.time() + seconds, 0
    while time.time() < end:
        name, fn = rng.choice(actions)
        try:
            fn()
            app.update()
        except Exception:
            ERRS.append((kind, f"monkey: {name}", traceback.format_exc()))
        n += 1
    print(f"  monkey: {n} random actions")


if __name__ == "__main__":
    enable_dpi_awareness()
    for kind in ("empty", "single", "midnight", "manual_only", "future", "goals_no_sessions"):
        t = time.time()
        run_case(kind)
        print(f"{kind:18s} done in {time.time() - t:4.1f}s")
    t = time.time()
    run_case("real data copy", monkey_seconds=45, db=ROOT / "data" / "deepwork.db")
    print(f"{'real data copy':18s} done in {time.time() - t:4.1f}s")
    seen = set()
    for kind, where, tb in ERRS:
        key = (where.split(":")[0], tb.strip().splitlines()[-1])
        if key in seen:
            continue
        seen.add(key)
        last = [ln for ln in tb.strip().splitlines() if ln.strip().startswith("File ")][-1:]
        print(f"\nBUG [{kind} / {where}] {tb.strip().splitlines()[-1]}\n   at {last[0].strip() if last else '?'}")
    print(f"\n{len(seen)} distinct problems ({len(ERRS)} occurrences)")
