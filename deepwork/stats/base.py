"""The stats window: setup, drawing primitives, scrolling, filters, jump bar and actions."""
import os
import tkinter as tk
import tkinter.font as tkfont
from collections import defaultdict
from datetime import date, datetime, timedelta
from ..config import (ACCENT, ACCENT2, APP_VERSION, BG, DIM, EXPORT_DIR, FG, GREEN, GRID, HEAT_MIN, RED, UNTAGGED)
from ..editor import GoalsDialog, SessionDialog
from ..util import bar_color, mix, split
from ..widgets import TagMenu, link
from .common import SECTION_FN, SECTION_LABEL, SectionsDialog, format_layout, parse_layout
from .charts import ChartsMixin
from .today import TodayMixin
from .review import ReviewMixin
from .calendar import CalendarMixin
from .analysis import AnalysisMixin


class Stats(ChartsMixin, TodayMixin, ReviewMixin, CalendarMixin, AnalysisMixin, tk.Toplevel):
    """Statistics window."""

    PERIODS = [("1 month", 30), ("3 months", 91), ("1 year", 365), ("all", None)]

    W, X = 720, 40   # drawing width (recomputed from the window on every draw) and left margin

    MIN_W = 640      # narrowest layout; below this the tables would overlap

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(f"Deep Work · Stats · v{APP_VERSION}")
        self.configure(bg=BG)
        self.k = app.k
        self.geometry(f"{int(780 * self.k)}x{int(860 * self.k)}")
        self.minsize(int((self.MIN_W + 2 * self.X) * self.k), int(400 * self.k))
        self.f_title, self.f_head = (app.thin, 20), (app.ui, 12)
        self.f_ui, self.f_small, self.f_note = app.f_ui, app.f_small, (app.ui, 9, "italic")
        self.f_big, self.f_big_stars = (app.thin, 22), (app.ui, 14)
        self.ui_font = tkfont.Font(font=self.f_ui)
        self.small_font = tkfont.Font(font=self.f_small)
        self.sub_end = {}                                           # section y -> x where its subtitle ends
        self.jump = tk.Frame(self, bg=BG)                           # jump-to-section links
        self.jump.pack(fill="x", pady=(int(8 * self.k), int(2 * self.k)))
        self.anchors, self.anchor_h, self._jump_key = {}, {}, None
        self.c = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.c.pack(fill="both", expand=True)
        self.c.configure(yscrollincrement=1)          # scroll in single pixels so motion can be eased
        self._pending, self._scroll_job = 0.0, None
        self.bind("<MouseWheel>", lambda e: self._smooth(-e.delta / 120 * 100))   # ~100 px per notch
        self.bind("<Up>", lambda e: self._smooth(-80))
        self.bind("<Down>", lambda e: self._smooth(80))
        self.bind("<Prior>", lambda e: self._smooth(-0.9 * self.c.winfo_height() / self.k))
        self.bind("<Next>", lambda e: self._smooth(0.9 * self.c.winfo_height() / self.k))
        self.bind("<Left>", lambda e: self._cal_step(-1))         # ← / → step the calendar period
        self.bind("<Right>", lambda e: self._cal_step(1))
        self.bind("<Home>", lambda e: self.c.yview_moveto(0))
        self.bind("<End>", lambda e: self.c.yview_moveto(1))
        self._resize_job, self._drawn_w = None, None
        self.c.bind("<Configure>", self._on_resize)
        self.period, self.year, self.tag_filter = 91, date.today().year, None
        self.n_recent, self.pop, self.status_msg = 5, None, ""
        self.search = ""
        self._live_job = self.after(60_000, self._live_tick)   # live refresh while a session runs
        self.mode = app.store.get("chart_mode") or "bars"          # bars | lines
        self.review_kind, self.review_offset = "week", 0            # 0 = current period, -1 = previous ...
        self.cal_kind, self.cal_offset = "year", 0                  # calendar heatmap: year | month | week
        self.reload()

    # ------------------------------------------------------------ data
    def reload(self):
        st = self.app.store
        self.all_iv, self.all_ss = st.intervals(), st.sessions()
        if self.app.running:                          # include the session in progress (live stats)
            self.all_iv = self.all_iv + self.app.live_intervals()
            self.all_ss = self.all_ss + [self.app.live_session()]
        self.tag_list, self.goals = st.stat_tags(), st.goals()
        self.colors, self.deadlines = st.tag_colors(), st.deadlines()
        self.day_all, self.tag_day = defaultdict(float), defaultdict(float)
        for a, b, lab in self.all_iv:
            for s, sec in split(a, b, "day"):
                self.day_all[s.date()] += sec
                self.tag_day[(lab, s.date())] += sec
        if self.tag_filter not in self.tag_list:
            self.tag_filter = None
        self.apply_filter()

    def apply_filter(self):
        t = self.tag_filter
        self.iv = [x for x in self.all_iv if t is None or x[2] == t]
        self.ss = [x for x in self.all_ss if t is None or x[2] == t]
        self.by_day = defaultdict(float)
        for a, b, _ in self.iv:
            for s, sec in split(a, b, "day"):
                self.by_day[s.date()] += sec
        self.draw()

    # ------------------------------------------------------------ drawing primitives
    def text(self, x, y, t, color=FG, font=None, anchor="w", width=None):
        kw = {"width": width * self.k} if width else {}
        return self.c.create_text(x, y, text=t, fill=color, font=font or self.f_small, anchor=anchor, **kw)

    def fit(self, text, max_w, font=None):
        """Shorten text with '…' so it is at most max_w (unscaled px) wide."""
        f = self.small_font if font == self.f_small else self.ui_font
        if f.measure(text) / self.k <= max_w:
            return text
        while text and f.measure(text + "…") / self.k > max_w:
            text = text[:-1]
        return text.rstrip() + "…"

    def _summary(self, item, text):
        """Fill a summary line that also serves as the section's hover read-out (restored on leave)."""
        self.c.itemconfig(item, text=text)
        self.tip_restore[item] = (text, DIM)

    def tipset(self, tip, msg):
        """Hover read-out, shortened so it never runs over the section title."""
        if tip in getattr(self, "tip_restore", {}):
            text, colour = self.tip_restore[tip]
            self.c.itemconfig(tip, text=msg or text, fill=ACCENT2 if msg else colour)
            return
        self.c.itemconfig(tip, text=self.fit(msg or "", self.W - 190, self.f_small))

    def measure(self, s):
        return self.ui_font.measure(s) / self.k

    def section(self, y, title, subtitle=""):
        self.text(self.X, y, title, FG, self.f_head)
        if subtitle:
            self.text(self.X, y + 20, subtitle, DIM)
            self.sub_end[y] = self.X + self.small_font.measure(subtitle) / self.k + 24
        return self.text(self.X + self.W - 20, y, "", ACCENT2, anchor="e")   # hover read-out

    def hover(self, item, tip, msg):
        self.c.tag_bind(item, "<Enter>", lambda e: self.tipset(tip, msg))
        self.c.tag_bind(item, "<Leave>", lambda e: self.c.itemconfig(tip, text=""))

    def clickable(self, item, fn):
        self.c.tag_bind(item, "<Button-1>", lambda e: fn())
        self.c.tag_bind(item, "<Enter>", lambda e: self.c.config(cursor="hand2"))
        self.c.tag_bind(item, "<Leave>", lambda e: self.c.config(cursor=""))

    def raster(self, x, y, w, h, rects, describe=None, tip=None):
        """Paint many rectangles into ONE image item. Hundreds of separate canvas rectangles are
        what made scrolling slow; an image is a single fast blit. Hover is worked out from the
        mouse position: describe(px, py) -> tooltip text, with px, py relative to the box."""
        k = self.k
        img = tk.PhotoImage(width=max(1, round(w * k)), height=max(1, round(h * k)))
        for x0, y0, x1, y1, colour in rects:
            a, b, c2, d = (round((x0 - x) * k), round((y0 - y) * k), round((x1 - x) * k), round((y1 - y) * k))
            if c2 > a and d > b:
                img.put(colour, to=(a, b, c2, d))
        self.images.append(img)                      # Tk forgets images nobody references
        item = self.c.create_image(x, y, image=img, anchor="nw")
        if describe and tip is not None:
            def motion(e):
                px, py = self.c.canvasx(e.x) / k - x, self.c.canvasy(e.y) / k - y
                self.tipset(tip, describe(px, py))
            self.c.tag_bind(item, "<Motion>", motion)
            self.c.tag_bind(item, "<Leave>", lambda e: self.c.itemconfig(tip, text=""))
        return item

    def legend(self, sy, series):
        """Tag colour key on the section's subtitle line, right-aligned. Long names are shortened;
        if the key still doesn't fit, the rest are summarised as '+N more'."""
        right, left, y = self.X + self.W, self.sub_end.get(sy, self.X), sy + 20
        items = [(self.fit(name or "untagged", 110, self.f_small), colour) for name, colour, _ in series]
        widths = [11 + self.small_font.measure(lab) / self.k + 14 for lab, _ in items]
        keep, more_w = len(items), 0
        while keep and sum(widths[:keep]) + more_w > right - left:
            keep -= 1
            more_w = 60
        x = right - sum(widths[:keep]) - more_w
        for (lab, colour), w in zip(items[:keep], widths):
            self.text(x, y, "●", colour)
            self.text(x + 11, y, lab, DIM)
            x += w
        if keep < len(items):
            self.text(x, y, f"+{len(items) - keep} more", DIM)

    def order(self):
        return [self.tag_filter] if self.tag_filter else self.tag_list + [None]

    def nav(self, x, y, label, step, can_back, can_fwd, reset=None):
        """[‹]  label  [›]  (back to now): real buttons with a generous click area and hover state."""
        c = self.c

        def button(bx, text, enabled, cb):
            w = max(28, self.measure(text) + 16)
            r = c.create_rectangle(bx, y - 11, bx + w, y + 11, fill="#1A1A1A" if enabled else BG,
                                   outline="#2C2C2C" if enabled else "#1A1A1A")
            t = self.text(bx + w / 2, y, text, FG if enabled else GRID, self.f_ui, anchor="center")
            if enabled:
                for it in (r, t):
                    c.tag_bind(it, "<Button-1>", lambda e: cb())
                    c.tag_bind(it, "<Enter>", lambda e: (c.config(cursor="hand2"), c.itemconfig(r, fill="#2A2A2A")))
                    c.tag_bind(it, "<Leave>", lambda e: (c.config(cursor=""), c.itemconfig(r, fill="#1A1A1A")))
            return bx + w

        bx = button(x, "‹", can_back, lambda: step(-1)) + 10
        self.text(bx, y, label, FG, self.f_ui)
        bx = button(bx + self.measure(label) + 10, "›", can_fwd, lambda: step(1))
        if reset:
            it = self.text(bx + 12, y, "back to now", ACCENT2, self.f_small)
            self.clickable(it, reset)
            bx += 12 + self.small_font.measure("back to now") / self.k
        return bx

    def pill(self, x, y, w, f, h=6):
        self.c.create_line(x, y, x + w, y, width=h * self.k, capstyle="round", fill="#1E1E1E")
        if f > 0:
            self.c.create_line(x, y, x + w * min(f, 1.0) + 0.01, y, width=h * self.k,
                               capstyle="round", fill=bar_color(f))

    def delta(self, x, y, a, b, absolute=False):
        """'▲ +12%' / '▼ -0.4' comparison read-out."""
        if a is None or b is None:
            txt, col = "–", DIM
        elif not absolute and b == 0:
            txt, col = ("new", GREEN) if a else ("–", DIM)
        else:
            d = a - b if absolute else (a - b) / b * 100
            if abs(d) < (0.05 if absolute else 1):
                txt, col = "→ same", DIM
            else:
                txt = f"{'▲' if d > 0 else '▼'} {d:+.1f}" if absolute else f"{'▲' if d > 0 else '▼'} {d:+.0f}%"
                col = GREEN if d > 0 else RED
        self.text(x, y, txt, col, self.f_ui)

    # ------------------------------------------------------------ full redraw
    def draw(self):
        c = self.c
        c.delete("all")
        self.images = []
        self.sub_end = {}
        self.tip_restore = {}                        # summary lines that double as hover read-outs
        cw = c.winfo_width()
        if cw > 1:                                   # fit the layout to the window width
            self.W = max(self.MIN_W, cw / self.k - 2 * self.X)
        self._drawn_w = cw
        self.today = today = date.today()
        self.days = self.period or max(1, (today - (min(self.by_day) if self.by_day else today)).days + 1)
        self.cutoff = today - timedelta(days=self.days - 1)
        self.cut_dt = datetime.combine(self.cutoff, datetime.min.time())
        y = self._header(28)
        self.anchors, self.anchor_h = {}, {}
        for key, shown in self.layout():               # order and visibility: "⋯ sections"
            if shown:
                y0 = y
                y = getattr(self, SECTION_FN[key])(y)
                self.anchors[key], self.anchor_h[key] = y0, y - y0
        c.scale("all", 0, 0, self.k, self.k)
        c.config(scrollregion=(0, 0, (self.W + 2 * self.X) * self.k, (y + 20) * self.k))
        self._build_jump()

    # ------------------------------------------------------------ sections, jump bar
    def layout(self):
        return parse_layout(self.app.store.get("stats_layout"))

    def set_layout(self, order):
        self.app.store.set("stats_layout", format_layout(order))
        self._jump_key = None
        top = self.c.yview()[0]
        self.draw()
        self.c.yview_moveto(top)

    def _customise(self):
        if getattr(self, "_sec_dlg", None) is not None and self._sec_dlg.winfo_exists():
            self._sec_dlg.lift()
            return
        self._sec_dlg = SectionsDialog(self)

    def _jump_to(self, key):
        y = self.anchors.get(key)
        if y is None:
            return
        total = float(str(self.c.cget("scrollregion")).split()[3] or 1)
        self.c.yview_moveto(max(0.0, (y - 14) * self.k) / total)

    def _build_jump(self):
        """Links along the top that jump to each section, wrapping onto a second row if narrow."""
        keys = [k for k in self.anchors if self.anchor_h.get(k, 0) > 2]
        avail = max(200, self.c.winfo_width() - 2 * self.X * self.k)
        key = (tuple(keys), int(avail // 20))
        if key == getattr(self, "_jump_key", None):
            return
        self._jump_key = key
        for w in self.jump.winfo_children():
            w.destroy()
        items = [(SECTION_LABEL[k], lambda k=k: self._jump_to(k)) for k in keys] + [("⋯ sections", self._customise)]
        row, used, gap = None, avail + 1, 14 * self.k
        for lab, fn in items:
            w = self.small_font.measure(lab) + gap + 8 * self.k
            if used + w > avail:
                row = tk.Frame(self.jump, bg=BG)
                row.pack(anchor="w", padx=(int(self.X * self.k), 0))
                used = 0
            link(row, lab, fn, self.f_small, ACCENT2 if fn == self._customise else DIM).pack(
                side="left", padx=(0, int(gap)))
            used += w

    def _smooth(self, dist):
        """Queue a scroll of dist (unscaled px) and glide there: each frame covers a third of
        what is left, so quick wheel flicks accumulate and everything eases out."""
        self._pending += dist * self.k
        if self._scroll_job is None:
            self._scroll_step()

    def _scroll_step(self):
        step = self._pending / 3 if abs(self._pending) > 3 else self._pending
        n = int(round(step))
        if n:
            self.c.yview_scroll(n, "units")
        self._pending -= n if n else self._pending
        self._scroll_job = self.after(10, self._scroll_step) if abs(self._pending) >= 1 else None
        if self._scroll_job is None:
            self._pending = 0.0

    def destroy(self):
        """Cancel pending resize / scroll animations so nothing fires after the window is gone."""
        for job in (getattr(self, "_resize_job", None), getattr(self, "_scroll_job", None),
                    getattr(self, "_live_job", None)):
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
        super().destroy()

    def _live_tick(self):
        """While a session runs, refresh once a minute (keeping the scroll position)."""
        if self.app.running:
            top = self.c.yview()[0]
            self.reload()
            self.c.yview_moveto(top)
        self._live_job = self.after(60_000, self._live_tick)

    def click_edit(self, item, when, manual=None):
        """Clicking a timeline block opens that session's edit dialog."""
        def go():
            sid = self.app.store.session_at(when, manual)
            if sid:
                self._edit_session(sid)
        self.c.tag_bind(item, "<Button-1>", lambda e: go())
        self.c.tag_bind(item, "<Enter>", lambda e: self.c.config(cursor="hand2"), add="+")
        self.c.tag_bind(item, "<Leave>", lambda e: self.c.config(cursor=""), add="+")

    def _on_resize(self, e):
        """Redraw to the new width, debounced so dragging the edge stays smooth."""
        if self._drawn_w is not None and abs(e.width - self._drawn_w) < 2:
            return                                   # height-only change: scrolling covers it
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(120, self._redraw_keep_scroll)

    def _redraw_keep_scroll(self):
        self._resize_job = None
        top = self.c.yview()[0]
        self.draw()
        self.c.yview_moveto(top)

    def _header(self, y):
        X, W = self.X, self.W
        self.text(X, y, "Statistics", FG, self.f_title)
        ax = X + 150
        for lab, fn in (("+ add session", self._add_session), ("goals", self._edit_goals), ("export", self._export)):
            it = self.text(ax, y + 4, lab, DIM, self.f_ui)
            self.clickable(it, fn)
            ax += self.measure(lab) + 18
        px = X + W
        for name, d in reversed(self.PERIODS):
            it = self.text(px, y + 4, name, FG if d == self.period else DIM, self.f_ui, anchor="e")
            self.clickable(it, lambda d=d: self._set_period(d))
            px -= self.measure(name) + 18
        if self.status_msg:
            self.text(X + W, y + 28, self.status_msg, ACCENT2, anchor="e")
        if self.tag_list:
            y += 40
            tx = X
            for name in [None] + self.tag_list:
                lab = "all tags" if name is None else "#" + name
                if name is None:
                    fg = ACCENT2 if self.tag_filter is None else DIM
                else:
                    fg = self.col(name) if name == self.tag_filter else mix(self.col(name), BG, 0.45)
                it = self.text(tx, y, lab, fg, self.f_ui)
                self.clickable(it, lambda n=name: self._set_tag(n))
                tx += self.measure(lab) + 18
                if tx > X + W - 170:
                    tx, y = X, y + 22
        if not self.tag_list:
            y += 40
        px = X + W                                   # bars / lines switch
        for mode in ("lines", "bars"):
            it = self.text(px, y, mode, FG if self.mode == mode else DIM, self.f_ui, anchor="e")
            self.clickable(it, lambda m=mode: self._set_chart_mode(m))
            px -= self.measure(mode) + 14
        self.text(px, y, "view", DIM, anchor="e")
        return y + 52

    def col(self, tag):
        """A tag's colour; untagged is grey."""
        return UNTAGGED if tag is None or tag == "untagged" else (self.colors.get(tag) or ACCENT)

    @staticmethod
    def _level(mins):
        return max(i for i, t in enumerate(HEAT_MIN) if mins >= t) if mins > 0 else 0

    def _set_cal_kind(self, k):
        self.cal_kind, self.cal_offset = k, 0
        self.draw()

    WEEKDAYS = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]

    # ------------------------------------------------------------ actions
    def _changed(self):
        self.reload()
        self.app.refresh()

    def _add_session(self):
        SessionDialog(self, self.app.store, self.app, on_saved=self._changed)

    def _edit_session(self, sid):
        SessionDialog(self, self.app.store, self.app, sid=sid, on_saved=self._changed)

    def _edit_goals(self):
        GoalsDialog(self, self.app.store, self.app, on_saved=self._changed)

    def _export(self):
        folder = EXPORT_DIR / datetime.now().strftime("%Y-%m-%d_%H%M%S")
        try:
            self.app.store.export_csv(folder)
            self.status_msg = f"Exported CSVs to exports\\{folder.name}"
            if hasattr(os, "startfile"):
                os.startfile(folder)
        except Exception as e:
            self.status_msg = f"Export failed: {e}"
        self.draw()

    def _retag_menu(self, sid, current):
        if self.pop is not None and self.pop.winfo_exists():
            self.pop.destroy()

        def picked(name):
            self.app.store.update(sid, label=name)
            self._changed()
        self.pop = TagMenu(self, self.app.store, self.f_ui, self.f_small, current, picked)

    def _set_tag(self, name):
        self.tag_filter = name
        self.apply_filter()

    def _set_chart_mode(self, mode):
        self.mode = mode
        self.app.store.set("chart_mode", mode)
        self.draw()

    def _set_year(self, y):
        self.year = y
        self.draw()

    def _set_period(self, d):
        self.period = d
        self.draw()
