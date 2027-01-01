"""The ring around the clock, drawn smooth. Tk on Windows draws canvas shapes without anti-aliasing, so curves
look stair-stepped; this paints the ring 3x larger with Pillow and scales it down (anti-aliased), once per change.

Angles here are Pillow's: degrees clockwise from 3 o'clock. 12 o'clock is -90, 6 o'clock is 90."""
import math

try:
    from PIL import Image, ImageDraw, ImageTk
    PROBLEM = None
except ImportError as e:                               # no Pillow: fall back to plain canvas shapes
    Image, PROBLEM = None, f"smooth ring unavailable (Pillow: {e}); using plain drawing"


class Ring:
    """Collect drawing steps for one ring (centre line radius r, stroke width s, in canvas pixels), then show them."""
    SS = 3                                             # supersampling factor

    def __init__(self, canvas, x0, y0, x1, y1, s):
        self.c, self.s = canvas, s
        self.cx, self.cy, self.r = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2
        self.ops = []

    # ---- steps (angles in degrees, clockwise from 3 o'clock)
    def track(self, colour):
        self.ops.append(("ring", colour))

    def arc(self, start, end, colour, share=1.0):
        """share: how much of the ring's width it fills (1 = all of it, less = a thin line along the middle)."""
        if end - start > 0.01:
            self.ops.append(("arc", round(start * 4) / 4, round(end * 4) / 4, colour, share))   # quarter-degree steps

    def radial(self, angle, r0, r1, width, colour):
        self.ops.append(("line", round(angle * 4) / 4, r0, r1, width, colour))

    def dot(self, angle, d, fill, outline, ow):
        self.ops.append(("dot", round(angle * 4) / 4, d, fill, outline, ow))

    # ---- output
    def show(self, tags="ring"):
        """Draw everything: one smooth image (Pillow), or canvas shapes without it. Returns the item ids."""
        if Image is None:
            return self._canvas_fallback(tags)
        key = (round(self.r, 1), self.s, tuple(self.ops))
        cache = getattr(self.c, "_ring_cache", None)
        if not cache or cache[0] != key:
            self.c._ring_cache = (key, self._render())
        img, half = self.c._ring_cache[1]
        item = self.c.create_image(self.cx - half, self.cy - half, image=img, anchor="nw", tags=tags)
        self.c.tag_lower(item)                         # labels and the clock sit on top of it
        return [item]

    def _render(self):
        ss, s, r = self.SS, self.s, self.r
        half = r + s * 0.75 + 3                        # room for the marker dot
        size = int(math.ceil(half * 2))
        im = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        c = size * ss / 2
        ro = (r + s / 2) * ss
        box = (c - ro, c - ro, c + ro, c + ro)
        width = max(1, int(round(s * ss)))
        rgb = lambda col: self._rgb(col)
        for op in self.ops:
            kind = op[0]
            if kind == "ring":
                d.ellipse(box, outline=rgb(op[1]), width=width)
            elif kind == "arc":
                _, a0, a1, col, share = op
                half_w = s * share / 2 * ss
                edge = r * ss + half_w
                abox, aw = (c - edge, c - edge, c + edge, c + edge), max(1, int(round(half_w * 2)))
                if a1 - a0 >= 359.99:
                    d.ellipse(abox, outline=rgb(col), width=aw)
                elif a1 > a0:
                    d.arc(abox, a0, a1, fill=rgb(col), width=aw)
            elif kind == "line":
                _, ang, r0, r1, w, col = op
                t = math.radians(ang)
                d.line([(c + r0 * ss * math.cos(t), c + r0 * ss * math.sin(t)),
                        (c + r1 * ss * math.cos(t), c + r1 * ss * math.sin(t))], fill=rgb(col), width=max(1, int(round(w * ss))))
            elif kind == "dot":
                _, ang, rad, fill, outline, ow = op
                t = math.radians(ang)
                px, py = c + r * ss * math.cos(t), c + r * ss * math.sin(t)
                rr = rad * ss
                d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=rgb(fill),
                          outline=rgb(outline) if outline else None, width=int(ow * ss))
        im = im.resize((size, size), Image.BOX)           # exact 3x: box averaging is smooth and fast
        return ImageTk.PhotoImage(im, master=self.c), size / 2

    def _rgb(self, colour):
        r, g, b = self.c.winfo_rgb(colour)
        return (r // 256, g // 256, b // 256, 255)

    def _canvas_fallback(self, tags):
        """Plain Tk shapes (stair-stepped, but always available)."""
        c, cx, cy, r, s = self.c, self.cx, self.cy, self.r, self.s
        box = (cx - r, cy - r, cx + r, cy + r)
        items = []
        for op in self.ops:
            kind = op[0]
            if kind == "ring":
                items.append(c.create_oval(*box, outline=op[1], width=s, tags=tags))
            elif kind == "arc":
                _, a0, a1, col, share = op
                if a1 - a0 >= 1.5:                     # tiny Windows arcs draw as full circles: skip them
                    items.append(c.create_arc(*box, start=-a0, extent=-(a1 - a0), style="arc", outline=col,
                                              width=s * share, tags=tags))
            elif kind == "line":
                _, ang, r0, r1, w, col = op
                t = math.radians(ang)
                items.append(c.create_line(cx + r0 * math.cos(t), cy + r0 * math.sin(t), cx + r1 * math.cos(t),
                                           cy + r1 * math.sin(t), fill=col, width=w, tags=tags))
            elif kind == "dot":
                _, ang, rad, fill, outline, ow = op
                t = math.radians(ang)
                px, py = cx + r * math.cos(t), cy + r * math.sin(t)
                items.append(c.create_oval(px - rad, py - rad, px + rad, py + rad, fill=fill,
                                           outline=outline or "", width=ow, tags=tags))
        for it in items:
            c.tag_lower(it)
        return items


_switch_cache = {}


def switch_image(widget, w, h, track, knob_x, knob_d):
    """An iOS-style switch drawn smooth: rounded track in `track` colour, white knob (with a faint shadow) whose
    left edge is at knob_x. Cached, so the slide animation costs almost nothing. None without Pillow."""
    if Image is None:
        return None
    key = (id(widget.tk), w, h, track, round(knob_x * 2) / 2, knob_d)   # images belong to one Tk
    img = _switch_cache.get(key)
    if img is None:
        ss = 3
        rgb = lambda col: tuple(v // 256 for v in widget.winfo_rgb(col)) + (255,)
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        dr.rounded_rectangle((ss, ss, (w - 1) * ss, (h - 1) * ss), radius=(h - 2) * ss / 2, fill=rgb(track))
        y = (h - knob_d) / 2
        dr.ellipse((knob_x * ss, (y + 0.8) * ss, (knob_x + knob_d) * ss, (y + knob_d + 0.8) * ss), fill=(0, 0, 0, 55))
        dr.ellipse((knob_x * ss, y * ss, (knob_x + knob_d) * ss, (y + knob_d) * ss), fill=(255, 255, 255, 255))
        img = ImageTk.PhotoImage(im.resize((w, h), Image.BOX), master=widget)
        if len(_switch_cache) > 400:
            _switch_cache.clear()
        _switch_cache[key] = img
    return img


_button_cache = {}


def round_button_image(widget, size, fill, ring):
    """A round button (tinted disc and a thin ring inside it) drawn smooth. Cached. None without Pillow."""
    if Image is None:
        return None
    key = (id(widget.tk), size, fill, ring)                             # images belong to one Tk
    img = _button_cache.get(key)
    if img is None:
        ss = 3
        rgb = lambda col: tuple(v // 256 for v in widget.winfo_rgb(col)) + (255,)
        im = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((2 * ss, 2 * ss, (size - 2) * ss, (size - 2) * ss), fill=rgb(fill))
        d.ellipse((5 * ss, 5 * ss, (size - 5) * ss, (size - 5) * ss), outline=rgb(ring), width=ss)
        img = ImageTk.PhotoImage(im.resize((size, size), Image.BOX), master=widget)
        if len(_button_cache) > 100:
            _button_cache.clear()
        _button_cache[key] = img
    return img


_rr_cache = {}


def round_rect_image(widget, w, h, r, fill):
    """A filled rounded rectangle (pills, segmented controls, cards) drawn smooth. Cached. None without Pillow."""
    w, h = int(round(w)), int(round(h))
    if Image is None or w < 2 or h < 2 or not fill:
        return None
    key = (id(widget.tk), w, h, round(r, 1), fill)
    img = _rr_cache.get(key)
    if img is None:
        ss = 3
        rgb = tuple(v // 256 for v in widget.winfo_rgb(fill)) + (255,)
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        ImageDraw.Draw(im).rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius=max(0, min(r, h / 2, w / 2)) * ss, fill=rgb)
        img = ImageTk.PhotoImage(im.resize((w, h), Image.BOX), master=widget)
        if len(_rr_cache) > 3000:                          # only ever hit after thousands of distinct sizes
            _rr_cache.clear()
        _rr_cache[key] = img
    return img


_corner_cache = {}


def corner_image(widget, r, fill, which):
    """One smooth corner (r x r pixels) of a rounded card: which = nw, ne, se or sw. Cached. None without Pillow."""
    if Image is None or r < 1:
        return None
    key = (id(widget.tk), r, fill, which)
    img = _corner_cache.get(key)
    if img is None:
        ss = 4
        rgb = tuple(v // 256 for v in widget.winfo_rgb(fill)) + (255,)
        im = Image.new("RGBA", (r * ss, r * ss), (0, 0, 0, 0))
        ox = 0 if "w" in which else -r * ss                 # the circle centre sits on the card side of the corner
        oy = 0 if "n" in which else -r * ss
        ImageDraw.Draw(im).ellipse((ox, oy, ox + 2 * r * ss - 1, oy + 2 * r * ss - 1), fill=rgb)
        img = ImageTk.PhotoImage(im.resize((r, r), Image.BOX), master=widget)
        _corner_cache[key] = img
    return img
