"""Screenshots for the docs, from demo data, drawn off-screen (no windows appear).
Usage: python tools/docs_shots.py   -> docs/images/*.png"""
import os
os.environ["DEEPWORK_OFFSCREEN"] = "1"
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import demo_data                                            # noqa: E402
from render import render                                   # noqa: E402
from deepwork.winapi import enable_dpi_awareness            # noqa: E402
from deepwork.app import App                                # noqa: E402
from deepwork import editor, report, settings as S          # noqa: E402

OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp())
db = tmp / "demo.db"
demo_data.build(db)

enable_dpi_awareness()
app = App(db_path=db)
app.set_setting("hotkey", "off")
for _ in range(6):
    app.update()


def shot(name, widget, crop=None):
    for _ in range(4):
        app.update()
    im = render(widget, str(tmp / f"{name}_full.png"))
    if crop:
        w, h = im.size
        im = im.crop((0, 0, w, int(h * crop)))
    im.save(OUT / f"{name}.png", optimize=True)
    print("saved", name)


# ---- timer
shot("timer-day-dial", app, 0.97)
app._dial_step(-1)
shot("timer-yesterday", app, 0.62)
app._dial_step(1)
app._set_mode("countdown")
app.planned = 50 * 60
app._choose_tag("Economics")
app._draw_ring()
shot("countdown-preview", app, 0.62)
app._set_mode("timer")
app._choose_tag("Maths")
app._toggle()
app.start_dt = datetime.now() - timedelta(minutes=38)
app.ev = [(app.start_dt.isoformat(), "start", 0.0, None)]
app.elapsed = 32 * 60
app._tick()
shot("timer-running", app, 0.97)
app._toggle()
app.cur_pause = 95
app._tick()
shot("timer-paused", app, 0.97)
app.enter_mini()
shot("mini-mode", app.mini)
app.exit_mini()
app._toggle()
app._stop("manual")
shot("after-session", app, 0.97)
app._end_post()
app._clear_undo()

# ---- dialogs and settings
sid = [x for x in app.store.sessions() if x[6]][-1][4]
for name, make in (("session-details", lambda: editor.SessionDetails(app, app, sid)),
                   ("goals", lambda: editor.GoalsDialog(app, app.store, app)),
                   ("shortcuts", lambda: S.ShortcutsDialog(app, app))):
    d = make()
    if name == "goals":
        d._set_mode("share")
    shot(name, d)
    d.destroy()
app._open_settings()
st = app.settings_win
for page in ("Timer", "Progress", "Keyboard & window"):
    st.show(page)
    shot("settings-" + page.split()[0].lower(), st)
st.destroy()

# ---- stats (top of each page)
app._open_stats()
sw = app.stats_win
sw.geometry("1000x900")
app.update()
for page, _ in sw.PAGES:
    sw._set_page(page)
    shot("stats-" + page.lower(), sw)

# ---- reports
for name, make in (("report-today", lambda: report.TodayReport(app)), ("report-weekly", lambda: report.WeeklyReport(app)),
                   ("report-year", lambda: report.YearReview(app))):
    r = make()
    shot(name, r)
    r.destroy()
app._close()
shutil.rmtree(tmp, ignore_errors=True)
print("done:", len(list(OUT.glob("*.png"))), "images in", OUT)
