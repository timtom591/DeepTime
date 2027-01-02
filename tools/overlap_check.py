"""Text over text, and labels hiding part of a bar, on every Stats page, at the window widths where space is tightest (one and two columns)
and on every period, with over a year of demo data.
Usage: python tools/overlap_check.py   -> must report 0 overlaps"""
import os
os.environ["DEEPWORK_OFFSCREEN"] = "1"
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import demo_data                                   # noqa: E402
from deepwork.winapi import enable_dpi_awareness   # noqa: E402
from deepwork.app import App                       # noqa: E402


def overlaps(c):
    """Pairs of texts on the same line that touch or cross."""
    boxes = sorted((c.bbox(i), c.itemcget(i, "text")) for i in c.find_all()
                   if c.type(i) == "text" and c.itemcget(i, "text").strip() and c.bbox(i))
    out = []
    for n, (a, t1) in enumerate(boxes):
        for b, t2 in boxes[n + 1:]:
            if b[0] >= a[2]:                       # sorted by left edge: nothing further right can touch
                break
            if min(a[3], b[3]) - max(a[1], b[1]) > 3:
                out.append((t1[:40], t2[:40]))
    return out


def watch(sw):
    """Record each draw's bars and label backgrounds (both before scaling). Returns hidden(): labels covering a bar."""
    bars, boxes = [], []
    draw, raster, patch = sw.draw, sw.raster, sw.patch

    def new_draw(*a, **k):
        bars.clear()
        boxes.clear()
        return draw(*a, **k)

    def new_raster(x, y, w, h, rects, *a, **k):
        bars.extend(r[:4] for r in rects)
        return raster(x, y, w, h, rects, *a, **k)

    def new_patch(item, pad=3):
        bb = sw.c.bbox(item)
        boxes.append((bb[0] - pad, bb[1] - 1, bb[2] + pad, bb[3] + 1, sw.c.itemcget(item, "text")))
        return patch(item, pad)
    sw.draw, sw.raster, sw.patch = new_draw, new_raster, new_patch
    return lambda: [(b[4], "covers a bar") for b in boxes
                    if any(min(b[2], r[2]) - max(b[0], r[0]) > 1 and min(b[3], r[3]) - max(b[1], r[1]) > 2 for r in bars)]


tmp = Path(tempfile.mkdtemp())
demo_data.build(tmp / "demo.db", days=430)         # long enough for month labels on 1Y and All
enable_dpi_awareness()
app = App(db_path=tmp / "demo.db")
app.store.set("stats_more", "1")                   # Insights with every chart, also the folded-away ones
for _ in range(5):
    app.update()
app._open_stats()
sw = app.stats_win
hidden = watch(sw)
SIDE = 80                                          # both margins
switches = [sw.MIN_W + SIDE, sw.PAIR_MIN + SIDE, 2 * sw.COL_MIN + sw.GAP + SIDE, 2 * sw.PAIR_MIN + sw.GAP + SIDE]
widths = {int(w * sw.k) + 2 for s in switches for w in (s, s + 25)}       # just past each layout switch
widths |= {int(w * sw.k) for w in range(900, 1700, 100)} | {app.winfo_screenwidth()}
total = draws = 0
for width in sorted(widths):
    sw.geometry(f"{width}x1200")
    app.update()
    for page, _ in sw.PAGES:
        sw._set_page(page)
        for name, days in (sw.PERIODS if page != "Today" else sw.PERIODS[:1]):       # Today has no period
            sw._set_period(days)
            app.update()
            found = overlaps(sw.c) + hidden()
            total += len(found)
            draws += 1
            if found:
                print(f"{width}px ({sw.cols} col) {page}, {name}: {len(found)}, e.g. {found[0]}")
if "--shot" in sys.argv:
    from render import render
    sw._set_page("Insights")
    app.update()
    render(sw, str(tmp / "p.png")).save(sys.argv[sys.argv.index("--shot") + 1])
app._close()
shutil.rmtree(tmp, ignore_errors=True)
print(f"overlap check: {total} overlaps in {draws} page draws at {len(widths)} widths")
