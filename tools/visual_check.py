"""Visual check: render every stats view and report text that overlaps other text or runs off the window."""
import os
os.environ.setdefault("DEEPWORK_OFFSCREEN", "1")   # windows open off-screen: nothing pops up
os.environ.setdefault("DEEPWORK_STATS_ALL", "1")   # every stats page at once
import sys, traceback, random
sys.path.insert(0, r"C:\Users\gaksa\Deepwork")
from pathlib import Path
from datetime import datetime, timedelta, date
from collections import defaultdict
from deepwork.store import Store
from deepwork.util import now_iso
from deepwork.winapi import enable_dpi_awareness
from deepwork.app import App

ROOT = Path(r"C:\Users\gaksa\AppData\Local\Temp\dw_visual")
ROOT.mkdir(exist_ok=True)
now = datetime.now()


def add(s, st, mins, label=None, rating=None, pauses=0, note=None):
    end = st + timedelta(minutes=mins)
    ev = [(now_iso(st), "start", 0, None), (now_iso(end), "stop", mins * 60, None)]
    s.save_session(dict(start_ts=now_iso(st), end_ts=now_iso(end), duration_s=mins * 60, mode="timer", completed=1,
                        status="done", label=label, focus_rating=rating, pause_count=pauses, note=note), ev, [])


def build(path, n_tags, long_names):
    s = Store(path)
    random.seed(3)
    tags = [("Econometrics problem sets " if long_names else "T") + str(i) for i in range(n_tags)]
    for t in tags:
        s.add_tag(t)
    for k in range(400):
        for _ in range(random.randint(0, 3)):
            st = (now - timedelta(days=k)).replace(hour=random.randint(5, 22), minute=0, second=0, microsecond=0)
            if st + timedelta(minutes=600) < now:
                add(s, st, random.choice([5, 25, 50, 95, 600]), random.choice(tags + [None]),
                    random.choice([None, 0.5, 2.5, 4, 5]), random.choice([0, 1, 12]),
                    random.choice([None, "short", "a long note " * 20]))
    for i, t in enumerate(tags):
        s.set_goal(t, "week", 3600 * (i + 1))
        s.set_deadline(t, 3600 * (5 + i), date.today() + timedelta(days=10 + i), date.today() - timedelta(days=30))
    s.set_goal("", "day", 4 * 3600)
    s.set_goal("", "week", 20 * 3600)
    s.close()


def text_boxes(c):
    out = []
    for it in c.find_all():
        if c.type(it) == "text" and c.itemcget(it, "state") != "hidden":
            t = c.itemcget(it, "text")
            if t.strip():
                out.append((c.bbox(it), t, it))
    return out


def check(sw, ctx, found):
    c = sw.c
    c.update_idletasks()
    cols = getattr(sw, "cols", 1)                          # centred or two-column pages: edge of the last column
    right = (sw.X + cols * sw.W + (cols - 1) * getattr(sw, "GAP", 0)) * sw.k - c.canvasx(0) + 4
    boxes = sorted(text_boxes(c), key=lambda b: b[0][0])
    for i, ((x0, y0, x1, y1), t, _) in enumerate(boxes):
        if x1 > right or x0 < -1:
            found[("off-edge", t[:40])].append(ctx)
        for (a0, b0, a1, b1), u, _ in boxes[i + 1:]:
            if a0 >= x1 - 2:                        # sorted by x0: nothing further can overlap
                break
            if min(y1, b1) - max(y0, b0) > 3 and min(x1, a1) - max(x0, a0) > 2:
                key = ("overlap", t[:40], u[:40])
                found[key].append(ctx)


enable_dpi_awareness()
found = defaultdict(list)
cases = {"few short tags": (3, False), "many long tags": (12, True)}
if len(sys.argv) > 1:
    cases = {k: v for k, v in cases.items() if k.startswith(sys.argv[1])}
for case, (n, long_names) in cases.items():
    path = ROOT / f"{n}.db"
    if not path.exists():
        build(path, n, long_names)
    app = App(db_path=path)
    app._open_stats()
    sw = app.stats_win
    try:
        for width in (sw.MIN_W + 2 * sw.X, 1500):
            sw.geometry(f"{int(width * sw.k)}x900")
            sw.update()
            sw.draw()
            for mode in ("bars", "lines"):
                sw._set_chart_mode(mode)
                for period in (30, 365, None):
                    sw._set_period(period)
                    for tag in [None] + sw.tag_list[:2]:
                        sw._set_tag(tag)
                        for ck in ("year", "month", "week"):
                            sw._set_cal_kind(ck)
                            for rk in ("week", "month"):
                                sw._review_kind(rk)
                                check(sw, f"{case}|w{width}|{mode}|{period}|{'tag' if tag else 'all'}|cal {ck}|review {rk}", found)
            sw._set_tag(None)
            sw._set_cal_kind("week"); sw._cal_step(-1); sw._review_step(-1)
            check(sw, f"{case}|w{width}|navigated back", found)
            sw._toggle_recent(); sw._toggle_recent()
            check(sw, f"{case}|w{width}|100 recent", found)
            sw._toggle_recent()
    except Exception:
        print(traceback.format_exc())
    app._close()

# main window: long tag, deadline line, running and post-session states
path = ROOT / "12.db"
app = App(db_path=path)
app._choose_tag(Store(path).tags()[0])
app.update()
print("main window width with a long tag:", app.winfo_width(), "px")
app._close()

print(f"\n{len(found)} distinct problems")
for key, ctxs in sorted(found.items(), key=lambda kv: -len(kv[1])):
    print(f"{key}  x{len(ctxs)}  e.g. {ctxs[0]}")
