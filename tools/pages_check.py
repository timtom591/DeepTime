"""Pages (Goals, reports, trash, restore...): each opens inside its window, fits or scrolls, and closes again.
Usage: python tools/pages_check.py          -> must report 0 problems. Briefly takes the keyboard focus.
       python tools/pages_check.py --quick  -> opening and closing only (what the unit tests run)"""
import os
os.environ["DEEPWORK_OFFSCREEN"] = "1"
import sys
import tempfile
import time
import tkinter as tk
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import demo_data                                   # noqa: E402
from deepwork.winapi import enable_dpi_awareness   # noqa: E402
from deepwork.app import App                       # noqa: E402
from deepwork import editor, onboarding, report, revise, settings as S   # noqa: E402
from deepwork.stats.common import SectionsDialog   # noqa: E402
from deepwork.widgets import TagMenu               # noqa: E402

problems, errs = [], []
tmp = Path(tempfile.mkdtemp())
demo_data.build(tmp / "demo.db")
enable_dpi_awareness()
app = App(db_path=tmp / "demo.db")
app.report_callback_exception = lambda *a: errs.append("".join(traceback.format_exception(*a)).strip().splitlines()[-1])


def up(seconds=0.06):
    end = time.time() + seconds
    while time.time() < end:
        app.update()


def check(what, ok):
    if not ok:
        problems.append(what)
        print("WRONG:", what)


def key(w, k):
    w.focus_force()
    up()
    w.event_generate(k)
    up()


def windows(w):
    out = 1 if isinstance(w, (tk.Tk, tk.Toplevel)) else 0
    return out + sum(windows(c) for c in w.winfo_children())


up()
app._open_stats()
sw = app.stats_win
sw.geometry("1200x1000")
app._open_settings()
st = app.settings_win
up(0.3)
base = windows(app)
check("the timer, Stats and Settings are the only windows", base == 3)
first, last = [x[4] for x in app.store.sessions() if x[6]][0], [x[4] for x in app.store.sessions() if x[6]][-1]
PAGES = [("goals", lambda: editor.GoalsDialog(sw, app.store, app)), ("add session", lambda: editor.SessionDialog(sw, app.store, app)),
         ("edit session", lambda: editor.SessionDialog(sw, app.store, app, sid=last)),
         ("session details", lambda: editor.SessionDetails(sw, app, first)), ("trash", lambda: editor.TrashDialog(sw, app, lambda: None)),
         ("sections", lambda: SectionsDialog(sw)), ("weekly report", lambda: report.WeeklyReport(app)),
         ("today report", lambda: report.TodayReport(app)), ("year in review", lambda: report.YearReview(app)),
         ("blocked apps", lambda: S.BlockDialog(st, app, lambda: None)), ("schedule", lambda: S.ScheduleDialog(st, app, lambda: None)),
         ("restore", lambda: S.RestoreDialog(st, app)), ("shortcuts", lambda: S.ShortcutsDialog(app, app)),
         ("welcome", lambda: onboarding.Welcome(app)), ("topics and papers", lambda: revise.ListsPage(sw, app)),
         ("presets", lambda: revise.PresetsPage(st, app)), ("presets from the timer", lambda: revise.PresetsPage(app, app))]
for size in ("1200x1000", "1080x600"):                     # a normal and the smallest Stats window
    sw.geometry(size)
    up(0.2)
    for name, make in PAGES:
        p = make()
        up(0.12)
        check(f"{name}: no window of its own", windows(app) == base)
        check(f"{name} ({size}): fits the width", p.winfo_reqwidth() <= p.cover.winfo_width())
        check(f"{name} ({size}): buttons in view", p.foot.winfo_y() + p.foot.winfo_height() <= p.cover.winfo_height())
        host = p.host
        p.destroy()
        up()
        check(f"{name}: gone after closing", not p.winfo_exists() and not host._pages)

if "--quick" not in sys.argv:
    sw.geometry("1200x1000")
    up(0.2)
    steps = []
    sw._cal_step = steps.append
    g = editor.GoalsDialog(sw, app.store, app)
    up(0.2)
    e, at = g.fields[("", "day")], sw.c.canvasy(0)
    key(e, "<Left>")
    check("arrows in a field don't step the calendar underneath", not steps)
    e.event_generate("<Tab>")
    up()
    check("Tab moves to the next field", app.focus_get() is not e)
    e.event_generate("<MouseWheel>", delta=-120)
    up(0.4)
    check("the wheel doesn't scroll Stats behind a page", abs(sw.c.canvasy(0) - at) < 1)
    key(e, "<Escape>")
    check("Escape closes the page, not Stats", not g.winfo_exists() and sw.winfo_exists())
    d = editor.SessionDialog(sw, app.store, app)
    up(0.2)
    d._tag_menu()
    up(0.2)
    key(d.e_focus, "<Escape>")
    check("Escape closes an open dropdown before the page", TagMenu._open(sw) is None and d.winfo_exists())
    d.destroy()
    app._toggle()
    up()
    s = S.ShortcutsDialog(app, app)
    up(0.2)
    key(s, "<space>")
    check("Space on a page doesn't touch the timer", app.running and not app.paused)
    s.destroy()
    g = editor.GoalsDialog(sw, app.store, app)
    app._toggle()
    up()
    check("the timer can be paused while a page is open in Stats", app.paused)
    g.destroy()
    app._stop("manual")
    app._end_post()
    app._clear_undo()
    r = report.WeeklyReport(app)
    up(0.2)
    d = editor.SessionDetails(sw, app, first)
    up(0.1)
    d.destroy()
    up()
    check("closing a page over a page returns to the first", sw._pages and sw._pages[-1] is r)
    rows, end = r.c.winfo_height(), 0
    from deepwork.winapi import _strips
    for y0, y1 in _strips(r.c, r.view):
        check("copying a tall report leaves no gap", y0 <= end)
        end = y1
    check("copying a tall report reaches the bottom", end == rows)
    r.destroy()
    sw._focus_search()
    up(0.4)
    f, at = sw._find, sw.c.canvasy(0)
    f.delete(0, "end")
    f.insert(0, "mock")
    key(f, "<KeyRelease-k>")
    up(0.6)
    check("search filters as you type", sw.search == "mock")
    check("typing keeps the focus", app.focus_get() is f)
    check("searching doesn't move the page", abs(sw.c.canvasy(0) - at) < 3)
    steps.clear()
    key(f, "<Left>")
    check("arrows in the search field don't step the calendar", not steps)
    key(f, "<Escape>")
    up(0.3)
    check("Escape clears the search", sw.search == "")
    editor.GoalsDialog(sw, app.store, app)
    up(0.1)
    sw.destroy()
    up(0.2)
check(f"no errors ({errs[:2]})", not errs)
app._close()
print(f"pages check: {len(problems)} problems")
sys.exit(1 if problems else 0)
