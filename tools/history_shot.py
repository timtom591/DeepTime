"""Screenshot one historical version of the app, off-screen.
    python tools/history_shot.py <extracted version folder> <out.png> <label>
The old code is imported from the extracted folder and run on a copy of your data; windows are forced
off-screen from here (old versions predate the test mode), then drawn with tools/render.py."""
import os
import re
import shutil
import sys
import tempfile
import tkinter as tk

SRC, OUT, LABEL = sys.argv[1], sys.argv[2], sys.argv[3]
TOOLS = os.path.dirname(os.path.abspath(__file__))
REAL_DB = os.path.join(os.path.dirname(TOOLS), "data", "deepwork.db")

# ---- every window off-screen, no taskbar button (applied before the old app is imported)
OFF = "+-20000+-20000"
_geo = tk.Wm.wm_geometry


def _off(self, g=None):
    if g:
        g = re.sub(r"[+-]-?\d+[+-]-?\d+$", "", g) + OFF
    return _geo(self, g)


tk.Wm.wm_geometry = tk.Wm.geometry = _off
for _cls in (tk.Tk, tk.Toplevel):
    def _wrap(orig):
        def __init__(self, *a, **kw):
            orig(self, *a, **kw)
            try:
                _geo(self, OFF)
                self.attributes("-toolwindow", True)
            except tk.TclError:
                pass
        return __init__
    _cls.__init__ = _wrap(_cls.__init__)

sys.path.insert(0, SRC)
sys.path.insert(0, TOOLS)
from render import render                                  # noqa: E402  (today's renderer)
from PIL import Image, ImageDraw, ImageFont                # noqa: E402
from deepwork.winapi import enable_dpi_awareness           # noqa: E402  (the old version's code)
from deepwork.app import App                               # noqa: E402

tmp = tempfile.mkdtemp(prefix="dw_hist_")
db = os.path.join(tmp, "deepwork.db")
shutil.copy(REAL_DB, db)
enable_dpi_awareness()
app = App(db_path=db)
try:
    app.set_setting("hotkey", "off")
except Exception:
    pass
for _ in range(8):
    app.update()
shots = [render(app, os.path.join(tmp, "timer.png"))]
def open_stats():
    app._open_stats()
    sw = app.stats_win
    sw.geometry("900x700")
    for _ in range(8):
        app.update()
    return render(sw, os.path.join(tmp, "stats.png"))


try:
    shots.append(open_stats())
except Exception:
    # early versions only knew whole-star ratings: round them in this private copy and try again
    try:
        try:
            app.stats_win.destroy()
        except Exception:
            pass
        app.store.c.execute("UPDATE sessions SET focus_rating = CAST(ROUND(focus_rating) AS INTEGER) "
                            "WHERE focus_rating IS NOT NULL")
        app.store.c.commit()
        shots.append(open_stats())
        print("(ratings rounded to whole stars for this version)")
    except Exception as e:
        print("stats not rendered:", e)

# side by side under a title bar with the version
H = max(s.height for s in shots)
W = sum(s.width for s in shots) + 30 * (len(shots) + 1)
sheet = Image.new("RGB", (W, H + 70), (24, 24, 26))
d = ImageDraw.Draw(sheet)
try:
    f = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 30)
except OSError:
    f = ImageFont.load_default()
d.text((30, 18), f"Deep Work {LABEL}", font=f, fill=(245, 245, 247))
x = 30
for s in shots:
    sheet.paste(s, (x, 60))
    x += s.width + 30
sheet.save(OUT)
print("saved", OUT, sheet.size)
try:
    app._close()
except Exception:
    try:
        app.destroy()
    except Exception:
        pass
shutil.rmtree(tmp, ignore_errors=True)
