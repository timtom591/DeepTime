"""Readability check: text drawn over bars, lines, arcs or coloured blocks (not its own card or pill).
Usage: python tools/readability.py   -> prints each problem with where it is."""
import os
os.environ["DEEPWORK_OFFSCREEN"] = "1"
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deepwork.winapi import enable_dpi_awareness   # noqa: E402
from deepwork.app import App                        # noqa: E402
from deepwork import report                         # noqa: E402

D = Path(os.environ.get("TEMP", "/tmp")) / "dw_read"
shutil.rmtree(D, ignore_errors=True)
D.mkdir()
src = Path(__file__).resolve().parents[1] / "data" / "deepwork.db"
shutil.copy(src, D / "copy.db")


def colour_of(c, item):
    t = c.type(item)
    try:
        if t in ("rectangle", "oval", "polygon"):
            return c.itemcget(item, "fill")
        if t == "arc":
            return c.itemcget(item, "fill") or c.itemcget(item, "outline")
        if t == "line":
            return c.itemcget(item, "fill")
    except Exception:
        return ""
    return ""


def check(name, c):
    """Text whose box overlaps a coloured shape that doesn't contain it (a card or pill would contain it)."""
    problems = []
    bg = {c.cget("bg").lower()}
    items = c.find_all()
    shapes = []
    for it in items:
        t = c.type(it)
        if t not in ("rectangle", "oval", "polygon", "line", "arc", "image"):
            continue
        if c.itemcget(it, "state") == "hidden" or "cardpart" in c.gettags(it):
            continue
        bb = c.bbox(it)
        if not bb:
            continue
        col = colour_of(c, it).lower() if t != "image" else "image"
        if not col or col in bg:
            continue
        shapes.append((it, bb, col, t))
    for it in items:
        if c.type(it) != "text" or not c.itemcget(it, "text").strip() or c.itemcget(it, "state") == "hidden":
            continue
        tb = c.bbox(it)
        if not tb:
            continue
        tx0, ty0, tx1, ty1 = tb
        area = max(1, (tx1 - tx0) * (ty1 - ty0))
        order = {i: n for n, i in enumerate(items)}
        # filled shapes that contain the text (its card, pill, tile or patch): anything drawn before the top one is hidden
        cover = max([order[sh] for sh, (x0, y0, x1, y1), col, t in shapes if t in ("rectangle", "polygon", "oval", "image")
                     and x0 <= tx0 + 1 and y0 <= ty0 + 1 and x1 >= tx1 - 1 and y1 >= ty1 - 1] or [-1])
        for sh, (x0, y0, x1, y1), col, t in shapes:
            if x0 <= tx0 + 1 and y0 <= ty0 + 1 and x1 >= tx1 - 1 and y1 >= ty1 - 1:
                continue                                  # the card / pill / tile the text sits on
            if order[sh] < cover:
                continue                                  # hidden behind the card or patch under the text
            ox = max(0, min(tx1, x1) - max(tx0, x0))
            oy = max(0, min(ty1, y1) - max(ty0, y0))
            if t == "line":                               # thin lines: any real crossing counts
                hit = ox > 2 and oy > 2
            else:
                hit = ox * oy > 0.12 * area
            if hit:
                problems.append((name, c.itemcget(it, "text")[:50], t, col, int(tx0), int(ty0)))
                break
    return problems


enable_dpi_awareness()
app = App(db_path=D / "copy.db")
app.store.set("stats_more", "1")                   # every chart, also the folded-away ones
app.set_setting("hotkey", "off")
for _ in range(5):
    app.update()
found = []
found += check("timer (idle)", app.dial)
tags = app.store.tags()
app._choose_tag(tags[0] if tags else None)
app._toggle()
app.elapsed = (app.avg or 1500) * 0.6
app._tick()
app.update()
found += check("timer (running)", app.dial)
app._toggle()
app._stop("manual")
app._end_post()
app._clear_undo()
app._dial_step(-1)
app.update()
found += check("timer (yesterday)", app.dial)
app._dial_step(1)
app._open_stats()
sw = app.stats_win
sw.geometry("900x900")
app.update()
for page, _ in sw.PAGES:
    sw._set_page(page)
    app.update()
    found += check("stats: " + page, sw.c)
for name, make in (("weekly report", lambda: report.WeeklyReport(app)), ("today report", lambda: report.TodayReport(app)),
                   ("year in review", lambda: report.YearReview(app))):
    r = make()
    app.update()
    found += check(name, r.c)
    r.destroy()
app._close()

if not found:
    print("readability: 0 problems")
else:
    seen = set()
    for f in found:
        key = f[:3]
        if key in seen:
            continue
        seen.add(key)
        print(f"{f[0]:18s} | text '{f[1]}' over a {f[2]} ({f[3]}) at {f[4]},{f[5]}")
    print(f"readability: {len(seen)} distinct problems")
