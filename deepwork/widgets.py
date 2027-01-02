"""Shared dark-theme widgets."""
import tkinter as tk

from .config import BG, FG, DIM, PANEL, BORDER, ACCENT, TAG_COLORS, GREEN
from .util import clean_tag, star_points, clip_left, mix


def link(parent, text, cmd, font, fg=DIM, bg=BG, **kw):
    """Clickable text that brightens on hover. Use select() to mark it as chosen."""
    w = tk.Label(parent, text=text, bg=bg, fg=fg, font=font, cursor="hand2", **kw)
    w.sel, w.base = False, fg
    w.bind("<Button-1>", lambda e: cmd())
    w.bind("<Enter>", lambda e: w.config(fg=FG))
    w.bind("<Leave>", lambda e: w.config(fg=FG if w.sel else w.base))
    return w


def select(w, on):
    w.sel = on
    w.config(fg=FG if on else w.base)


def entry(parent, font, text="", width=22, bg=BG):
    e = tk.Entry(parent, bg=bg, fg=FG, insertbackground=FG, bd=0, font=font, width=width,
                 highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
    if text:
        e.insert(0, text)
    return e


class TagMenu(tk.Frame):
    """Dropdown of saved tags, drawn inside the same window (under the tag, or under the pointer);
    calls on_pick(name or None). With editable=True each tag gets rename and remove buttons, and
    on_changed(old, new_or_None) fires after either. Closes on a pick, a click elsewhere, or Esc."""

    def __init__(self, master, store, f_ui, f_small, current, on_pick,
                 anchor=None, editable=False, on_changed=None):
        top = master.winfo_toplevel()
        super().__init__(top, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        self.top = top
        self.store, self.f_ui, self.f_small = store, f_ui, f_small
        self.current, self.on_pick, self.anchor = current, on_pick, anchor
        self.editable, self.on_changed = editable, on_changed
        self.placed = False
        self._pointer = top.winfo_pointerxy()
        old = getattr(top, "_open_tag_dropdown", None)            # only one dropdown at a time
        if old is not None and old.winfo_exists() and old is not self:
            old.destroy()
        top._open_tag_dropdown = self
        if not getattr(top, "_tag_dropdown_bound", False):   # one handler per window, shared by every dropdown
            top.bind("<Button-1>", TagMenu._outside_click, add="+")
            top.bind("<Escape>", TagMenu._escape, add="+")
            top._tag_dropdown_bound = True
        self.fill()

    @staticmethod
    def _open(top):
        m = getattr(top, "_open_tag_dropdown", None)
        return m if m is not None and m.winfo_exists() else None

    @staticmethod
    def _outside_click(e):
        try:
            top = e.widget.winfo_toplevel()
        except (tk.TclError, AttributeError):
            return
        m = TagMenu._open(top)
        if m is None or not m.placed:
            return
        w = e.widget
        while w is not None:                            # a click inside the dropdown (or on its tag) keeps it
            if w is m or w is m.anchor:
                return
            w = getattr(w, "master", None)
        m.destroy()

    @staticmethod
    def _escape(e):
        try:
            m = TagMenu._open(e.widget.winfo_toplevel())
        except (tk.TclError, AttributeError):
            return
        if m is not None:
            m.destroy()

    def _pick(self, name):
        if name:
            self.store.add_tag(name)
        cb = self.on_pick
        self.destroy()
        cb(name)

    def _rename(self, old, new):
        new = clean_tag(new)
        if new and new != old:
            self.store.rename_tag(old, new)
            if self.current == old:
                self.current = new
            if self.on_changed:
                self.on_changed(old, new)
        self.fill()

    def _remove(self, name):
        self.store.remove_tag(name)
        if self.current == name:
            self.current = None
        if self.on_changed:
            self.on_changed(name, None)
        self.fill()

    def _recolor(self, name, colour):
        self.store.set_tag_color(name, colour)
        if self.on_changed:
            self.on_changed(name, name)
        self.fill()

    def fill(self, editing=None, palette=None):
        for w in self.winfo_children():
            w.destroy()
        colours = self.store.tag_colors()

        def row(pady=1):
            f = tk.Frame(self, bg=PANEL)
            f.pack(fill="x", padx=10, pady=pady)
            return f

        link(row((8, 1)), "no subject", lambda: self._pick(None), self.f_ui,
             FG if self.current is None else DIM, PANEL, anchor="w").pack(side="left", fill="x", expand=True)
        names = self.store.tags()
        if self.current and self.current not in names:
            names = [self.current] + names
        target = None
        for name in names:
            r = row()
            if name == editing:
                ed = entry(r, self.f_ui, name)
                ed.pack(side="left", fill="x", expand=True, ipady=2)
                ed.bind("<Return>", lambda ev, o=name, ed=ed: self._rename(o, ed.get()))
                ed.bind("<Escape>", lambda ev: (self.fill(), "break")[1])
                ed.select_range(0, "end")
                target = ed
                continue
            colour = colours.get(name) or FG
            dot = tk.Label(r, text="●", bg=PANEL, fg=colour, font=self.f_ui, cursor="hand2" if self.editable else "")
            dot.pack(side="left", padx=(0, 6))
            if self.editable:                       # click the dot to pick a colour
                dot.bind("<Button-1>", lambda e, n=name: self.fill(palette=None if palette == n else n))
            link(r, name, lambda n=name: self._pick(n), self.f_ui,
                 colour if name == self.current else FG, PANEL, anchor="w").pack(side="left", fill="x", expand=True)
            if self.editable:
                link(r, "×", lambda n=name: self._remove(n), self.f_ui, DIM, PANEL).pack(side="right", padx=(6, 0))
                link(r, "✎", lambda n=name: self.fill(editing=n), self.f_ui, DIM, PANEL).pack(side="right", padx=6)
            if name == palette:
                pr = row((0, 6))
                for swatch in TAG_COLORS:
                    sw = tk.Label(pr, text="●", bg=PANEL, fg=swatch, font=(self.f_ui[0], 14), cursor="hand2")
                    sw.pack(side="left", padx=1)
                    sw.bind("<Button-1>", lambda e, n=name, c=swatch: self._recolor(n, c))
        tk.Label(self, text="new subject  ·  type and press Enter", bg=PANEL, fg=DIM, font=self.f_small,
                 anchor="w").pack(fill="x", padx=10, pady=(10, 2))
        self.new_entry = e = entry(row((0, 10)), self.f_ui)
        e.pack(fill="x", ipady=3)
        e.bind("<Return>", lambda ev: self._pick(clean_tag(e.get())) if clean_tag(e.get()) else None)

        recolour(self, BG, PANEL)                       # fields a touch lighter than the panel
        if not self.placed:                             # place once so its real size is known, then position it
            self.place(x=-2000, y=0, bordermode="outside")
        self.update_idletasks()
        top, w, h = self.top, max(self.winfo_width(), self.winfo_reqwidth()), max(self.winfo_height(), self.winfo_reqheight())
        tx, ty = top.winfo_rootx(), top.winfo_rooty()
        if self.anchor is not None:                     # drop down from the tag (or up, if no room below)
            a = self.anchor
            x = a.winfo_rootx() - tx + a.winfo_width() // 2 - w // 2
            below = a.winfo_rooty() - ty + a.winfo_height() + 4
            above = a.winfo_rooty() - ty - h - 4
            y = below if below + h <= top.winfo_height() or above < 0 else above
        else:                                           # from where you clicked
            x, y = self._pointer[0] - tx - 10, self._pointer[1] - ty + 14
            if y + h > top.winfo_height():
                y = max(0, self._pointer[1] - ty - h - 6)
        x = max(6, min(x, top.winfo_width() - w - 6))
        y = max(6, y)
        self.place(x=x, y=y, bordermode="outside")      # measured from the window edge, not inside its padding
        self.placed = True
        self.tkraise()
        (target or e).focus_set()


class StarRating(tk.Canvas):
    """Five clickable stars with half-star precision, Letterboxd style.
    Left half of a star = half star; clicking the current value clears it. on_change(value or None)."""

    def __init__(self, parent, k, value=None, on_change=None, size=18, bg=BG):
        self.s, self.gap = size * k, 3 * k
        super().__init__(parent, width=int(5 * self.s + 4 * self.gap) + 2, height=int(self.s) + 2,
                         bg=bg, highlightthickness=0, cursor="hand2")
        self.value, self.preview, self.on_change = value, None, on_change
        self.bind("<Motion>", lambda e: self._show(self._at(e.x)))
        self.bind("<Leave>", lambda e: self._show(None))
        self.bind("<Button-1>", lambda e: self._click(self._at(e.x)))
        self.draw()

    def _at(self, x):
        for i in range(5):
            x0 = 1 + i * (self.s + self.gap)
            if x < x0 + self.s + self.gap / 2:
                return i + (0.5 if x < x0 + self.s / 2 else 1.0)
        return 5.0

    def _show(self, v):
        self.preview = v
        self.draw()

    def _click(self, v):
        self.value = None if v == self.value else v
        self.preview = None
        self.draw()
        if self.on_change:
            self.on_change(self.value)

    def set(self, v):
        self.value = v
        self.draw()

    def draw(self):
        self.delete("all")
        v = self.preview if self.preview is not None else (self.value or 0)
        colour = mix(GREEN, "#FFFFFF", 0.25) if self.preview is not None else GREEN
        r = self.s / 2
        for i in range(5):
            cx = 1 + i * (self.s + self.gap) + r
            pts = star_points(cx, 1 + r * 1.05, r, r * 0.48)
            self.create_polygon(pts, fill="#2A2A2A", outline="")
            part = v - i
            if part >= 1:
                self.create_polygon(pts, fill=colour, outline="")
            elif part >= 0.5:
                self.create_polygon(clip_left(pts, cx), fill=colour, outline="")


class HintEntry(tk.Entry):
    """Text box that shows grey hint text while it is empty. value() never returns the hint."""

    def __init__(self, parent, font, hint, width=22, bg=None):
        bg = bg or PANEL
        super().__init__(parent, bg=bg, fg=FG, insertbackground=FG, bd=0, font=font, width=width,
                         highlightthickness=1, highlightbackground=bg, highlightcolor=ACCENT)
        self.hint, self.empty = hint, False
        self.bind("<FocusIn>", self._focus_in, add="+")
        self.bind("<FocusOut>", self._focus_out, add="+")
        self.set_value("")

    def _focus_in(self, _):
        if self.empty:
            self.delete(0, "end")
            self.config(fg=FG)
            self.empty = False

    def _focus_out(self, _):
        if not self.get().strip():
            self.set_value("")

    def value(self):
        return "" if self.empty else self.get().strip()

    def set_value(self, text):
        self.delete(0, "end")
        if text:
            self.insert(0, text)
            self.config(fg=FG)
            self.empty = False
        else:
            self.insert(0, self.hint)
            self.config(fg=DIM)
            self.empty = True



class RoundEntry(HintEntry):
    """HintEntry in a rounded field, blue-edged while you type. The field is a small canvas around it (shell), and that is
    what gets packed, so it is used exactly like the plain one."""

    def __init__(self, parent, font, hint, width=22, k=1.0):
        fill = mix(FG, BG, 0.89)
        self.shell = c = tk.Canvas(parent, bg=BG, highlightthickness=0, cursor="xterm")
        super().__init__(c, font, hint, width=width, bg=fill)
        self.config(highlightthickness=0, justify="center")
        w, h = self.winfo_reqwidth() + int(28 * k), self.winfo_reqheight() + int(14 * k)
        c.config(width=w, height=h)
        smooth_rr(c, 0, 0, w, h, h / 2, ACCENT, tags="edge")
        smooth_rr(c, 1, 1, w - 1, h - 1, (h - 2) / 2, fill)
        c.itemconfig("edge", state="hidden")
        c.create_window(w / 2, h / 2, window=self)
        c.bind("<Button-1>", lambda e: self.after(1, self.focus_set))      # after the window's own "clicked elsewhere" rule
        self.bind("<FocusIn>", lambda e: c.itemconfig("edge", state="normal"), add="+")
        self.bind("<FocusOut>", lambda e: c.itemconfig("edge", state="hidden"), add="+")

    def pack(self, **kw):
        kw.pop("ipady", None)
        self.shell.pack(**kw)

    pack_configure = pack

    def pack_forget(self):
        self.shell.pack_forget()

    def winfo_manager(self):
        return self.shell.winfo_manager()



def round_rect(c, x0, y0, x1, y1, r, **kw):
    """A rounded rectangle on a canvas (smoothed polygon)."""
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
           x0, y1 - r, x0, y0 + r, x0, y0]
    item = c.create_polygon(pts, smooth=True, **kw)
    rec = getattr(c, "_rr", None)                           # Stats and reports: smoothed after scaling
    if rec is not None and r >= 6 and kw.get("fill") and not kw.get("outline"):
        rec.append((item, r, kw["fill"]))
    return item


def smooth_cards(c, k):
    """Give the rounded shapes recorded on this canvas anti-aliased corners (after it has been scaled by k):
    the body as plain rectangles, four small cached corner pieces. A shape that reacts to the mouse stays on top
    without its fill (Tk still counts the inside of an unfilled polygon as part of it)."""
    from .dial import corner_image
    for item, r, fill in getattr(c, "_rr", None) or []:
        if not c.type(item):                                # already gone (a redraw)
            continue
        tags = tuple(t for t in c.gettags(item) if t != "current")
        clickable = bool(c.tag_bind(item)) or any(c.tag_bind(t) for t in tags)
        tags = ("cardpart",) if clickable else tags + ("cardpart",)      # pieces of one card: background, not decoration
        pts = c.coords(item)
        x0, y0 = int(round(min(pts[0::2]))), int(round(min(pts[1::2])))
        x1, y1 = int(round(max(pts[0::2]))), int(round(max(pts[1::2])))
        rr = int(min(round(r * k), (x1 - x0) // 2, (y1 - y0) // 2))
        corners = [(corner_image(c, rr, fill, "nw"), x0, y0), (corner_image(c, rr, fill, "ne"), x1 - rr, y0),
                   (corner_image(c, rr, fill, "se"), x1 - rr, y1 - rr), (corner_image(c, rr, fill, "sw"), x0, y1 - rr)]
        if any(im is None for im, _, _ in corners):
            continue
        new = [c.create_rectangle(x0 + rr, y0, x1 - rr, y1, fill=fill, outline="", tags=tags),
               c.create_rectangle(x0, y0 + rr, x1, y1 - rr, fill=fill, outline="", tags=tags)]
        new += [c.create_image(x, y, image=im, anchor="nw", tags=tags) for im, x, y in corners]
        for it in new:
            c.tag_lower(it, item)
        if clickable:
            c.itemconfig(item, fill="")
        else:
            c.delete(item)
    c._rr = []


def smooth_rr(c, x0, y0, x1, y1, r, fill, tags=()):
    """A rounded rectangle with anti-aliased corners: plain rectangles plus four small corner pictures, which are
    shared by every shape of the same colour (drawing a whole picture per shape made Settings slow to open)."""
    from .dial import corner_image
    x0, y0, x1, y1 = (int(round(v)) for v in (x0, y0, x1, y1))
    rr = int(min(round(r), (x1 - x0) // 2, (y1 - y0) // 2))
    corners = [(corner_image(c, rr, fill, w), x, y) for w, x, y in
               (("nw", x0, y0), ("ne", x1 - rr, y0), ("se", x1 - rr, y1 - rr), ("sw", x0, y1 - rr))]
    if any(im is None for im, _, _ in corners):
        round_rect(c, x0, y0, x1, y1, r, fill=fill, outline="", tags=tags)
        return
    c.create_rectangle(x0 + rr, y0, x1 - rr, y1, fill=fill, outline="", tags=tags)
    c.create_rectangle(x0, y0 + rr, x1, y1 - rr, fill=fill, outline="", tags=tags)
    for im, x, y in corners:
        c.create_image(x, y, image=im, anchor="nw", tags=tags)


class Segmented(tk.Canvas):
    """Apple-style segmented control: a rounded track with the chosen option on a lighter pill."""

    def __init__(self, parent, options, value, on_change, font, k=1.0, bg=BG):
        from tkinter import font as tkfont
        self.options, self.value, self.on_change, self.font, self.k = options, value, on_change, font, k
        f = tkfont.Font(font=font)
        pad = int(14 * k)
        self.h = int(f.metrics("linespace") + 10 * k)
        self.widths = [f.measure(lab) + 2 * pad for _, lab in options]
        super().__init__(parent, width=sum(self.widths) + 4, height=self.h + 4, bg=bg, highlightthickness=0,
                         cursor="hand2")
        self.bind("<Button-1>", self._click)
        self.draw()

    def set(self, value):
        """Select a value; the highlight slides across (ease-out, about 0.1 s) like iOS."""
        if value == self.value:
            return
        old, new = self._span(self.value), self._span(value)
        self.value = value
        if not old or not new or not self.winfo_ismapped():
            return self.draw()
        steps = 6

        def frame(i=1):
            e = 1 - (1 - i / steps) ** 3
            self.draw((old[0] + (new[0] - old[0]) * e, old[1] + (new[1] - old[1]) * e))
            if i < steps:
                self.after(16, frame, i + 1)
        frame()

    def _span(self, value):
        x = 2
        for (val, _), w in zip(self.options, self.widths):
            if val == value:
                return (x, w)
            x += w
        return None

    def cget(self, key):
        if key == "text":
            return next((lab for v, lab in self.options if v == self.value), "")
        return super().cget(key)

    def _click(self, e):
        x = 2
        for (val, _), w in zip(self.options, self.widths):
            if x <= e.x < x + w:
                if val != self.value:
                    self.on_change(val)
                return
            x += w

    def draw(self, highlight=None):
        self.delete("all")
        h = self.h
        smooth_rr(self, 1, 1, sum(self.widths) + 3, h + 3, h / 2, mix(FG, BG, 0.86))
        hl = highlight or self._span(self.value)
        if hl:
            smooth_rr(self, hl[0] + 1, 3, hl[0] + hl[1] - 1, h + 1, (h - 2) / 2, mix(FG, BG, 0.70))
        x = 2
        for (val, lab), w in zip(self.options, self.widths):
            self.create_text(x + w / 2, h / 2 + 2, text=lab, fill=FG if val == self.value else DIM, font=self.font)
            x += w


class RoundButton(tk.Canvas):
    """Round button like the iPhone Clock app: a tinted circle whose colour follows its label
    (start / resume green, pause amber, break blue, stop and undo grey)."""
    TINTS = {"start": "GREEN", "resume": "GREEN", "pause": "AMBER", "break": "ACCENT"}

    def __init__(self, parent, text, cmd, font, k=1.0, *_ignored):
        self._text, self._cmd, self._font = text, cmd, font
        self._size = int(66 * k)
        super().__init__(parent, width=self._size, height=self._size, bg=BG, highlightthickness=0, cursor="hand2")
        self.bind("<Button-1>", lambda e: self._cmd())
        self.bind("<Enter>", lambda e: self._draw(True))
        self.bind("<Leave>", lambda e: self._draw(False))
        self._draw()

    def _tint(self):
        from . import config
        name = self.TINTS.get(self._text)
        return getattr(config, name) if name else mix(FG, BG, 0.35)

    def _draw(self, hover=False):
        self.delete("all")
        s, col = self._size, self._tint()
        from .dial import round_button_image
        img = round_button_image(self, int(s), mix(col, BG, 0.62 if hover else 0.74), mix(col, BG, 0.45))
        if img is not None:                               # smooth, like the dial and the switches
            self._img = img
            self.create_image(0, 0, image=img, anchor="nw")
        else:
            self.create_oval(2, 2, s - 2, s - 2, fill=mix(col, BG, 0.62 if hover else 0.74), outline="")
            self.create_oval(5, 5, s - 5, s - 5, outline=mix(col, BG, 0.45), width=1)
        self.create_text(s / 2, s / 2, text=self._text[:1].upper() + self._text[1:], fill=col, font=self._font,
                         width=s - 12, justify="center")

    def config(self, cnf=None, **kw):
        if "text" in kw:
            self._text = kw.pop("text")
            self._draw()
        kw.pop("fg", None)
        if cnf or kw:
            return super().config(cnf, **kw)

    configure = config

    def cget(self, key):
        return self._text if key == "text" else super().cget(key)



class Card(tk.Canvas):
    """A rounded panel, like an iOS grouped list. Put widgets in .inner (background PANEL)."""

    def __init__(self, parent, k=1.0, radius=12):
        super().__init__(parent, bg=BG, highlightthickness=0)
        self.r, self.pad = int(radius * k), int(4 * k)
        self.inner = tk.Frame(self, bg=PANEL)
        self.win = self.create_window(self.pad, self.pad, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._fit)
        self.bind("<Configure>", self._fit)

    def _fit(self, _=None):
        """At least as big as its contents; as wide as the column when packed with fill='x'."""
        iw, ih = self.inner.winfo_reqwidth() + 2 * self.pad, self.inner.winfo_reqheight() + 2 * self.pad
        if int(self.cget("height")) != ih:
            self.config(height=ih)
        if int(self.cget("width")) < iw:
            self.config(width=iw)
        w = max(self.winfo_width(), iw)
        self.itemconfig(self.win, width=w - 2 * self.pad)
        self.delete("bg")
        smooth_rr(self, 0, 0, w, ih, self.r, PANEL, tags="bg")
        self.tag_lower("bg")


class Switch(tk.Canvas):
    """iOS-style on/off switch: green track with the knob on the right when on."""

    def __init__(self, parent, value, on_change, k=1.0, bg=None):
        self.w, self.h = int(46 * k), int(28 * k)
        super().__init__(parent, width=self.w, height=self.h, bg=bg or PANEL, highlightthickness=0, cursor="hand2")
        self.value, self.on_change = bool(value), on_change
        self.bind("<Button-1>", self._click)
        self.draw()

    def _click(self, _):
        self.value = not self.value
        self._slide()
        self.on_change(self.value)

    def _slide(self, i=1, steps=6):
        """The knob slides and the track fades to green (ease-out, about 0.1 s)."""
        e = 1 - (1 - i / steps) ** 3
        self.draw(e if self.value else 1 - e)
        if i < steps:
            self.after(16, self._slide, i + 1, steps)

    def draw(self, p=None):
        from . import config
        self.delete("all")
        w, h = self.w, self.h
        p = (1.0 if self.value else 0.0) if p is None else p
        track = mix(mix(FG, BG, 0.72), config.GREEN, p)
        d = h - 6
        x = 3 + (w - d - 6) * p
        from .dial import switch_image
        img = switch_image(self, int(w), int(h), track, x, d)     # smooth (anti-aliased), like the dial
        if img is not None:
            self._img = img
            self.create_image(0, 0, image=img, anchor="nw")
            return
        round_rect(self, 1, 1, w - 1, h - 1, (h - 2) / 2, fill=track, outline="")
        self.create_oval(x, 3, x + d, 3 + d, fill="#FFFFFF", outline="")

    def cget(self, key):
        return ("on" if self.value else "off") if key == "text" else super().cget(key)



class PillLabel(tk.Canvas):
    """A fully rounded pill with text (the tag on the timer). Takes text= and fg= like a Label."""

    def __init__(self, parent, font, k=1.0, fill=None):
        from tkinter import font as tkfont
        self._text, self._fg, self._font, self._fill, self.k = "", FG, font, fill or PANEL, k
        self._f = tkfont.Font(font=font)
        super().__init__(parent, height=int(self._f.metrics("linespace") + 14 * k), width=10, bg=BG,
                         highlightthickness=0, cursor="hand2")
        self._draw()

    def _draw(self):
        self.delete("all")
        h = int(self.cget("height"))
        w = self._f.measure(self._text) + int(36 * self.k)
        super().config(width=w)
        smooth_rr(self, 1, 1, w - 1, h - 1, (h - 2) / 2, self._fill)
        self.create_text(w / 2, h / 2, text=self._text, fill=self._fg, font=self._font)

    def config(self, cnf=None, **kw):
        changed = False
        for key in ("text", "fg"):
            if key in kw:
                setattr(self, "_" + key, kw.pop(key))
                changed = True
        for key in ("padx", "pady", "highlightbackground"):
            kw.pop(key, None)
        if changed:
            self._draw()
        if cnf or kw:
            return super().config(cnf, **kw)

    configure = config

    def cget(self, key):
        return {"text": self._text, "fg": self._fg}.get(key) if key in ("text", "fg") else super().cget(key)


def recolour(w, old, new):
    """Give a popup the raised-card look: every old background becomes new; fields a touch lighter."""
    for child in [w] + list(w.winfo_children()):
        try:
            if isinstance(child, tk.Entry):
                child.config(bg=mix(FG, new, 0.90), highlightbackground=mix(FG, new, 0.90))
            elif child.cget("bg") == old:
                child.config(bg=new)
        except tk.TclError:
            pass
        if child is not w:
            recolour(child, old, new)



class Choice(Segmented):
    """Segmented control with the older interface: Choice(parent, font, options, value, on_change, bg).
    Clicking an option selects it and calls on_change(value)."""

    def __init__(self, parent, font, options, value, on_change, bg=BG):
        k = float(parent.tk.call("tk", "scaling")) / (96 / 72)
        self._user_cb = on_change
        super().__init__(parent, options, value, lambda v: self.set(v, True), font, k, bg=bg)

    def set(self, v, user=False):
        Segmented.set(self, v)
        if user and self._user_cb:
            self._user_cb(v)


class PillButton(tk.Canvas):
    """Apple-style button: kind 'primary' (filled accent), 'destructive' (red label) or 'plain'.
    Supports config(text=...) and cget('text') like a Label."""

    def __init__(self, parent, text, cmd, font, kind="plain", k=None, bg=BG):
        from tkinter import font as tkfont
        self.k = k or float(parent.tk.call("tk", "scaling")) / (96 / 72)
        self._text, self._cmd, self._font, self.kind = text, cmd, font, kind
        self._f = tkfont.Font(font=font)
        super().__init__(parent, height=int(self._f.metrics("linespace") + 14 * self.k), width=10, bg=bg,
                         highlightthickness=0, cursor="hand2")
        self.bind("<Button-1>", lambda e: self._cmd())
        self.bind("<Enter>", lambda e: self._draw(True))
        self.bind("<Leave>", lambda e: self._draw(False))
        self._draw()

    def _draw(self, hover=False):
        from . import config
        self.delete("all")
        h = int(self.cget("height"))
        w = self._f.measure(self._text) + int(32 * self.k)
        super().config(width=w)
        if self.kind == "primary":
            fill, fg = mix(config.ACCENT, FG, 0.12 if hover else 0.0), "#FFFFFF"
        else:
            fill = mix(FG, BG, 0.80 if hover else 0.86)
            fg = config.RED if self.kind == "destructive" else FG
        smooth_rr(self, 1, 1, w - 1, h - 1, (h - 2) / 2, fill)
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._font)

    def config(self, cnf=None, **kw):
        changed = False
        if "text" in kw:
            self._text, changed = kw.pop("text"), True
        kw.pop("fg", None)
        if changed:
            self._draw()
        if cnf or kw:
            return super().config(cnf, **kw)

    configure = config

    def cget(self, key):
        return self._text if key == "text" else super().cget(key)



def hatch(c, x0, y0, x1, y1, colour, gap=4.0, width=1.2, tags=None):
    """Diagonal stripes inside a rectangle. Pauses and breaks use patterns rather than colours, so they can
    never clash with a colour someone picks for a tag."""
    h = y1 - y0
    x = x0 - h
    while x < x1:
        ax, ay, bx, by = x, y1, x + h, y0             # 45 degrees: up and to the right
        if ax < x0:
            ay, ax = ay - (x0 - ax), x0
        if bx > x1:
            by, bx = by + (bx - x1), x1
        if bx > ax:
            c.create_line(ax, ay, bx, by, fill=colour, width=width, tags=tags)
        x += gap
