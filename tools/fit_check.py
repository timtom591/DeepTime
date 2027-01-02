"""Does the timer fit the screen? Every state of it (countdown with questions, paused, after a paper...), in a window and in
full screen, on common screens. Nothing may be off the bottom.
Usage: python tools/fit_check.py      -> must report 0 problems
       python tools/fit_check.py -v   -> also prints every measurement"""
import os
os.environ["DEEPWORK_OFFSCREEN"] = "1"
import sqlite3
import sys
import tempfile
import traceback
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import demo_data                                   # noqa: E402
import deepwork.app as A                           # noqa: E402
from deepwork.util import now_iso                  # noqa: E402
from deepwork.winapi import enable_dpi_awareness   # noqa: E402

SCREENS = [("1080p at 150%", 1080, 1.5), ("1080p at 125%", 1080, 1.25), ("1080p at 100%", 1080, 1.0), ("768p at 100%", 768, 1.0),
           ("1200p at 150%", 1200, 1.5), ("1600p at 150%", 1600, 1.5), ("1440p at 100%", 1440, 1.0)]
verbose, problems, errs = "-v" in sys.argv, 0, []
enable_dpi_awareness()
tmp = Path(tempfile.mkdtemp())
demo_data.build(tmp / "demo.db")
c = sqlite3.connect(tmp / "demo.db")               # a subject that is slipping, so its line shows as well
c.execute("UPDATE sessions SET start_ts = ? WHERE label = 'Reading' AND start_ts > ?", (now_iso(datetime.now() - timedelta(days=9)),) * 2)
c.commit()
c.close()


def states(app):
    """Put the timer through everything that changes its height; yields a name for each."""
    app._choose_tag(None)
    yield "timer, no subject"
    app._choose_tag("Economics")
    app._set_topic(app.store.topics("Economics")[2][0])
    yield "timer, subject and topic"
    app._set_mode("countdown")
    app.set_setting("questions", 4)
    app.refresh()
    yield "countdown with questions"
    app.plan.set_value("2024 paper")
    app._toggle()
    app.elapsed = 1800
    app._tick()
    app.notice("Question 2 of 4  \u00b7  30m for this one", 60)
    yield "running, with a message"
    app._toggle()
    app._tick()
    yield "paused, with reasons"
    app._toggle()
    app._start_break()
    app._tick()
    yield "on a break"
    app._toggle()
    app._stop("manual")
    app.notice("New badge  \u00b7  first past paper", 60)
    yield "after a paper, with a message"
    app._end_post()
    app._clear_undo()
    app._hide_notice()
    app.set_setting("questions", 0)
    app._set_mode("timer")


for name, height, scale in SCREENS:
    A.monitor_heights = lambda win, u=height / scale: (u * win.k, (u - 48 - 31) * win.k)      # less the taskbar and title bar
    for full in (False, True):
        app = A.App(db_path=tmp / "demo.db")
        app.report_callback_exception = lambda *a: errs.append("".join(traceback.format_exception(*a)).strip().splitlines()[-1])
        where = "full screen" if full else "window"
        if full:
            app.attributes = lambda *a, **kw: None  # lay it out as full screen without covering your screen
            app.toggle_fullscreen()
        room, worst = A.monitor_heights(app)[0 if full else 1], 0
        for state in states(app):
            for _ in range(3):
                app.update()
            need = app.winfo_reqheight()
            worst = max(worst, need)
            if need > room:
                problems += 1
            if need > room or verbose:
                print(f"{'TOO TALL' if need > room else '   ok   '} {name}, {where}, {state}: {need / app.k:.0f} of {room / app.k:.0f}")
        if verbose:
            print(f"== {name}, {where}: compact {app.compact}, tallest {worst / app.k:.0f} of {room / app.k:.0f}, dial {app.dial.winfo_reqheight() / app.k:.0f}")
        app._close()
# Settings has one size for every page (settings.SettingsDialog.SIZE), so that it only has to build the one you open
app = A.App(db_path=tmp / "demo.db")
app._open_settings()
app.update()
box = app.settings_win
for name in box.PAGES:
    box.show(name)
    app.update_idletasks()
    w, h = box.inner.winfo_reqwidth() / app.k, box.inner.winfo_reqheight() / app.k
    if w > box.SIZE[0] or h > box.SIZE[1]:
        problems += 1
        print(f"settings page {name}: needs {w:.0f} x {h:.0f}, has {box.SIZE[0]} x {box.SIZE[1]}")
app._close()
print(f"fit check: {problems + len(errs)} problems" + (f"  {errs[:3]}" if errs else ""))
sys.exit(1 if problems or errs else 0)
