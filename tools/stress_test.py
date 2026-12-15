"""Stress test: render every stats view on awkward datasets and exercise timer edge cases."""
import os
os.environ.setdefault("DEEPWORK_OFFSCREEN", "1")   # windows open off-screen: nothing pops up
import sys, shutil, traceback, random
sys.path.insert(0, r"C:\Users\gaksa\Deepwork")
from pathlib import Path
from datetime import datetime, timedelta, date
from deepwork.store import Store
from deepwork.util import now_iso
from deepwork.winapi import enable_dpi_awareness
from deepwork.app import App

ROOT = Path(r"C:\Users\gaksa\AppData\Local\Temp\dw_stress")
shutil.rmtree(ROOT, ignore_errors=True)
ROOT.mkdir()
now = datetime.now()
problems = []


def add(s, st, mins, label=None, rating=None, pauses=0, note=None):
    end = st + timedelta(minutes=mins)
    ev = [(now_iso(st), "start", 0, None), (now_iso(end), "stop", mins * 60, None)]
    s.save_session(dict(start_ts=now_iso(st), end_ts=now_iso(end), duration_s=mins * 60, mode="timer", completed=1,
                        status="done", label=label, focus_rating=rating, pause_count=pauses, note=note), ev, [])


def make(name, fill):
    p = ROOT / f"{name}.db"
    s = Store(p)
    fill(s)
    s.close()
    return p


def single(s):
    add(s, now - timedelta(hours=3), 40, "MA221", 4)


def awkward(s):
    for t in ("MA221", "EC2A1", "a very long tag name that goes on"):
        s.add_tag(t)
    add(s, datetime.combine(date.today() - timedelta(days=1), datetime.min.time()) + timedelta(hours=23, minutes=30), 60, "MA221", 3.5)  # crosses midnight
    add(s, datetime(now.year - 1, 12, 31, 23, 0), 90, "EC2A1", 5)                                     # crosses new year
    add(s, datetime(now.year - 2, 6, 1, 10), 30, None, None)                                          # 2 years ago, untagged
    add(s, now - timedelta(days=3), 600, "a very long tag name that goes on", 0.5, 12, "x" * 300)     # 10h session, long note
    s.add_manual(now - timedelta(days=2, hours=4), 45 * 60, "MA221", 2, "manual")
    s.set_goal("", "day", 3600); s.set_goal("", "week", 5 * 3600); s.set_goal("MA221", "week", 7200)
    s.set_deadline("MA221", 10 * 3600, date.today() - timedelta(days=1), date.today() - timedelta(days=30))  # overdue
    s.set_deadline("EC2A1", 3600, date.today() + timedelta(days=5), date.today() - timedelta(days=600))       # done


def heavy(s):
    random.seed(1)
    tags = [f"T{i}" for i in range(12)]
    for t in tags:
        s.add_tag(t)
    for k in range(800):
        for _ in range(random.randint(0, 2)):
            st = (now - timedelta(days=k)).replace(hour=random.randint(5, 23), minute=0, second=0, microsecond=0)
            if st + timedelta(minutes=120) < now:
                add(s, st, random.randint(5, 120), random.choice(tags + [None]), random.choice([None, 1, 2.5, 4, 5]))


datasets = {"empty": make("empty", lambda s: None), "single": make("single", single),
            "awkward": make("awkward", awkward), "heavy": make("heavy", heavy)}

enable_dpi_awareness()


def stress(name, path):
    app = App(db_path=path)
    errs = []
    app.report_callback_exception = lambda *a: errs.append("".join(traceback.format_exception(*a)))
    app._open_stats()
    sw = app.stats_win
    tags = [None] + sw.tag_list[:3]
    n = 0
    try:
        for mode in ("bars", "lines"):
            sw._set_chart_mode(mode)
            for period in (30, 91, 365, None):
                sw._set_period(period)
                for tag in tags:
                    sw._set_tag(tag)
                    n += 1
        for kind in ("year", "month", "week"):
            sw._set_cal_kind(kind)
            for _ in range(14):                       # step back across a year boundary
                sw._cal_step(-1); n += 1
            for _ in range(20):
                sw._cal_step(1); n += 1
        for kind in ("week", "month"):
            sw._review_kind(kind)
            for _ in range(14):
                sw._review_step(-1); n += 1
        sw._toggle_recent(); sw._toggle_recent(); sw._toggle_recent()
        for w in (700, 1600):                         # narrow and wide
            sw.geometry(f"{int(w * sw.k)}x700"); sw.update(); sw.draw(); n += 1
    except Exception:
        errs.append(traceback.format_exc())
    app.update()
    app._close()
    for e in errs:
        problems.append((name, e))
    return n


for name, path in datasets.items():
    count = stress(name, path)
    print(f"{name}: {count} renders, {sum(1 for p in problems if p[0] == name)} errors")

# timer edge cases
app = App(db_path=ROOT / "timer.db")
errs = []
app.report_callback_exception = lambda *a: errs.append("".join(traceback.format_exception(*a)))
try:
    app._set_mode("countdown"); app._set_len(25); app._toggle()
    app.elapsed = 25 * 60 + 5; app.last = datetime.now(); app._tick()          # into overtime
    app._toggle(); app._toggle()                                               # pause / resume in overtime
    print("overtime pause/resume clock colour:", app.clock.cget("fg"))
    app.last = datetime.now() + timedelta(hours=1); app._tick()                # clock moved back an hour (DST end)
    print("elapsed after clock moved back 1h:", round(app.elapsed), "(should stay ~1505)")
    app._stop("manual")
    app._end_post()
    app._toggle(); app.elapsed = 30; app._stop("manual")                      # short session
    print("short session status:", app.store.get_session(app.last_sid)["status"])
    app._close()
except Exception:
    errs.append(traceback.format_exc())
for e in errs:
    problems.append(("timer", e))

print("\nPROBLEMS:", len(problems))
for name, e in problems[:8]:
    print(f"--- {name}\n{e[-1500:]}")
