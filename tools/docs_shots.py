"""Screenshots for the docs and the README: true captures of the real app with demo data. Its windows are on screen
but almost fully transparent, so nothing gets in your way.
Usage: python tools/docs_shots.py   -> docs/images/*.png"""
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import demo_data                                            # noqa: E402
from grab import grab, settle                               # noqa: E402
from deepwork.util import now_iso                           # noqa: E402
from deepwork.winapi import enable_dpi_awareness            # noqa: E402
from deepwork.app import App                                # noqa: E402
from deepwork import editor, report, revise, settings as S  # noqa: E402

OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp())
demo_data.build(tmp / "demo.db")
enable_dpi_awareness()
app = App(db_path=tmp / "demo.db")
app.attributes("-alpha", 0.01)
settle(app, 0.8)


def save(name, im, crop=None):
    if crop:
        im = im.crop((0, 0, im.width, int(im.height * crop)))
    im.save(OUT / f"{name}.png", optimize=True)
    print("saved", name)


def shot(name, widget, crop=None):
    settle(app)
    save(name, grab(widget), crop)


def page_shot(name, page):
    """Just the page's own column, without the empty window around it."""
    settle(app, 0.5)
    im, m = grab(page.host), page.margin
    left = page.top.winfo_rootx() - page.host.winfo_rootx()
    width = page.winfo_width()
    bottom = page.foot.winfo_rooty() - page.host.winfo_rooty() + page.foot.winfo_height() + m // 2
    save(name, im.crop((max(0, left - m), 0, min(im.width, left + width + m), min(im.height, bottom))))
    page.destroy()


# ---- timer
shot("timer-day-dial", app, 0.97)
app._choose_tag("Economics")
settle(app)
app._topic_menu()
shot("timer-topics", app, 0.97)
app._topic_menu()
app._set_topic(next(t[0] for t in app.store.topics("Economics") if t[2] == "Game theory"))
app._dial_step(-1)
shot("timer-yesterday", app, 0.62)
app._dial_step(1)
app._set_mode("countdown")
app.planned = 50 * 60
app._choose_tag("Economics")
app._draw_ring()
shot("countdown-preview", app, 0.62)
app.set_setting("questions", 4)                              # exam practice: 2 hours, 4 questions
app._set_len(120)
app._toggle()
app.elapsed = 42 * 60
app._tick()
app._hide_notice()
shot("exam-pacing", app, 0.62)
app._toggle()                                              # paused: this session on the dial
start = datetime.now() - timedelta(minutes=66)
app.start_dt = start
app.ev = [(now_iso(start), "start", 0.0, None), (now_iso(start + timedelta(minutes=18)), "pause", 1080.0, None),
          (now_iso(start + timedelta(minutes=26)), "resume", 1080.0, None), (now_iso(start + timedelta(minutes=42)), "pause", 2040.0, 600),
          (now_iso(start + timedelta(minutes=52)), "resume", 2040.0, None), (now_iso(start + timedelta(minutes=60)), "pause", 2520.0, None)]
app._tick()
shot("paused-dial", app, 0.72)
app._toggle()
app._stop("manual")
app._end_post()
app._clear_undo()
app.set_setting("questions", 0)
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
settle(app, 0.5)
shot("mini-mode", app.mini)
app.exit_mini()
app.attributes("-alpha", 0.01)
app._toggle()
app._stop("manual")
shot("after-session", app, 0.97)
app._end_post()
app._clear_undo()
page_shot("shortcuts", S.ShortcutsDialog(app, app))

# ---- settings
app._open_settings()
st = app.settings_win
st.attributes("-alpha", 0.01)
for page in ("Timer", "Progress", "Keyboard & window"):
    st.show(page)
    shot("settings-" + page.split()[0].lower(), st)
st.destroy()

# ---- stats, its pages and the reports
app._open_stats()
sw = app.stats_win
sw.attributes("-alpha", 0.01)
sw.geometry("1200x1000+20+20")
settle(app, 0.6)
for page, _ in sw.PAGES:
    sw._set_page(page)
    shot("stats-" + page.lower(), sw)
sw._set_page("Revision")
sw._jump_to("papers")
settle(app, 1.0)
save("stats-papers", grab(sw), 0.62)
sid = [x for x in app.store.sessions() if x[6]][-1][4]
page_shot("session-details", editor.SessionDetails(sw, app, sid))
page_shot("topics-and-papers", revise.ListsPage(sw, app, tag="Maths"))
goals = editor.GoalsDialog(sw, app.store, app)
goals._set_mode("share")
page_shot("goals", goals)
for name, make in (("report-today", report.TodayReport), ("report-weekly", report.WeeklyReport), ("report-year", report.YearReview)):
    r = make(app)
    settle(app, 0.5)
    save(name, grab(r.c, r.view))                           # exactly what Copy as image gives you
    r.destroy()
app._close()
shutil.rmtree(tmp, ignore_errors=True)
print("done:", len(list(OUT.glob("*.png"))), "images in", OUT)
