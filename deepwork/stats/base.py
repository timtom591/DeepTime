"""The stats window: setup, drawing primitives, scrolling, filters, jump bar and actions."""
import os
import tkinter as tk
import tkinter.font as tkfont
from collections import defaultdict
from datetime import date, datetime, timedelta
from ..winapi import style_window
from ..config import (BORDER, ACCENT, ACCENT2, APP_VERSION, BG, DIM, EXPORT_DIR, FG, GREEN, HEAT_MIN, RED, UNTAGGED, PANEL)
from ..editor import GoalsDialog, SessionDialog
from ..util import bar_color, mix, split
from ..widgets import TagMenu, round_rect, Segmented, smooth_cards, link
from .common import SECTION_FN, SectionsDialog, format_layout, parse_layout
from .charts import ChartsMixin
from .today import TodayMixin
from .review import ReviewMixin
from .revision import RevisionMixin
from .calendar import CalendarMixin
from .analysis import AnalysisMixin


class Stats(ChartsMixin, TodayMixin, ReviewMixin, RevisionMixin, CalendarMixin, AnalysisMixin, tk.Toplevel):
    """Statistics window."""

    PERIODS = [("1 month", 30), ("3 months", 91), ("1 year", 365), ("all", None)]

    W, X = 720, 40   # drawing width (recomputed from the window on every draw) and left margin

    MIN_W = 640      # narrowest layout; below this the tables would overlap
    MAX_W = 1100     # widest a section gets: past this, wider windows centre the content...
    COL_MIN = 640    # ...and once two sections of at least this width (the narrowest layout) fit, side by side
    GAP = 40         # between the two columns
    PAIR_MIN = 760   # two charts share a row only from this section width: each half needs room for its labels

    def __init__(self, app):
        super().__init__(app)
        style_window(self)
        self.app = app
        self.title(f"Deep Work · Stats · v{APP_VERSION}")
        self.configure(bg=BG)
        self.k = app.k
        self.geometry(f"{int(780 * self.k)}x{int(860 * self.k)}")
        self.minsize(int((self.MIN_W + 2 * self.X) * self.k), int(400 * self.k))
        self.f_title, self.f_head = (app.ui, 22, "bold"), (app.ui, 14, "bold")     # large title, section titles
        self.f_ui, self.f_small, self.f_note = app.f_ui, app.f_small, (app.ui, 9, "italic")
        self.f_big, self.f_big_stars = (app.ui, 20, "bold"), (app.ui, 14)
        self.f_subhead = (app.ui, 11, "bold")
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
        self.bind("<Control-f>", lambda e: self._focus_search())
        self.bind("<Control-z>", lambda e: self._toast_undo and self._toast_undo())
        self._toast_box = self._toast_undo = None
        self.bind("<Home>", lambda e: self.c.yview_moveto(0))
        self.bind("<End>", lambda e: self.c.yview_moveto(1))
        self._resize_job, self._drawn_w = None, None
        self.c.bind("<Configure>", self._on_resize)
        self.period, self.year, self.tag_filter = 91, date.today().year, None
        self.n_recent, self.pop, self.status_msg = 5, None, ""
        self.search = ""
        self._live_job = self.after(60_000, self._live_tick)   # live refresh while a session runs
        self.bind("<Map>", self._on_shown, add="+")              # minimised while running: catch up on return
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
        small = font == self.f_small
        fits = self.__dict__.setdefault("_fits", {})          # the same labels come back on every redraw
        key = (text, round(max_w, 1), small)
        if key not in fits:
            if len(fits) > 5000:
                fits.clear()
            fits[key] = self._shorten(text, max_w, small)
        return fits[key]

    def _shorten(self, text, max_w, small):
        if self.text_w(text, small) <= max_w:
            return text
        lo, hi = 0, len(text)                                 # the longest start that fits, by halving
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.text_w(text[:mid] + "…", small) <= max_w:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo].rstrip() + "…"

    def text_w(self, text, small=True):
        """Width of text (unscaled px), remembered: asking Windows is slow."""
        widths = self.__dict__.setdefault("_widths", {})
        key = (text, small)
        if key not in widths:
            if len(widths) > 20000:
                widths.clear()
            widths[key] = (self.small_font if small else self.ui_font).measure(text) / self.k
        return widths[key]

    def _summary(self, item, text):
        """Fill a summary line that also serves as the section's hover read-out (restored on leave)."""
        self.c.itemconfig(item, text=text)
        self.tip_restore[item] = (text, DIM)

    def tipset(self, tip, msg):
        """Hover details: a small rounded bubble beside the mouse pointer."""
        self._bubble(msg)

    def _bubble(self, msg):
        c = self.c
        c.delete("bubble")
        if not msg:
            return
        k = self.k
        px, py = c.winfo_pointerx() - c.winfo_rootx(), c.winfo_pointery() - c.winfo_rooty()
        x, y = c.canvasx(px) + 16 * k, c.canvasy(py) + 18 * k
        t = c.create_text(x + 10 * k, y + 6 * k, text=msg, anchor="nw", fill=FG, font=self.f_small, tags="bubble")
        x0, y0, x1, y1 = c.bbox(t)
        right = c.canvasx(c.winfo_width()) - 8 * k                    # keep it inside the window
        if x1 + 10 * k > right:
            dx = x1 + 10 * k - right
            c.move(t, -dx, 0)
            x0, x1 = x0 - dx, x1 - dx
        b = round_rect(c, x0 - 10 * k, y0 - 6 * k, x1 + 10 * k, y1 + 6 * k, 9 * k,
                       fill=mix(FG, PANEL, 0.84), outline="", tags="bubble")
        c.tag_lower(b, t)
        c.tag_raise("bubble")

    def measure(self, s):
        return self.text_w(s, False)

    def axis_labels(self, spots, y):
        """Labels along an axis, [(centre x, text)]: one that would touch the label before it is left out, so
        dates never run together however narrow the chart is."""
        end = None
        for cx, lab in spots:
            half = self.text_w(lab) / 2
            if end is None or cx - half >= end + 6:
                self.text(cx, y, lab, DIM, anchor="center")
                end = cx + half

    def section(self, y, title, subtitle=""):
        self.text(self.X, y, title, FG, self.f_head)
        if subtitle:
            subtitle = self.fit(subtitle, self.W, self.f_small)      # never past this section's own width
            self.text(self.X, y + 20, subtitle, DIM)
            self.sub_end[y] = self.X + self.text_w(subtitle) + 24
        return self.text(self.X + self.W - 20, y, "", ACCENT2, anchor="e")   # hover read-out

    def hover(self, item, tip, msg):
        self.c.tag_bind(item, "<Enter>", lambda e: self.tipset(tip, msg))
        self.c.tag_bind(item, "<Leave>", lambda e: self._bubble(None))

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
            colour = self.card_colour(colour)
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
            self.c.tag_bind(item, "<Leave>", lambda e: self._bubble(None))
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

    # ------------------------------------------------------------ Apple-style controls drawn on the canvas
    CARD_MAP = {"#1A1A1A": "#2C2C2E", "#1E1E1E": "#3A3A3C", "#1C1C1C": "#3A3A3C", "#141414": "#242426",
                "#232323": "#3A3A3C", "#262626": "#545456", "#2A2A2A": "#3A3A3C", "#2C2C2C": "#3A3A3C",
                "#333333": "#48484A"}

    def card_colour(self, colour):
        """Dark greys from before the cards existed, lifted so they still show on a card."""
        if not isinstance(colour, str):
            return colour
        if colour.upper() == BG.upper():
            return PANEL
        return self.CARD_MAP.get(colour.upper(), colour)

    def seg(self, right, y, options, current, on_select):
        """Right-aligned segmented control (rounded track, chosen option on a lighter pill).
        options: [(value, label)]. Returns the control's left edge."""
        c, pad, h = self.c, 12, 24
        widths = [self.measure(lab) + 2 * pad for _, lab in options]
        x = right - sum(widths) - 4
        round_rect(c, x, y - h / 2, right, y + h / 2, h / 2, fill=mix(FG, BG, 0.86), outline="")
        cx = x + 2
        for (val, lab), w in zip(options, widths):
            on = val == current
            if on:
                round_rect(c, cx, y - h / 2 + 2, cx + w, y + h / 2 - 2, (h - 4) / 2, fill=mix(FG, BG, 0.68), outline="")
            hit = c.create_rectangle(cx, y - h / 2, cx + w, y + h / 2, fill="", outline="")
            t = self.text(cx + w / 2, y, lab, FG if on else DIM, self.f_ui, anchor="center")
            if not on:
                for it in (hit, t):
                    self.clickable(it, lambda v=val: on_select(v))
            cx += w
        return x

    def _weekly_report(self):
        from ..report import WeeklyReport
        WeeklyReport(self.app)

    def measure_title(self, text):
        return tkfont.Font(font=self.f_title).measure(text) / self.k

    def pill_button(self, x, y, label, fn):
        """A toolbar button: rounded pill, accent-coloured label. Returns its right edge."""
        w = self.measure(label) + 24
        r = round_rect(self.c, x, y - 12, x + w, y + 12, 12, fill=mix(FG, BG, 0.88), outline="")
        t = self.text(x + w / 2, y, label, ACCENT, self.f_ui, anchor="center")
        for it in (r, t):
            self.clickable(it, fn)
        return x + w

    def chip(self, x, y, label, colour, on, fn):
        """A rounded filter chip; tinted in its colour when chosen. Returns its right edge."""
        w = self.measure(label) + 22
        fill = mix(colour, BG, 0.72) if on else mix(FG, BG, 0.90)
        r = round_rect(self.c, x, y - 12, x + w, y + 12, 12, fill=fill, outline="")
        t = self.text(x + w / 2, y, label, colour if on else DIM, self.f_ui, anchor="center")
        for it in (r, t):
            self.clickable(it, fn)
        return x + w

    def order(self):
        return [self.tag_filter] if self.tag_filter else self.tag_list + [None]

    def nav(self, x, y, label, step, can_back, can_fwd, reset=None):
        """[‹]  label  [›]  (back to now): real buttons with a generous click area and hover state."""
        c = self.c

        def button(bx, text, enabled, cb):
            w = max(30, self.measure(text) + 18)
            r = round_rect(c, bx, y - 12, bx + w, y + 12, 12, fill=mix(FG, BG, 0.86 if enabled else 0.94), outline="")
            t = self.text(bx + w / 2, y, text, FG if enabled else mix(FG, BG, 0.62), self.f_ui, anchor="center")
            if enabled:
                for it in (r, t):
                    c.tag_bind(it, "<Button-1>", lambda e: cb())
                    c.tag_bind(it, "<Enter>", lambda e: (c.config(cursor="hand2"), c.itemconfig(r, fill=mix(FG, BG, 0.76))))
                    c.tag_bind(it, "<Leave>", lambda e: (c.config(cursor=""), c.itemconfig(r, fill=mix(FG, BG, 0.86))))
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
    def draw(self, single=False):
        """Draw the current page. single: one column even if two would fit (only one section has content)."""
        c = self.c
        c.delete("all")
        self.images = []
        self.sub_end = {}
        self.tip_restore = {}                        # summary lines that double as hover read-outs
        cw = c.winfo_width()
        X0 = 40                                      # the window's side margin
        avail = (cw / self.k - 2 * X0) if cw > 1 else self.W
        shown = sum(1 for _, on in self._page_layout() if on)
        self.cols = 2 if avail >= 2 * self.COL_MIN + self.GAP and shown > 1 and not single else 1
        col_w = ((avail - self.GAP) / 2 if self.cols == 2 else avail)
        col_w = max(self.MIN_W, min(self.MAX_W, col_w))
        span = self.cols * col_w + (self.cols - 1) * self.GAP
        left = X0 + max(0.0, (avail - span) / 2)     # centred when the window is wider than the content
        self.X, self.W = left, span                   # the header spans everything
        self._drawn_w = cw
        self.today = today = date.today()
        # the first session of ALL your data (not the selected tag): filtering a tag must never change the period
        first = min((x[0].date() for x in self.all_ss), default=today)
        self.days = self.period or max(1, (today - first).days + 1)
        if self.all_ss and self.period:                  # a period never reaches back before your first session,
            self.days = min(self.days, (today - first).days + 1)   # so empty months don't dilute it
        self.cutoff = today - timedelta(days=self.days - 1)
        self.cut_dt = datetime.combine(self.cutoff, datetime.min.time())
        c._rr = []                                    # rounded shapes drawn from here get smoothed after scaling
        y = self._header(28)
        self.W = col_w
        col_y = [y] * self.cols                       # sections go into whichever column is shorter
        self.anchors, self.anchor_h = {}, {}
        filled = 0                                    # sections with something to show
        for key, shown in self._page_layout():         # this page's sections (hidden ones skipped)
            if shown:
                col = min(range(self.cols), key=lambda i: col_y[i])
                self.X = left + col * (col_w + self.GAP)
                y = col_y[col]
                y0 = y
                first = len(c.find_all())
                y = getattr(self, SECTION_FN[key])(y)
                self.anchors[key], self.anchor_h[key] = y0, y - y0
                if y > y0 + 4:                         # the section's card, behind it
                    filled += 1
                    for it in c.find_all()[first:]:      # lift old dark greys so they show on the card
                        if c.type(it) in ("rectangle", "oval", "polygon", "arc", "line"):
                            for opt in ("fill", "outline"):
                                try:
                                    v = c.itemcget(it, opt)
                                except tk.TclError:
                                    continue
                                if v and self.card_colour(v) != v:
                                    c.itemconfig(it, **{opt: self.card_colour(v)})
                    items = [it for it in c.find_all()[first:] if c.type(it) != "text" or c.itemcget(it, "text")]
                    bottom = c.bbox(*items)[3] if items else y - 10
                    card = round_rect(c, self.X - 20, y0 - 18, self.X + self.W + 20, bottom + 18, 16, fill=PANEL, outline="")
                    c.tag_lower(card)
                    y = bottom + 18 + 20 + 18          # card padding, gap between cards, next card's top padding
                    self.anchor_h[key] = y - y0
                col_y[col] = y
        if self.cols == 2 and filled < 2:             # the rest are empty: don't leave half the window blank
            return self.draw(single=True)
        y = max(col_y)
        self.X = left                                 # back to the first column for anything drawn later
        c.scale("all", 0, 0, self.k, self.k)
        smooth_cards(c, self.k)                       # cards and tiles drawn smooth
        c.config(scrollregion=(0, 0, (left + span + X0) * self.k, (y + 20) * self.k))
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
        if self.page != "*" and key not in dict(self.PAGES)[self.page]:
            page = next((n for n, keys in self.PAGES if key in keys), None)
            if page:
                self._set_page(page)
                self.update_idletasks()
        y = self.anchors.get(key)
        if y is None:
            return
        total = float(str(self.c.cget("scrollregion")).split()[3] or 1)
        self.c.yview_moveto(max(0.0, (y - 14) * self.k) / total)

    PAGES = [("Today", ["today", "plan", "goals"]),
             ("Progress", ["overview", "subjects", "tagquality", "review", "deadlines", "tagweeks"]),
             ("Revision", ["nextup", "topics", "papers", "todo"]),
             ("Trends", ["focus_time", "calendar", "tags"]),
             ("When", ["when"]),
             ("Patterns", ["patterns", "finish", "reasons"]),
             ("History", ["records", "recent", "notes", "badges", "alltime"])]

    @property
    def page(self):
        if os.environ.get("DEEPWORK_STATS_ALL"):
            return "*"
        if not hasattr(self, "_page"):
            saved = self.app.store.get("stats_page")
            self._page = saved if saved in dict(self.PAGES) else "Today"
        return self._page

    def patch(self, item, pad=3):
        """Put a small card-coloured patch behind a label, so bars and lines pass behind it rather than through it."""
        bb = self.c.bbox(item)
        if bb:
            r = self.c.create_rectangle(bb[0] - pad, bb[1] - 1, bb[2] + pad, bb[3] + 1, fill=PANEL, outline="")
            self.c.tag_raise(item, r)
        return item

    def _rest_days(self):
        """Weekdays you take off (Settings > Progress > Rest days)."""
        return {int(ch) for ch in str(self.app.setting("rest_days") or "") if ch.isdigit()}

    def _page_layout(self):
        """[(section, shown)] for the current page, in the page's order."""
        order = self.layout()
        if self.page == "*":
            return order
        shown = dict(order)
        return [(k, shown.get(k, True)) for k in dict(self.PAGES)[self.page]]

    def _set_page(self, name):
        self._page = name
        self.app.store.set("stats_page", name)
        self._jump_key = None
        if getattr(self, "_stale", False):                    # skipped live refreshes: catch up now
            self._stale = False
            self.reload()
        else:
            self.draw()
        self.c.yview_moveto(0)

    def _more_menu(self):
        m = tk.Menu(self, tearoff=0, bg=PANEL, fg=FG, activebackground=ACCENT, activeforeground=FG, bd=0)
        m.add_command(label="Add a session by hand", command=self._add_session)
        m.add_command(label="Export as CSV", command=self._export)
        m.add_command(label=f"{date.today().year} in review", command=lambda: __import__(
            "deepwork.report", fromlist=["YearReview"]).YearReview(self.app))
        m.add_separator()
        m.add_command(label="Show or hide sections", command=self._customise)
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _build_jump(self):
        """The page control: Today, Progress, Trends, Patterns, History."""
        key = ("pages", self.page)
        if key == getattr(self, "_jump_key", None):
            return
        self._jump_key = key
        for w in self.jump.winfo_children():
            w.destroy()
        seg = Segmented(self.jump, [(n, n) for n, _ in self.PAGES], self.page, None, self.f_ui, self.k, bg=BG)
        seg.on_change = self._set_page
        seg.pack(pady=(int(4 * self.k), int(2 * self.k)))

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
        """While a session runs, refresh once a minute (keeping the scroll position). While the window
        is minimised nothing is redrawn; it catches up the moment it's shown again."""
        if self.app.running:
            # only Today and Progress change minute by minute during a session; the other pages show settled
            # history, so they just catch up when you next open them
            if self.state() == "iconic" or not self.winfo_viewable() or self.page not in ("Today", "Progress", "*"):
                self._stale = True
            else:
                self._live_refresh()
        self._live_job = self.after(60_000, self._live_tick)

    def _live_refresh(self):
        self._stale = False
        top = self.c.yview()[0]
        self.reload()
        self.c.yview_moveto(top)

    def _on_shown(self, e):
        if e.widget is self and getattr(self, "_stale", False):
            self._live_refresh()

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
        ax = X + self.measure_title("Statistics") + 24
        for lab, fn in (("Weekly report", self._weekly_report), ("Goals", self._edit_goals), ("\u22ef", self._more_menu)):
            ax = self.pill_button(ax, y + 4, lab, fn) + 8
        short = {"1 month": "1M", "3 months": "3M", "6 months": "6M", "1 year": "1Y", "all": "All"}
        if self.page != "Today":                         # today is today: no period to choose
            self.seg(X + W, y + 4, [(d, short.get(name, name)) for name, d in self.PERIODS], self.period, self._set_period)
        if self.status_msg:
            self.text(X + W, y + 28, self.status_msg, ACCENT2, anchor="e")
        if self.tag_list:
            y += 40
            tx = X
            for name in [None] + self.tag_list:
                lab = "All tags" if name is None else "#" + name
                colour = ACCENT if name is None else self.col(name)
                if tx + self.measure(lab) + 22 > X + W - 150:
                    tx, y = X, y + 32
                tx = self.chip(tx, y, lab, colour, name == self.tag_filter, lambda n=name: self._set_tag(n)) + 8
        if not self.tag_list:
            y += 40
        if self.page in ("Progress", "Trends", "When", "Patterns", "*"):
            self.seg(X + W, y, [("bars", "Bars"), ("lines", "Lines")], self.mode, self._set_chart_mode)   # chart style
        return y + 60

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
        SessionDialog(self, self.app.store, self.app, sid=sid, on_saved=self._undoable(sid))

    # ---- undo: a few seconds to take back a change to a session
    def _undoable(self, sid):
        """Call before a session changes; call what it returns afterwards. Offers Undo if anything did change."""
        store = self.app.store
        before = store.snapshot(sid)

        def after():
            self._changed()
            now = store.snapshot(sid)
            if before is None or now == before:
                return
            row = dict(zip(now["cols"], now["row"])) if now else {"deleted_ts": "gone"}

            def undo():
                store.put_back(before)
                self._changed()
            self._toast("Session deleted" if row["deleted_ts"] else "Session changed", undo)
        return after

    def _toast(self, text, undo):
        """A small bar at the bottom of the window with Undo (also Ctrl+Z), for eight seconds."""
        self._toast_off()
        k = self.k
        self._toast_undo = lambda: (self._toast_off(), undo())
        self._toast_box = box = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        tk.Label(box, text=text, bg=PANEL, fg=FG, font=self.f_ui).pack(side="left", padx=(int(16 * k), int(14 * k)), pady=int(9 * k))
        link(box, "Undo", self._toast_undo, self.f_ui, ACCENT2, PANEL).pack(side="left", padx=(0, int(16 * k)))
        box.place(relx=0.5, rely=1.0, y=-int(20 * k), anchor="s")
        box.lift()
        self._toast_job = self.after(8000, self._toast_off)

    def _toast_off(self):
        if getattr(self, "_toast_box", None) is not None:
            self.after_cancel(self._toast_job)
            self._toast_box.destroy()
        self._toast_box = self._toast_undo = None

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
            done = self._undoable(sid)
            self.app.store.update(sid, label=name)
            done()
        self.pop = TagMenu(self, self.app.store, self.f_ui, self.f_small, current, picked)

    def _set_tag(self, name):
        self.tag_filter = name
        self.apply_filter()

    def _set_chart_mode(self, mode):
        self.mode = mode
        self.app.store.set("chart_mode", mode)
        self.draw()

    def _set_period(self, d):
        self.period = d
        self.draw()
