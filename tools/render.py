"""Render a Tk window to a PNG without showing it on screen (works with DEEPWORK_OFFSCREEN=1).
Redraws the widget tree itself: frame/label backgrounds, label and entry text, and every canvas item
(rectangles, ovals, arcs, lines, rounded shapes, text, images) using the real Segoe UI fonts.
It is an approximation for design review, not a pixel-perfect screenshot."""
import os
import tempfile
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFont

FONT_DIR = r"C:\Windows\Fonts"
_cache = {}


def _font(tkf, k):
    """PIL font for a Tk font spec."""
    try:
        a = tkfont.Font(font=tkf).actual()
    except tk.TclError:
        a = {"family": "Segoe UI", "size": 9, "weight": "normal"}
    size = a["size"]
    px = int(round(abs(size) if size < 0 else size * k))
    fam = a["family"].lower()
    weight = 700 if a.get("weight") == "bold" else 300 if "light" in fam else 600 if "semib" in fam else 400
    key = (px, weight, "display" in fam)
    if key in _cache:
        return _cache[key]
    f = None
    for name in ("SegUIVar.ttf", "segoeui.ttf"):
        try:
            f = ImageFont.truetype(os.path.join(FONT_DIR, name), max(px, 6))
            try:
                axes = f.get_variation_axes()
                vals = []
                for ax in axes:
                    nm = ax.get("name", b"")
                    nm = nm.decode() if isinstance(nm, bytes) else str(nm)
                    vals.append(weight if "eight" in nm.lower() else (px if "ptical" in nm.lower() else ax["default"]))
                f.set_variation_by_axes(vals)
            except Exception:
                pass
            break
        except OSError:
            continue
    _cache[key] = f or ImageFont.load_default()
    return _cache[key]


def _col(w, c):
    if not c:
        return None
    try:
        r, g, b = w.winfo_rgb(c)
        return (r // 256, g // 256, b // 256)
    except tk.TclError:
        return None


SYMBOLS = set("\u2605\u2606\u2713\u22ef\u25a8\u25cf")          # not in Segoe UI: Windows borrows them from Segoe UI Symbol


def _symbol_font(font):
    from PIL import ImageFont
    try:
        return ImageFont.truetype("seguisym.ttf", font.size)
    except OSError:
        return font


def _runs(txt, font):
    """[(piece, font)]: symbols in the symbol font, everything else in the text's own font."""
    out = []
    for ch in txt:
        f = _symbol_font(font) if ch in SYMBOLS else font
        if out and (out[-1][2] == (ch in SYMBOLS)):
            out[-1][0] += ch
        else:
            out.append([ch, f, ch in SYMBOLS])
    return [(t, f) for t, f, _ in out]


def _put(d, xy, txt, font, fill, anchor="mm", wrap=0.0):
    """Draw text the way Tk does: wrapped at -width, and with symbols from a font that has them."""
    size = lambda t: sum(f.getlength(piece) for piece, f in _runs(t, font))
    lines = []
    for para in txt.split("\n"):
        cur = ""
        for word in para.split(" "):
            nxt = word if cur == "" else cur + " " + word
            if wrap > 0 and cur.strip() and size(nxt) > wrap:
                lines.append(cur.rstrip())
                cur = word
            else:
                cur = nxt
        lines.append(cur)
    asc, desc = font.getmetrics()
    lh, (x, y) = asc + desc, xy
    top = {"t": y, "m": y - lh * len(lines) / 2, "b": y - lh * len(lines)}.get(anchor[1], y - lh * len(lines) / 2)
    for n, line in enumerate(lines):
        w = size(line)
        cx = {"l": x, "m": x - w / 2, "r": x - w}[anchor[0]]
        for piece, f in _runs(line, font):
            d.text((cx, top + n * lh + asc), piece, font=f, fill=fill, anchor="ls")      # one shared baseline
            cx += f.getlength(piece)


ANCHOR = {"center": "mm", "n": "mt", "s": "mb", "e": "rm", "w": "lm", "ne": "rt", "nw": "lt", "se": "rb", "sw": "lb"}


def _is_round_rect(coords):
    """Our round_rect polygons have 12 points with paired corner points."""
    return len(coords) == 24


def _draw_canvas(c, img, ox, oy, k):
    d = ImageDraw.Draw(img)
    for it in c.find_all():
        t = c.type(it)
        if c.itemcget(it, "state") == "hidden":
            continue
        co = c.coords(it)
        pts = [(co[i] + ox, co[i + 1] + oy) for i in range(0, len(co) - 1, 2)]
        opt = lambda o: c.itemcget(it, o) if o in c.itemconfig(it) else ""
        fill, outline = _col(c, opt("fill")), _col(c, opt("outline"))
        width = int(float(opt("width") or 1))
        try:
            if t == "rectangle" and len(pts) == 2:
                if not fill and not (outline and width):
                    continue
                d.rectangle([pts[0], pts[1]], fill=fill, outline=outline if outline and width else None, width=width)
            elif t == "oval" and len(pts) == 2:
                if fill:
                    d.ellipse([pts[0], pts[1]], fill=fill)
                if outline and width:
                    d.ellipse([pts[0], pts[1]], outline=outline, width=width)
            elif t == "arc" and len(pts) == 2:
                start, ext = float(opt("start")), float(opt("extent"))
                a0, a1 = (-start - ext, -start) if ext > 0 else (-start, -start - ext)
                if outline:
                    d.arc([pts[0], pts[1]], a0, a1, fill=outline, width=width)
            elif t == "polygon":
                if _is_round_rect(co):
                    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                    r = abs(pts[1][0] - pts[0][0]) and min(abs(pts[0][0] - min(xs)), (max(ys) - min(ys)) / 2)
                    d.rounded_rectangle([min(xs), min(ys), max(xs), max(ys)], radius=max(0, r), fill=fill)
                elif fill:
                    d.polygon(pts, fill=fill)
            elif t == "line" and len(pts) >= 2:
                d.line(pts, fill=fill or (128, 128, 128), width=width)
            elif t == "text":
                txt = c.itemcget(it, "text")
                if txt:
                    f = _font(c.itemcget(it, "font"), k)
                    _put(d, pts[0], txt, f, fill or (255, 255, 255), ANCHOR.get(c.itemcget(it, "anchor"), "mm"),
                         float(c.itemcget(it, "width") or 0))
            elif t == "image":
                name = c.itemcget(it, "image")
                if name:
                    tmp = os.path.join(tempfile.gettempdir(), "dw_render_img.png")
                    c.tk.call(name, "write", tmp, "-format", "png")
                    im = Image.open(tmp).convert("RGBA")
                    a = c.itemcget(it, "anchor")
                    x, y = pts[0]
                    if a == "center":
                        x, y = x - im.width / 2, y - im.height / 2
                    img.paste(im, (int(x), int(y)), im)
        except Exception:
            continue


def render(top, path):
    """Render a Tk toplevel (and everything inside it) to a PNG."""
    top.update_idletasks()
    k = float(top.tk.call("tk", "scaling"))
    W, H = top.winfo_width(), top.winfo_height()
    img = Image.new("RGB", (W, H), _col(top, top.cget("bg")) or (0, 0, 0))
    tx, ty = top.winfo_rootx(), top.winfo_rooty()

    def walk(w):
        for ch in w.winfo_children():
            if isinstance(ch, (tk.Toplevel, tk.Menu)) or not ch.winfo_ismapped():
                continue
            x, y = ch.winfo_rootx() - tx, ch.winfo_rooty() - ty
            cw, chh = ch.winfo_width(), ch.winfo_height()
            d = ImageDraw.Draw(img)
            try:
                bg = _col(ch, ch.cget("bg"))
                if bg and not isinstance(ch, tk.Canvas):
                    d.rectangle([x, y, x + cw - 1, y + chh - 1], fill=bg)
            except tk.TclError:
                pass
            if isinstance(ch, tk.Canvas):
                bg = _col(ch, ch.cget("bg"))
                if bg:
                    d.rectangle([x, y, x + cw - 1, y + chh - 1], fill=bg)
                ox, oy = x - ch.canvasx(0), y - ch.canvasy(0)
                sub = img.crop((x, y, x + cw, y + chh))
                _draw_canvas(ch, sub, ox - x, oy - y, k)
                img.paste(sub, (x, y))
            elif isinstance(ch, tk.Entry):
                txt = ch.get()
                if txt:
                    _put(d, (x + 4, y + chh / 2), txt, _font(ch.cget("font"), k), _col(ch, ch.cget("fg")), "lm")
            elif isinstance(ch, tk.Label):
                txt = ch.cget("text")
                if txt:
                    a = {"w": "lm", "e": "rm"}.get(str(ch.cget("anchor")), "mm")
                    px = x + (int(ch.cget("padx") or 0) + 2 if a == "lm" else cw - 2 if a == "rm" else cw / 2)
                    _put(d, (px, y + chh / 2), txt, _font(ch.cget("font"), k), _col(ch, ch.cget("fg")), a)
            walk(ch)
    walk(top)
    img.save(path)
    return img
