"""Anki-style statistics window."""
import os
import statistics
import tkinter as tk
import tkinter.font as tkfont
from collections import defaultdict
from datetime import datetime, date, timedelta

from .config import APP_VERSION, BG, FG, DIM, GRID, ACCENT, ACCENT2, RED, AMBER, GREEN, HEAT, HEAT_MIN, EXPORT_DIR, UNTAGGED
from .util import dur, split, bar_color, week_start, mix, week_pace, deadline_status, stars, decreasing_weighted_avg
from .widgets import TagMenu, link
from .editor import SessionDialog, GoalsDialog, TrashDialog, SearchDialog
from .plan import todays_plan
from .focus import BADGES, badge_metrics

LENGTH_EDGES = [0, 15, 30, 45, 60, 90, 120, 10_000]
LENGTH_NAMES = ["<15m", "15–30m", "30–45m", "45–60m", "60–90m", "90–120m", "2h+"]


def length_bucket(minutes):
    return next(k for k in range(7) if LENGTH_EDGES[k] <= minutes < LENGTH_EDGES[k + 1])


# stats sections: key, jump-bar label, drawing method
SECTIONS = [("alltime", "All time", "_alltime"), ("overview", "Overview", "_overview"), ("today", "Today", "_today"), ("plan", "Plan", "_plan"),
            ("goals", "Goals", "_goals"), ("deadlines", "Deadlines", "_deadlines"), ("review", "Review", "_weekly"),
            ("records", "Records", "_records"), ("recent", "Sessions", "_recent"), ("calendar", "Calendar", "_calendar"),
            ("focus_time", "Focus time", "_focus_time"), ("when", "When", "_when"),
            ("patterns", "Patterns", "_patterns"), ("tags", "Tags", "_tags"), ("tagweeks", "By tag", "_tagweeks"),
            ("badges", "Badges", "_badges")]
SECTION_LABEL = {k: lab for k, lab, _ in SECTIONS}
SECTION_FN = {k: fn for k, _, fn in SECTIONS}


def parse_layout(text):
    """'today,-goals,...' -> [(key, shown)], in order; unknown keys dropped, new sections appended."""
    out, seen = [], set()
    for part in (text or "").split(","):
        part = part.strip()
        key, shown = (part[1:], False) if part.startswith("-") else (part, True)
        if key in SECTION_FN and key not in seen:
            out.append((key, shown))
            seen.add(key)
    default = [k for k, _, _ in SECTIONS]
    for k in default:                                  # a new section goes where it sits by default
        if k in seen:
            continue
        pos = 0
        for prev in reversed(default[:default.index(k)]):
            j = next((i for i, (kk, _) in enumerate(out) if kk == prev), None)
            if j is not None:
                pos = j + 1
                break
        out.insert(pos, (k, True))
        seen.add(k)
    return out


def format_layout(order):
    return ",".join(("" if shown else "-") + k for k, shown in order)


class SectionsDialog(tk.Toplevel):
    """Show, hide and reorder the stats sections; changes apply at once."""

    def __init__(self, stats):
        super().__init__(stats)
        self.s = stats
        self.title("Stats sections")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(stats)
        k = stats.k
        self.body = tk.Frame(self, bg=BG, padx=int(20 * k), pady=int(16 * k))
        self.body.pack()
        self.render()
        self.bind("<Escape>", lambda e: self.destroy())

    def render(self):
        for w in self.body.winfo_children():
            w.destroy()
        s, b = self.s, self.body
        tk.Label(b, text="Show, hide and reorder sections", bg=BG, fg=DIM, font=s.f_small).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))
        order = s.layout()
        for i, (key, shown) in enumerate(order):
            link(b, "shown" if shown else "hidden", lambda i=i: self.toggle(i), s.f_small,
                 GREEN if shown else DIM).grid(row=i + 1, column=0, sticky="w", padx=(0, 14), pady=1)
            tk.Label(b, text=SECTION_LABEL[key], bg=BG, fg=FG if shown else DIM, font=s.f_ui).grid(
                row=i + 1, column=1, sticky="w", padx=(0, 18))
            if i > 0:
                link(b, "↑", lambda i=i: self.move(i, -1), s.f_ui).grid(row=i + 1, column=2, padx=4)
            if i < len(order) - 1:
                link(b, "↓", lambda i=i: self.move(i, 1), s.f_ui).grid(row=i + 1, column=3, padx=4)
        link(b, "reset to default", self.reset, s.f_small, ACCENT2).grid(
            row=len(order) + 1, column=0, columnspan=2, sticky="w", pady=(12, 0))

    def toggle(self, i):
        order = self.s.layout()
        order[i] = (order[i][0], not order[i][1])
        self.s.set_layout(order)
        self.render()

    def move(self, i, d):
        order = self.s.layout()
        order[i], order[i + d] = order[i + d], order[i]
        self.s.set_layout(order)
        self.render()

    def reset(self):
        self.s.set_layout(parse_layout(""))
        self.render()


class Stats(tk.Toplevel):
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

    def goal_line(self, x, y, w, h, goal, top, fmt_axis):
        """Dashed goal level across a chart, labelled just right of it."""
        gy = y + h - h * min(goal, top) / top
        self.c.create_line(x, gy, x + w, gy, fill=mix(GREEN, BG, 0.25), dash=(5, 3))
        if fmt_axis(goal).endswith("m"):             # time: compact, so it fits in the margin
            hh, mm = divmod(round(goal), 60)
            lab = f"{hh}h" if not mm else f"{hh}h{mm:02d}" if hh else f"{mm}m"
        else:
            lab = fmt_axis(goal)
        self.text(x + w + 6, gy, f"goal {lab}", GREEN)

    def lines(self, x, y, w, h, series, tip, tips, labels=(), fmt_axis=lambda v: dur(v * 60), top=None, goal=None):
        """One line per series: (name, colour, values); None in values leaves a gap."""
        c = self.c
        allv = [v for _, _, vals in series for v in vals if v]
        top = top or (max(allv) if allv else 1)
        if goal:
            top = max(top, goal * 1.1)
        n = max(1, len(tips))
        bw = w / n
        for frac in (0.5, 1.0):
            yy = y + h - h * frac
            c.create_line(x, yy, x + w, yy, fill=GRID, dash=(2, 4))
            self.text(x - 8, yy, fmt_axis(top * frac), DIM, anchor="e")
        c.create_line(x, y + h, x + w, y + h, fill="#333333")
        for _, colour, vals in series:
            segs, cur = [], []
            for i, v in enumerate(vals):
                if v is None:
                    if cur:
                        segs.append(cur)
                    cur = []
                    continue
                cur.append((x + (i + 0.5) * bw, y + h - h * min(v, top) / top))
            if cur:
                segs.append(cur)
            for sg in segs:
                if len(sg) == 1:
                    (qx, qy), = sg
                    c.create_oval(qx - 2.5, qy - 2.5, qx + 2.5, qy + 2.5, fill=colour, outline="")
                else:
                    c.create_line(*[v for pt in sg for v in pt], fill=colour, width=1.8 * self.k,
                                  joinstyle="round", capstyle="round")
        for i, lab in labels:
            self.text(x + (i + 0.5) * bw, y + h + 12, lab, DIM, anchor="center")
        if goal:
            self.goal_line(x, y, w, h, goal, top, fmt_axis)
        self.raster(x, y, w, h, [], lambda px, py: tips[min(n - 1, max(0, int(px // bw)))], tip)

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

    def plot(self, x, y, w, h, tip, names, per, order, vals=None, labels=(), fmt_axis=lambda v: dur(v * 60),
             fmt_val=lambda v: dur(v * 60), cum=False, top=None, section_y=None, goal=None, avg=None,
             avg_name="average", marks=()):
        """A chart as stacked bars or as one line per tag, depending on the view switch.
        per[i] is {tag: value} for slot i (None = no data); names[i] labels slot i in the read-out."""
        if vals is None:
            vals = [sum(v for v in pt.values() if v) for pt in per]
        if self.mode == "lines":
            series = [(t, self.col(t), [pt.get(t) for pt in per]) for t in order]
            series = [sr for sr in series if any(v for v in sr[2] if v)]
            tips = [f"{names[i]}:   " + ("   ".join(f"{t or 'untagged'} {fmt_val(pt[t])}" for t in order if pt.get(t))
                                         or "nothing") for i, pt in enumerate(per)]
            self.lines(x, y, w, h, series, tip, tips, labels, fmt_axis, top, goal)
            if section_y is not None:
                self.legend(section_y, series)
        else:
            stacks = [[(pt[t], self.col(t)) for t in order if pt.get(t)] for pt in per]
            tips = [f"{names[i]}: {fmt_val(v)}" + (f"   ·   {avg_name} {fmt_val(avg[i])}"
                                                    if avg and avg[i] is not None else "") for i, v in enumerate(vals)]
            self.bars(x, y, w, h, vals, tip, tips, labels, fmt_axis, cum, top, stacks, goal, avg, marks)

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

    def bars(self, x, y, w, h, vals, tip, tips, labels=(), fmt_axis=lambda v: dur(v * 60), cum=False, top=None,
             stacks=None, goal=None, avg=None, marks=()):
        """Bars (optionally stacked), with an optional goal line, rolling-average line and value labels
        on the bars listed in marks."""
        c = self.c
        top = top or (max(vals) if vals and max(vals) > 0 else 1)
        if goal:
            top = max(top, goal * 1.1)
        n = max(1, len(vals))
        bw = w / n
        for frac in (0.5, 1.0):
            yy = y + h - h * frac
            c.create_line(x, yy, x + w, yy, fill=GRID, dash=(2, 4))
            self.text(x - 8, yy, fmt_axis(top * frac), DIM, anchor="e")
        c.create_line(x, y + h, x + w, y + h, fill="#333333")
        gap = 1 if bw > 4 else 0
        rects = []
        for i, v in enumerate(vals):
            if v > 0:                                    # stacked segments, e.g. one per tag
                x0, x1 = x + i * bw + gap, x + (i + 1) * bw - gap
                segs = stacks[i] if stacks else [(v, ACCENT)]
                base = y + h
                for sv, scol in segs:
                    if sv > 0:
                        sh = max(1.5, h * sv / top) if len(segs) == 1 else h * sv / top
                        rects.append((x0, base - sh, x1, base, scol))
                        base -= sh
        self.raster(x, y, w, h, rects, lambda px, py: tips[min(n - 1, max(0, int(px // bw)))], tip)
        for i, lab in labels:
            self.text(x + (i + 0.5) * bw, y + h + 12, lab, DIM, anchor="center")
        if goal:
            self.goal_line(x, y, w, h, goal, top, fmt_axis)
        if avg:
            seg = []
            for i, v in enumerate(avg + [None]):
                if v is None:
                    if len(seg) >= 4:
                        c.create_line(*seg, fill="#E6E6E6", width=1.6 * self.k, joinstyle="round", capstyle="round")
                    seg = []
                else:
                    seg += [x + (i + 0.5) * bw, y + h - h * min(v, top) / top]
        for i in sorted(set(marks)):
            if 0 <= i < len(vals) and vals[i] > 0:
                mx = min(max(x + (i + 0.5) * bw, x + 18), x + w - 18)
                self.text(mx, y + h - h * min(vals[i], top) / top - 3, fmt_axis(vals[i]), FG, anchor="s")
        if cum and vals and sum(vals) > 0:
            total, run, pts = sum(vals), 0, []
            for i, v in enumerate(vals):
                run += v
                pts += [x + (i + 1) * bw, y + h - h * run / total]
            c.create_line(x, y + h, *pts, fill=ACCENT2, width=1.5)
            self.text(x + w + 60, y - 12, dur(total * 60), ACCENT2, anchor="e")   # cumulative total, top right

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

    def _alltime(self, y):
        """One line: everything so far (follows the tag filter)."""
        X, W = self.X, self.W
        total, n = sum(self.by_day.values()), len(self.ss)
        studied = sum(1 for v in self.by_day.values() if v >= 60)
        parts = [dur(total), f"{n} session{'s' * (n != 1)}"]
        if self.by_day:
            parts += [f"since {min(self.by_day):%d %b %Y}", f"{studied} day{'s' * (studied != 1)} studied",
                      f"{dur(total / studied if studied else 0)} per studied day"]
        self.text(X, y, "All time", FG, self.f_head)
        self.text(X + 96, y, self.fit("   ·   ".join(parts), W - 96), DIM, self.f_ui)
        return y + 50

    def _overview(self, y):
        """Five cards: this week vs goal (with pace), streak, focus efficiency, typical session, best hours."""
        X, W, c, today = self.X, self.W, self.c, self.today
        tag, st = self.tag_filter, self.app.store
        tip = self.section(y, "Overview")
        per_row = 5 if (W - 40) / 5 >= 122 else 3
        gap = 10
        cw = (W - gap * (per_row - 1)) / per_row
        chh = 136
        cards = []

        # 1. this week vs goal, and where this pace ends up
        ws = week_start(today)
        days_in = (today - ws).days + 1
        wk = sum(self.by_day.get(ws + timedelta(days=i), 0) for i in range(days_in))
        goal = self.goals.get((tag or "", "week"))
        pace = wk / days_in * 7
        if goal:
            left, days_left = max(0, goal - wk), 7 - today.weekday()
            lines1 = [f"of {dur(goal)} goal", "goal met ✓" if not left else f"need {dur(left / days_left)} a day"]
            frac = wk / goal
        else:
            lines1, frac = ["no weekly goal set", ""], None
        lines1.append(f"on pace for ~{dur(pace)}")

        def v_week(x0, y0, x1):
            if frac is not None:
                self.pill(x0, y0, x1 - x0, frac, h=5)
        cards.append(("This week", dur(wk), lines1, v_week,
                      f"This week so far{(' (#' + tag + ')') if tag else ''}: {dur(wk)}"
                      + (f" of your {dur(goal)} goal" if goal else "") + f"; at this pace ~{dur(pace)} by Sunday"))

        # 2. streak of days meeting the daily goal (or 1h+ without one)
        dgoal = self.goals.get((tag or "", "day"))
        target = dgoal or 3600
        met = lambda d: self.by_day.get(d, 0) >= target
        d = today if met(today) else today - timedelta(days=1)          # today may still be in progress
        cur = 0
        while met(d):
            cur, d = cur + 1, d - timedelta(days=1)
        best, run = 0, 0
        if self.by_day:
            d = min(self.by_day)
            while d <= today:
                run = run + 1 if met(d) else 0
                best = max(best, run)
                d += timedelta(days=1)

        def v_streak(x0, y0, x1):
            n = 14
            sw = (x1 - x0) / n
            for i in range(n):
                dd = today - timedelta(days=n - 1 - i)
                fill = GREEN if met(dd) else ("#262626" if self.by_day.get(dd, 0) > 0 else "#1C1C1C")
                c.create_rectangle(x0 + i * sw + 1, y0 - 4, x0 + (i + 1) * sw - 1, y0 + 4, fill=fill,
                                   outline=FG if dd == today else "")
        cards.append(("Streak", f"{cur} day{'s' * (cur != 1)}",
                      [f"longest {best} day{'s' * (best != 1)}", f"{dur(target)}+ a day",
                       "your daily goal" if dgoal else "no daily goal set"], v_streak,
                      f"Days in a row with at least {dur(target)} of focus" +
                      (" (your daily goal)" if dgoal else " (set a daily goal to use it instead)") +
                      "; squares = last 14 days"))

        # 3. focus efficiency: focused / (focused + paused) in the selected period
        f_s, p_s = st.focus_paused(self.cutoff, tag)
        eff = f_s / (f_s + p_s) if f_s + p_s else None
        pname = next((n for n, dd in self.PERIODS if dd == self.period), "selected period")

        def v_eff(x0, y0, x1):
            if eff is not None:
                c.create_line(x0, y0, x1, y0, width=5 * self.k, capstyle="round", fill="#1E1E1E")
                c.create_line(x0, y0, x0 + (x1 - x0) * eff + 0.01, y0, width=5 * self.k, capstyle="round",
                              fill=GREEN if eff >= 0.9 else AMBER if eff >= 0.75 else RED)
        cards.append(("Focus efficiency", "–" if eff is None else f"{round(eff * 100)}%",
                      ["of session time focused", f"{dur(p_s)} paused", f"in {pname}"], v_eff,
                      "Share of session time actually focused, over the selected period (timed sessions only)"))

        # 4. typical session: the expected length the progress bar uses, plus recent lengths
        n_last, weighting = self.app.setting("avg_last_n"), self.app.setting("avg_weighting")
        min_s = self.app.setting("avg_min_min") * 60
        lens = [x[1] for x in reversed(self.ss) if x[1] >= max(60, min_s)][:n_last]
        if lens:
            expected = (sum(lens) / len(lens)) if weighting == "equal" else decreasing_weighted_avg(lens)
        else:
            expected = None
        recent = [x[1] for x in self.ss if x[1] >= 60][-20:]

        def v_typical(x0, y0, x1):
            if not recent:
                return
            top = max(recent + [expected or 0])
            bw = (x1 - x0) / len(recent)
            for i, v in enumerate(recent):
                hh = max(1.5, 16 * v / top)
                c.create_rectangle(x0 + i * bw + 1, y0 + 5 - hh, x0 + (i + 1) * bw - 1, y0 + 5,
                                   fill=ACCENT if v >= (expected or 0) else "#2F5F8F", outline="")
            if expected:
                ey = y0 + 5 - 16 * expected / top
                c.create_line(x0, ey, x1, ey, fill=FG, dash=(2, 2))
        cards.append(("Typical session", dur(expected) if expected else "–",
                      ["expected length", f"from last {n_last} sessions",
                       "equal weights" if weighting == "equal" else "newest count most"], v_typical,
                      "Expected session length (what the progress bar measures against); bars are your last "
                      "sessions, dashed line = expected"))

        # 5. best two-hour window in the selected period
        hours = [0.0] * 24
        for a, b, _ in self.iv:
            if b > self.cut_dt:
                for s0, sec in split(max(a, self.cut_dt), b, "hour"):
                    hours[s0.hour] += sec
        tot = sum(hours)
        bh = max(range(23), key=lambda h: hours[h] + hours[h + 1]) if tot else None
        share = (hours[bh] + hours[bh + 1]) / tot if tot else 0

        def v_hours(x0, y0, x1):
            if not tot:
                return
            top, bw = max(hours), (x1 - x0) / 24
            for h, v in enumerate(hours):
                hh = max(1.0, 16 * v / top) if v else 1.0
                c.create_rectangle(x0 + h * bw + 0.5, y0 + 5 - hh, x0 + (h + 1) * bw - 0.5, y0 + 5,
                                   fill=ACCENT if h in (bh, bh + 1) else "#2A2A2A", outline="")
        cards.append(("Best hours", f"{bh:02d}–{bh + 2:02d}" if tot else "–",
                      [f"{bh:02d}:00–{bh + 2:02d}:00" if tot else "no sessions yet",
                       f"{round(share * 100)}% of your focus" if tot else "", f"in {pname}"], v_hours,
                      "The two-hour window where you did the most focused work in the selected period"))

        for i, (title, value, sub, visual, explain) in enumerate(cards):
            r, col_i = divmod(i, per_row)
            x0, y0 = X + col_i * (cw + gap), y + 30 + r * (chh + gap)
            box = c.create_rectangle(x0, y0, x0 + cw, y0 + chh, fill="#141414", outline="#232323")
            self.text(x0 + 12, y0 + 16, self.fit(title, cw - 24, self.f_small), DIM)
            self.text(x0 + 12, y0 + 42, value, FG, self.f_big)
            for j, line in enumerate(sub):
                self.text(x0 + 12, y0 + 68 + j * 16, self.fit(line, cw - 24, self.f_small), DIM)
            visual(x0 + 12, y0 + chh - 12, x0 + cw - 12)
            self.hover(box, tip, explain)
        rows = (len(cards) + per_row - 1) // per_row
        return y + 30 + rows * (chh + gap) + 26

    def _today(self, y):
        X, W, c, today = self.X, self.W, self.c, self.today
        tip = self.section(y, "Today", f"{today:%A %d %B}  ·  what you have done so far")
        self.tip_today = tip
        sess = [x for x in self.ss if x[0].date() == today]
        t_sec = self.by_day.get(today, 0)
        rated = [x[3] for x in sess if x[3]]
        days_so_far = today.weekday() + 1
        week_total = sum(self.by_day.get(week_start(today) + timedelta(days=i), 0) for i in range(days_so_far))

        def change(prev):
            if not t_sec and not prev:
                return "–", DIM
            d = t_sec - prev
            if abs(d) < 60:
                return "→ same", DIM
            return (f"▲ {dur(d)}", GREEN) if d > 0 else (f"▼ {dur(-d)}", RED)

        tiles = [("focused", dur(t_sec), FG, self.f_big), ("sessions", str(len(sess)), FG, self.f_big),
                 ("average focus", stars(round(statistics.mean(rated) * 2) / 2) if rated else "–",
                  GREEN if rated else DIM, self.f_big_stars if rated else self.f_big),
                 ("per day this week",
                  dur(week_total / days_so_far), FG, self.f_big),
                 (f"vs last {today:%A}", *change(self.by_day.get(today - timedelta(days=7), 0)), self.f_big)]
        tw = W / len(tiles)
        for i, (label, value, colour, font) in enumerate(tiles):
            self.text(X + i * tw, y + 54, value, colour, font)
            self.text(X + i * tw, y + 80, label, DIM)

        ty = y + 116                                 # timeline of today's focus, coloured by tag
        day0 = datetime.combine(today, datetime.min.time())
        spans = []
        for a, b, lab in self.iv:
            a2, b2 = max(a, day0), min(b, day0 + timedelta(days=1))
            if b2 > a2:
                spans.append((a2, b2, lab))
        h0 = min([7] + [a.hour for a, _, _ in spans])
        hours = 24 - h0

        def px(t):
            return X + W * ((t - day0).total_seconds() / 3600 - h0) / hours

        c.create_rectangle(X, ty - 6, X + W, ty + 6, fill="#1A1A1A", outline="")
        for a, b, summary in self.app.store.calendar_between(day0 + timedelta(hours=h0), day0 + timedelta(days=1)):
            x0, x1 = max(X, px(a)), min(X + W, px(b))
            if x1 > x0:
                it = c.create_rectangle(x0, ty - 12, x1, ty - 8, fill=DIM, outline="")
                self.hover(it, tip, f"calendar:  {summary}   {a:%H:%M}–{b:%H:%M}")
        for a, b, lab in spans:
            it = c.create_rectangle(px(a), ty - 6, max(px(a) + 2, px(b)), ty + 6, fill=self.col(lab), outline="")
            self.hover(it, tip, f"{('#' + lab) if lab else 'untagged'}   {a:%H:%M}–{b:%H:%M}   "
                                f"{dur((b - a).total_seconds())}")
            self.click_edit(it, a + (b - a) / 2)
        manual = [m for m in self.app.store.manual_spans(today) if not self.tag_filter or m[2] == self.tag_filter]
        for a, b, lab in manual:                     # added by hand: lighter, outlined, drawn on top
            it = c.create_rectangle(px(a), ty - 8, max(px(a) + 3, px(b)), ty + 8,
                                    fill=mix(self.col(lab), "#FFFFFF", 0.4), outline=FG)
            self.hover(it, tip, f"{('#' + lab) if lab else 'untagged'}   {a:%H:%M}–{b:%H:%M}   "
                                f"{dur((b - a).total_seconds())}   added by hand")
            self.click_edit(it, a + (b - a) / 2, manual=True)
        if manual:
            self.text(X + W, ty - 18, "outlined = added by hand", DIM, anchor="e")
        for hh in range(h0, 25):                     # a tick and label for every hour
            xx = X + W * (hh - h0) / hours
            c.create_line(xx, ty + 7, xx, ty + 11, fill="#3A3A3A")
            self.text(xx, ty + 21, f"{hh % 24:02d}", DIM, anchor="e" if hh == 24 else "center")
        now = datetime.now()
        if now.date() == today:
            c.create_line(px(now), ty - 10, px(now), ty + 10, fill=ACCENT2, width=1.5 * self.k)
        if not spans:
            self.text(X + W / 2, ty, "no deep work logged yet today", DIM, anchor="center")
        return self._today_details(ty + 50, sess)

    def _today_details(self, y, sess):
        """Today in more detail: a few numbers, time per tag, and every session with its note."""
        X, W, c, today = self.X, self.W, self.c, self.today
        st, tag = self.app.store, self.tag_filter
        rows = [r for r in st.recent(300, tag) if datetime.fromisoformat(r[1]).date() == today]
        rows.sort(key=lambda r: r[1])                # the day in order
        f_s, p_s = st.focus_paused(today, tag)
        prow = st.pause_rows(today, tag)
        n_p = sum(r[3] for r in prow)
        firsts = [x[0] for x in sess]
        stats_row = [("longest", dur(max(x[1] for x in sess)) if sess else "–"),
                     ("first start", f"{min(firsts):%H:%M}" if firsts else "–"),
                     ("focus efficiency", f"{round(100 * f_s / (f_s + p_s))}%" if f_s + p_s else "–"),
                     ("pauses", (f"{n_p}  ·  avg {self._mmss(p_s / n_p)}" if n_p else "none") if prow else "–")]
        cw = W / len(stats_row)
        for k, (label, value) in enumerate(stats_row):
            self.text(X + k * cw, y, value, FG, self.f_ui)
            self.text(X + k * cw, y + 18, label, DIM)
        y += 46

        # time per tag today: one share bar with a legend underneath
        per = defaultdict(float)
        for x in sess:
            per[x[2]] += x[1]
        total = sum(per.values())
        if total:
            x0 = X
            for t in sorted(per, key=lambda t: -per[t]):
                w = W * per[t] / total
                it = c.create_rectangle(x0, y - 4, x0 + max(1.5, w - 1), y + 4, fill=self.col(t), outline="")
                self.hover(it, self.tip_today, f"{('#' + t) if t else 'untagged'}   {dur(per[t])}   "
                                               f"({round(100 * per[t] / total)}% of today)")
                x0 += w
            legend = "   ".join(f"{('#' + t) if t else 'untagged'} {dur(v)}" for t, v in
                               sorted(per.items(), key=lambda kv: -kv[1]))
            self.text(X, y + 18, legend, DIM, width=W)
            y += 46

        # every session today, with its note
        self.text(X, y, "Today's sessions", FG, self.f_ui)
        self.text(X + W, y, "click the time to edit, the tag to change it", DIM, anchor="e")
        y += 28
        app = self.app
        if app.running and (tag is None or app.cur_tag == tag):
            it = self.text(X, y, f"now   {app.start_dt:%H:%M}–", ACCENT2, self.f_ui)
            self.text(X + 230, y, dur(app.elapsed), ACCENT2, self.f_ui)
            self.text(X + 320, y, self.fit("#" + app.cur_tag, 150) if app.cur_tag else "untagged",
                      self.col(app.cur_tag), self.f_ui)
            self.text(X + 480, y, "paused" if app.paused else "running", DIM, self.f_ui)
            try:
                live_note = app.plan.value()
            except Exception:
                live_note = ""
            if live_note:
                self.text(X + 16, y + 19, "“" + self.fit(live_note, W - 30, self.f_note) + "”", DIM, self.f_note)
                y += 19
            y += 27
        if not rows and not app.running:
            self.text(X, y, "No sessions yet today. Press start, Space or Insert to begin.", DIM, self.f_ui)
            y += 26
        for sid, st_, en, secs, label, rating, pauses, note, manual in rows:
            a, b = datetime.fromisoformat(st_), datetime.fromisoformat(en)
            it = self.text(X, y, f"{a:%H:%M}–{b:%H:%M}", DIM, self.f_ui)
            self.clickable(it, lambda i=sid: self._edit_session(i))
            self.text(X + 230, y, dur(secs), FG, self.f_ui)
            it = self.text(X + 320, y, self.fit("#" + label, 150) if label else "+ add tag",
                           self.col(label) if label else DIM, self.f_ui)
            self.clickable(it, lambda i=sid, l=label: self._retag_menu(i, l))
            extra = "added by hand" if manual else (f"{pauses} pause{'s' * (pauses != 1)}" if pauses else "no pauses")
            self.text(X + 480, y, extra, DIM, self.f_ui)
            self.text(X + W, y, stars(rating) if rating else "unrated", GREEN if rating else DIM, self.f_ui, anchor="e")
            if note:
                self.text(X + 16, y + 19, "“" + self.fit(note, W - 30, self.f_note) + "”", DIM, self.f_note)
                y += 19
            y += 27
        return y + 30

    def _plan(self, y):
        """What to do today to stay on track: your daily goal split between tags by what each needs."""
        X, W = self.X, self.W
        plan = todays_plan(self.app.store, live=(self.app.cur_tag, self.app.elapsed) if self.app.running else None)
        if not plan:
            return y
        self.section(y, "Plan for today", "Your daily goal, split between tags by what each still needs")
        py, pw = y + 50, max(160, min(520, W - 440))
        for it in plan:
            name = "Total" if it["tag"] is None else "#" + it["tag"]
            f = it["done"] / it["need"] if it["need"] else 1
            self.text(X, py, self.fit(name, 185), FG if it["tag"] is None else self.col(it["tag"]), self.f_ui)
            self.pill(X + 200, py, pw, f)
            self.text(X + 220 + pw, py, f"{dur(it['done'])} / {dur(it['need'])}", DIM, self.f_ui)
            self.text(X + W, py, "✓ today's share" if it["left"] <= 0 else f"{dur(it['left'])} left",
                      GREEN if it["left"] <= 0 else DIM, self.f_ui, anchor="e")
            show_week = it.get("week_left") is not None and (it["tag"] is None or it["done"] > 0)   # else 'why' says it
            why = it["why"] + (f"  ·  {dur(it['week_left'])} left this week" if show_week else "")
            self.text(X + 200, py + 17, self.fit(why, W - 200, self.f_small), DIM)
            py += 46
        if plan[0]["tag"] is None and plan[0].get("note"):
            self.text(X, py, plan[0]["note"], AMBER, width=W)
            py += 26
        return py + 20

    def col(self, tag):
        """A tag's colour; untagged is grey."""
        return UNTAGGED if tag is None or tag == "untagged" else (self.colors.get(tag) or ACCENT)

    def _goals(self, y):
        X, W, today = self.X, self.W, self.today
        ws, g, rows = week_start(today), self.goals, []

        def week_done(tag):
            days = [ws + timedelta(days=i) for i in range(7)]
            return sum(self.tag_day.get((tag, d), 0) for d in days) if tag else sum(self.day_all.get(d, 0) for d in days)

        if ("", "day") in g:
            rows.append(("Today", FG, self.day_all.get(today, 0), g[("", "day")], "day"))
        if ("", "week") in g:
            rows.append(("This week", FG, week_done(None), g[("", "week")], "week"))
        for (tag, period), target in sorted(g.items()):
            if tag and period == "week":
                rows.append(("#" + tag + " this week", self.col(tag), week_done(tag), target, "week"))
        self.section(y, "Goals")
        edit = self.text(X + W, y, "edit goals" if rows else "set goals", ACCENT2 if not rows else DIM,
                         self.f_ui, anchor="e")
        self.clickable(edit, self._edit_goals)
        if not rows:
            self.text(X, y + 26, "No goals yet. Set daily, weekly, per-tag or deadline targets.", DIM, self.f_ui)
            return y + 70
        gy, pw = y + 34, max(160, min(520, W - 440))
        for label, lcol, done, target, kind in rows:
            f = done / target if target else 0
            self.text(X, gy, self.fit(label, 185), lcol, self.f_ui)
            self.pill(X + 200, gy, pw, f)
            self.text(X + 220 + pw, gy, f"{dur(done)} / {dur(target)}", DIM, self.f_ui)
            self.text(X + W, gy, "✓ done" if f >= 1 else f"{f * 100:.0f}%",
                      bar_color(f) if f >= 1 else DIM, self.f_ui, anchor="e")
            if f < 1:
                if kind == "day":
                    pace = f"{dur(target - done)} to go today"
                else:
                    proj, per_day, left = week_pace(done, target, today.weekday())
                    pace = (f"On pace for {dur(proj)}  ·  {dur(per_day)}/day for the {left} day"
                            f"{'s' * (left != 1)} left gets you there")
                self.text(X + 200, gy + 17, self.fit(pace, W - 200, self.f_small), DIM)
                gy += 17
            gy += 30
        return gy + 24

    def _deadlines(self, y):
        X, W, today = self.X, self.W, self.today
        if not self.deadlines:
            return y
        self.section(y, "Deadline targets")
        edit = self.text(X + W, y, "edit", DIM, self.f_ui, anchor="e")
        self.clickable(edit, self._edit_goals)
        gy, pw = y + 34, max(160, min(520, W - 440))
        states = {"done": ("✓ done", GREEN), "overdue": ("past due", RED), "on_track": ("on track", GREEN),
                  "slightly_behind": ("slightly behind", AMBER), "behind": ("behind", RED), "open": ("", DIM)}
        for tag, (target, due, since) in sorted(self.deadlines.items(), key=lambda kv: kv[1][1]):
            done = sum(v for (t, d), v in self.tag_day.items() if t == tag and since <= d <= due)
            recent = sum(self.tag_day.get((tag, today - timedelta(days=i)), 0) for i in range(14)) / 14
            st = deadline_status(done, target, today, due, recent)
            self.text(X, gy, self.fit("#" + tag, 185), self.col(tag), self.f_ui)
            self.pill(X + 200, gy, pw, done / target)
            self.text(X + 220 + pw, gy, f"{dur(done)} / {dur(target)}", DIM, self.f_ui)
            label, colour = states[st["state"]]
            self.text(X + W, gy, label, colour, self.f_ui, anchor="e")
            if st["state"] == "done":
                detail = f"Reached by {due:%a %d %b}"
            elif st["state"] == "overdue":
                detail = f"Was due {due:%a %d %b}; finished {dur(target - st['left'])}, {dur(st['left'])} short"
            else:
                detail = (f"{dur(st['left'])} to go by {due:%a %d %b} ({st['days_left']}d)  ·  "
                          f"need {dur(st['per_day'])}/day  ·  last 14 days {dur(recent)}/day")
            self.text(X + 200, gy + 17, self.fit(detail, W - 200, self.f_small), DIM)
            gy += 47
        return gy + 24

    def _weekly(self, y):
        """Review of a week or month (navigable) compared with the one before it."""
        X, W, today = self.X, self.W, self.today
        kind, off = self.review_kind, self.review_offset

        def bounds(k):
            if kind == "week":
                s0 = week_start(today) + timedelta(weeks=k)
                return s0, s0 + timedelta(days=6)
            m = today.month - 1 + k
            yr, mo = today.year + m // 12, m % 12 + 1
            s0 = date(yr, mo, 1)
            nxt = date(yr + (mo == 12), mo % 12 + 1, 1)
            return s0, nxt - timedelta(days=1)

        def span(s0, s1):
            return f"{s0:%a %d %b} – {s1:%a %d %b}" if kind == "week" else f"{s0:%B %Y}"

        def col_name(s0, k):
            if kind == "week":
                return {0: "this week", -1: "last week"}.get(k) or f"w/c {s0:%d %b}"
            return {0: "this month", -1: "last month"}.get(k) or f"{s0:%B}"

        (a0, a1), (b0, b1) = bounds(off), bounds(off - 1)
        a_end = min(a1, today)
        na, nb = (a_end - a0).days + 1, (b1 - b0).days + 1
        partial = a1 > today

        # title line: Review  ‹ period ›  (back to now)              week  month
        self.text(X, y, "Review", FG, self.f_head)
        label = span(a0, a1) + ("  (so far)" if partial else "")
        self.nav(X + 84, y, label, self._review_step, True, off < 0, self._review_now if off < 0 else None)
        px = X + W
        for k in ("month", "week"):
            it = self.text(px, y, k, FG if kind == k else DIM, self.f_ui, anchor="e")
            self.clickable(it, lambda k=k: self._review_kind(k))
            px -= self.measure(k) + 14
        self.text(X, y + 20, f"{na} day{'s' * (na != 1)}{' so far' if partial else ''} vs {span(b0, b1)} "
                             f"({nb} days)", DIM)

        def window(start, days):
            ds = [start + timedelta(days=i) for i in range(days)]
            dset = set(ds)
            sess = [x for x in self.ss if x[0].date() in dset]
            rated = [x[3] for x in sess if x[3]]
            return dict(time=sum(self.by_day.get(d, 0) for d in ds), n=len(sess),
                        avg=sum(x[1] for x in sess) / len(sess) if sess else None,
                        focus=statistics.mean(rated) if rated else None, days=ds)

        a, b = window(a0, na), window(b0, nb)
        ry = y + 50
        for cx, lab in ((200, col_name(a0, off)), (330, col_name(b0, off - 1)), (460, "change")):
            self.text(X + cx, ry, lab, DIM)
        ry += 24
        for name, key, f, kd in (("Focus time", "time", dur, "rate"), ("Sessions", "n", str, "rate"),
                                 ("Average session", "avg", dur, "pct"),
                                 ("Average focus", "focus", lambda v: f"{v:.1f}", "abs")):
            va, vb = a[key], b[key]
            self.text(X, ry, name, FG, self.f_ui)
            self.text(X + 200, ry, "–" if va is None else f(va), FG, self.f_ui)
            self.text(X + 330, ry, "–" if vb is None else f(vb), DIM, self.f_ui)
            self.delta(X + 460, ry, va, vb, kd == "abs")   # change between the two numbers shown
            ry += 24
        if self.tag_filter is None:
            cur = {t: sum(self.tag_day.get((t, d), 0) for d in a["days"]) for t in self.tag_list}
            prev = {t: sum(self.tag_day.get((t, d), 0) for d in b["days"]) for t in self.tag_list}
            shown = sorted((t for t in self.tag_list if cur[t] or prev[t]), key=lambda t: -(cur[t] + prev[t]))[:6]
            if shown:
                ry += 8
                for t in shown:
                    self.text(X, ry, self.fit("#" + t, 190), self.col(t), self.f_ui)
                    self.text(X + 200, ry, dur(cur[t]), FG, self.f_ui)
                    self.text(X + 330, ry, dur(prev[t]), DIM, self.f_ui)
                    self.delta(X + 460, ry, cur[t], prev[t])
                    ry += 24
        studied = [d for d in a["days"] if self.by_day.get(d, 0) >= 60]
        summary = [f"Days studied {len(studied)}/{na}", f"Daily average {dur(a['time'] / na)}"]
        if studied:
            best = max(studied, key=lambda d: self.by_day.get(d, 0))
            summary.insert(1, f"Best day {best:%a %d %b} ({dur(self.by_day[best])})")
        self.text(X, ry + 6, "   ·   ".join(summary), FG)
        if partial:
            self.text(X, ry + 26, f"This {kind} is still going ({na} of {(a1 - a0).days + 1} days), so totals may still catch up.",
                      DIM, width=W)
        return ry + 64

    def _review_step(self, k):
        self.review_offset = min(0, self.review_offset + k)
        self.draw()

    def _review_kind(self, k):
        self.review_kind, self.review_offset = k, 0
        self.draw()

    def _review_now(self):
        self.review_offset = 0
        self.draw()

    def _recent(self, y):
        X, W, today = self.X, self.W, self.today
        store = self.app.store
        if self.search:
            self.section(y, "Recent sessions", f"Notes and tags matching “{self.fit(self.search, 200)}”")
            rec = store.search_sessions(self.search, 100, self.tag_filter)
        else:
            self.section(y, "Recent sessions", "Click the time to edit or delete a session, or the tag to change it")
            rec = store.recent(self.n_recent, self.tag_filter)
            nxt = {5: 25, 25: 100, 100: 5}.get(self.n_recent, 5)
            more = self.text(X + W, y, "show fewer" if nxt == 5 else "show more", DIM, self.f_ui, anchor="e")
            self.clickable(more, self._toggle_recent)
        n_trash = len(store.trashed())
        links = [("clear search" if self.search else "search", self._search)]
        if n_trash:
            links.append((f"trash ({n_trash})", lambda: TrashDialog(self, self.app, self._changed)))
        lx = X + W
        for label, fn in reversed(links):
            it = self.text(lx, y + 20, label, ACCENT2, anchor="e")
            self.clickable(it, fn)
            lx -= self.small_font.measure(label) / self.k + 18
        ry = y + 46
        if not rec:
            self.text(X, ry, "No sessions match." if self.search else "No sessions yet.", DIM, self.f_ui)
            ry += 26
        for sid, st, en, secs, label, rating, pauses, note, manual in rec:
            st, en = datetime.fromisoformat(st), datetime.fromisoformat(en)
            when = ("Today" if st.date() == today else
                    "Yesterday" if st.date() == today - timedelta(days=1) else st.strftime("%a %d %b"))
            it = self.text(X, ry, f"{when}   {st:%H:%M}–{en:%H:%M}", DIM, self.f_ui)
            self.clickable(it, lambda i=sid: self._edit_session(i))
            self.text(X + 230, ry, dur(secs), FG, self.f_ui)
            it = self.text(X + 320, ry, self.fit("#" + label, 150) if label else "+ add tag",
                           self.col(label) if label else DIM, self.f_ui)
            self.clickable(it, lambda i=sid, l=label: self._retag_menu(i, l))
            extra = "added by hand" if manual else (f"{pauses} pause{'s' * (pauses != 1)}" if pauses else "no pauses")
            self.text(X + 480, ry, extra, DIM, self.f_ui)
            self.text(X + W, ry, stars(rating) if rating else "unrated", GREEN if rating else DIM,
                      self.f_ui, anchor="e")
            if note:
                self.text(X + 16, ry + 19, "“" + (note if len(note) <= 95 else note[:94] + "…") + "”", DIM, self.f_note)
                ry += 19
            ry += 27
        return ry + 34

    def _calendar(self, y):
        X, W, c, today = self.X, self.W, self.c, self.today
        tip = self.section(y, "Calendar")
        kind = self.cal_kind
        base = self.col(self.tag_filter) if self.tag_filter else None   # filtered: shades of the tag colour
        heat = ([HEAT[0]] + [mix(HEAT[0], base, t) for t in (0.3, 0.5, 0.7, 0.9)] + [mix(base, "#FFFFFF", 0.3)]
                if base else HEAT)
        if kind == "year":
            label = str(self.year)
            first_year = min([d.year for d in self.by_day] + [today.year])
            back, fwd = self.year > first_year, self.year < today.year
        else:
            s0, s1 = self._cal_bounds()
            label = f"{s0:%B %Y}" if kind == "month" else f"{s0:%d %b} – {s1:%d %b %Y}"
            back, fwd = True, self.cal_offset < 0
        away = self.year != today.year if kind == "year" else self.cal_offset < 0
        nav_end = self.nav(X + 96, y, label, self._cal_step, back, fwd, self._cal_now if away else None)
        px = X + W
        for k in ("week", "month", "year"):
            it = self.text(px, y, k, FG if kind == k else DIM, self.f_ui, anchor="e")
            self.clickable(it, lambda k=k: self._set_cal_kind(k))
            px -= self.measure(k) + 14
        lx = px - 30 - len(heat) * 14                # less ▪▪▪▪▪▪ more, only if there is room
        if kind != "week" and lx - 6 - self.small_font.measure("less") / self.k > nav_end + 16:
            self.text(lx - 6, y, "less", DIM, anchor="e")
            for k, colour in enumerate(heat):
                c.create_rectangle(lx + k * 14, y - 5, lx + 10 + k * 14, y + 5, fill=colour, outline="")
            self.text(lx + len(heat) * 14 + 2, y, "more", DIM)
        return {"year": self._cal_year, "month": self._cal_month, "week": self._cal_week}[kind](y, tip, heat)

    @staticmethod
    def _level(mins):
        return max(i for i, t in enumerate(HEAT_MIN) if mins >= t) if mins > 0 else 0

    def _cal_bounds(self):
        today = self.today
        if self.cal_kind == "week":
            s0 = week_start(today) + timedelta(weeks=self.cal_offset)
            return s0, s0 + timedelta(days=6)
        m = today.month - 1 + self.cal_offset
        yr, mo = today.year + m // 12, m % 12 + 1
        s0 = date(yr, mo, 1)
        return s0, date(yr + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1)

    def _cal_year(self, y, tip, heat):
        X, W, c, today, yr = self.X, self.W, self.c, self.today, self.year
        jan1, dec31 = date(yr, 1, 1), date(yr, 12, 31)
        start = week_start(jan1)
        step = min(22.0, (W - 30) / 54)              # squares grow with the window
        gx, gy, cs = X + 26, y + 40, step * 0.8
        tip = self.text(X, gy + 7 * step + 22, "", DIM, width=W)   # summary line, doubles as hover read-out
        for r, lab in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
            self.text(X, gy + r * step + cs / 2, lab, DIM)
        cells, d = [], jan1
        while d <= dec31:
            col, row = (d - start).days // 7, d.weekday()
            if d.day == 1:
                self.text(gx + col * step, gy - 12, d.strftime("%b"), DIM)
            x0, y0 = gx + col * step, gy + row * step
            cells.append((x0, y0, x0 + cs, y0 + cs,
                          heat[self._level(self.by_day.get(d, 0) / 60)] if d <= today else "#141414"))
            if d == today:
                c.create_rectangle(x0 - 1.5, y0 - 1.5, x0 + cs + 1.5, y0 + cs + 1.5, outline=ACCENT2)
            d += timedelta(days=1)

        def day_tip(px, py):
            col, row = int(px // step), int(py // step)
            day = start + timedelta(days=col * 7 + row)
            if px % step > cs or py % step > cs or not (jan1 <= day <= min(dec31, today)):
                return ""
            return f"{day.strftime('%a %d %b %Y')}: {dur(self.by_day.get(day, 0))}"
        self.raster(gx, gy, 54 * step, 7 * step, cells, day_tip, tip)
        studied = [d for d in self.by_day if d.year == yr and self.by_day[d] >= 60]
        cur, d = 0, today if self.by_day.get(today, 0) >= 60 else today - timedelta(days=1)
        while self.by_day.get(d, 0) >= 60:
            cur, d = cur + 1, d - timedelta(days=1)
        longest = run = 0
        if self.by_day:
            d = min(self.by_day)
            while d <= today:
                run = run + 1 if self.by_day.get(d, 0) >= 60 else 0
                longest = max(longest, run)
                d += timedelta(days=1)
        span = max(1, (min(dec31, today) - jan1).days + 1)
        avg = sum(self.by_day[d] for d in studied) / len(studied) if studied else 0
        self._summary(tip,
                  f"{yr}: days studied {len(studied)}/{span} ({100 * len(studied) // span}%)   ·   "
                  f"Total {dur(sum(self.by_day[d] for d in studied))}   ·   "
                  f"Average per studied day {dur(avg)}   ·   Current streak {cur}d   ·   Longest {longest}d")
        return gy + 7 * step + 64

    def _cal_month(self, y, tip, heat):
        X, W, c, today = self.X, self.W, self.c, self.today
        s0, s1 = self._cal_bounds()
        cw = min(110.0, W / 7)
        ch = min(58.0, cw * 0.62)
        gx, gy = X, y + 50
        for i, n in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
            self.text(gx + i * cw + 6, gy - 12, n, DIM)
        first = week_start(s0)
        rows = (s1 - first).days // 7 + 1
        tip = self.text(X, gy + rows * ch + 18, "", DIM, width=W)  # summary line, doubles as hover read-out
        d = first
        for r in range(rows):
            for col in range(7):
                if s0 <= d <= s1:
                    x0, y0 = gx + col * cw, gy + r * ch
                    secs = self.by_day.get(d, 0)
                    lvl = self._level(secs / 60)
                    items = [c.create_rectangle(x0 + 2, y0 + 2, x0 + cw - 2, y0 + ch - 2,
                                                fill=heat[lvl] if d <= today else "#141414",
                                                outline=ACCENT2 if d == today else "")]
                    ink = BG if lvl >= 4 else (FG if d <= today else DIM)
                    items.append(self.text(x0 + 9, y0 + 14, str(d.day), ink, self.f_small))
                    if secs >= 60:
                        items.append(self.text(x0 + 9, y0 + ch - 15, dur(secs), ink, self.f_ui))
                    for it in items:
                        self.hover(it, tip, f"{d:%a %d %b %Y}: {dur(secs)}")
                d += timedelta(days=1)
        last = min(s1, today)
        n = max(0, (last - s0).days + 1)
        days = [s0 + timedelta(days=i) for i in range(n)]
        total = sum(self.by_day.get(x, 0) for x in days)
        studied = [x for x in days if self.by_day.get(x, 0) >= 60]
        parts = [f"Total {dur(total)}", f"Days studied {len(studied)}/{n}",
                 f"Daily average {dur(total / n if n else 0)}"]
        if studied:
            best = max(studied, key=lambda x: self.by_day[x])
            parts.append(f"Best day {best:%a %d} ({dur(self.by_day[best])})")
        self._summary(tip, "   ·   ".join(parts))
        return gy + rows * ch + 58

    def _cal_week(self, y, tip, heat):
        """Week view: one timeline per day, like Today's strip. Sessions are blocks in their tag
        colour, accurate to the minute; pauses show as gaps; hand-added sessions are outlined."""
        X, W, c, today = self.X, self.W, self.c, self.today
        s0, _ = self._cal_bounds()
        days = [s0 + timedelta(days=r) for r in range(7)]
        spans = defaultdict(list)                    # date -> [(start, end, tag)] clipped to that day
        for a, b, lab in self.iv:
            for d in days:
                d0 = datetime.combine(d, datetime.min.time())
                a2, b2 = max(a, d0), min(b, d0 + timedelta(days=1))
                if b2 > a2:
                    spans[d].append((a2, b2, lab))
        # night hours only appear if you actually worked then this week (see Settings)
        active = {t.hour for v in spans.values() for a, b, _ in v for t in (a, b - timedelta(seconds=1))}
        n_from, n_to = (int(v) for v in str(self.app.setting("night_hours")).split("-"))
        lo_d, hi_d = (0, 24) if n_from == n_to else (n_to, n_from)
        lo, hi = min([lo_d] + list(active)), max([hi_d] + [h + 1 for h in active])
        hours = hi - lo
        lx, tw = X + 64, W - 64
        rh, th = 26.0, 12.0                          # row pitch and track height
        gy = y + 54
        tip = self.text(X, gy + 7 * rh + 8, "", DIM, width=W)   # summary line, doubles as hover read-out

        def px(t, d0):
            return lx + tw * ((t - d0).total_seconds() / 3600 - lo) / hours

        step = 1 if tw / hours >= 34 else 2
        for h in range(lo, hi + 1, step):            # hour labels on top, faint gridlines through the rows
            x = lx + tw * (h - lo) / hours
            c.create_line(x, gy - 10, x, gy + 6 * rh + th / 2 + 2, fill="#1C1C1C")
            self.text(x, gy - 20, f"{h % 24:02d}", DIM, anchor="e" if h == hi else "center")
        now = datetime.now()
        cal = defaultdict(list)
        for a, b, summary in self.app.store.calendar_between(datetime.combine(days[0], datetime.min.time()),
                                                             datetime.combine(days[-1], datetime.min.time()) + timedelta(days=1)):
            cal[a.date()].append((a, b, summary))
        for r, d in enumerate(days):
            d0 = datetime.combine(d, datetime.min.time())
            cy = gy + r * rh
            self.text(X, cy, f"{d:%a %d}", FG if d == today else DIM)
            c.create_rectangle(lx, cy - th / 2, lx + tw, cy + th / 2,
                               fill="#1A1A1A" if d <= today else "#141414", outline="")
            for a, b, summary in cal.get(d, []):
                x0, x1 = max(lx, px(a, d0)), min(lx + tw, px(b, d0))
                if x1 > x0:
                    it = c.create_rectangle(x0, cy - th / 2 - 5, x1, cy - th / 2 - 2, fill=DIM, outline="")
                    self.hover(it, tip, f"{d:%a %d %b}   calendar:  {summary}   {a:%H:%M}–{b:%H:%M}")
            for a, b, lab in spans.get(d, []):
                it = c.create_rectangle(px(a, d0), cy - th / 2, max(px(a, d0) + 1.5, px(b, d0)), cy + th / 2,
                                        fill=self.col(lab), outline="")
                self.hover(it, tip, f"{d:%a %d %b}   {('#' + lab) if lab else 'untagged'}   "
                                    f"{a:%H:%M}–{b:%H:%M}   {dur((b - a).total_seconds())}")
                self.click_edit(it, a + (b - a) / 2)
            for a, b, lab in self.app.store.manual_spans(d):
                if self.tag_filter and lab != self.tag_filter:
                    continue
                it = c.create_rectangle(px(a, d0), cy - th / 2 - 2, max(px(a, d0) + 3, px(b, d0)), cy + th / 2 + 2,
                                        fill=mix(self.col(lab), "#FFFFFF", 0.4), outline=FG)
                self.hover(it, tip, f"{d:%a %d %b}   {('#' + lab) if lab else 'untagged'}   "
                                    f"{a:%H:%M}–{b:%H:%M}   {dur((b - a).total_seconds())}   added by hand")
                self.click_edit(it, a + (b - a) / 2, manual=True)
            if d == today:
                c.create_line(px(now, d0), cy - th / 2 - 4, px(now, d0), cy + th / 2 + 4, fill=ACCENT2, width=1.5 * self.k)

        by_hour, by_day = defaultdict(float), defaultdict(float)
        for d, v in spans.items():
            for a, b, _ in v:
                by_day[d] += (b - a).total_seconds()
                for st, sec in split(a, b, "hour"):
                    by_hour[st.hour] += sec
        total = sum(by_day.values())
        parts = [f"Total {dur(total)}"]
        if total:
            bh = max(by_hour, key=by_hour.get)
            bd = max(by_day, key=by_day.get)
            parts += [f"Busiest hour {bh:02d}:00–{(bh + 1) % 24:02d}:00", f"Best day {bd:%a %d} ({dur(by_day[bd])})"]
        if (lo_d, hi_d) == (0, 24):
            note = "all hours shown"
        elif (lo, hi) == (lo_d, hi_d):
            note = f"{hi_d:02d}:00–{lo_d:02d}:00 hidden when unused"
        else:
            note = "showing late or early hours you worked"
        self._summary(tip, "   ·   ".join(parts + [note]))
        return gy + 7 * rh + 46

    def _cal_step(self, k):
        if self.cal_kind == "year":
            first = min([d.year for d in self.by_day] + [date.today().year])
            self.year = max(first, min(date.today().year, self.year + k))
        else:
            self.cal_offset = min(0, self.cal_offset + k)
        self.draw()

    def _cal_now(self):
        self.year, self.cal_offset = date.today().year, 0
        self.draw()

    def _set_cal_kind(self, k):
        self.cal_kind, self.cal_offset = k, 0
        self.draw()

    def _focus_time(self, y):
        X, W, today, days, cutoff = self.X, self.W, self.today, self.days, self.cutoff
        weekly = days > 120
        goal_s = self.goals.get((self.tag_filter or "", "week" if weekly else "day"))
        sub = ("Per week" if weekly else "Per day") + " in the selected period"
        if self.mode == "lines":
            sub += "  ·  one line per tag"
        else:
            sub += "  ·  white line = " + ("4-week" if weekly else "7-day") + " average"
        if goal_s:
            sub += "  ·  dashed = " + ("weekly" if weekly else "daily") + " goal"
        tip = self.section(y, "Focus time", sub)
        buckets, labels = [], []
        if weekly:
            first, k = week_start(cutoff), 0
            while first + timedelta(weeks=k) <= today:
                wk0 = first + timedelta(weeks=k)
                buckets.append((f"Week of {wk0.strftime('%d %b %Y')}", [wk0 + timedelta(days=j) for j in range(7)]))
                if wk0.day <= 7:
                    labels.append((k, wk0.strftime("%b")))
                k += 1
        else:
            for i in range(days):
                d = cutoff + timedelta(days=i)
                buckets.append((d.strftime("%a %d %b"), [d]))
                if days <= 31 and d.weekday() == 0 or days > 31 and d.day == 1:
                    labels.append((i, d.strftime("%d %b") if days <= 31 else d.strftime("%b")))
        order = self.order()
        per = [{t: sum(self.tag_day.get((t, d), 0) for d in ds) / 60 for t in order} for _, ds in buckets]
        vals = [sum(self.by_day.get(d, 0) for d in ds) / 60 for _, ds in buckets]
        if weekly:                                   # rolling average: 4 weeks, or 7 days (using days before the period too)
            avg = [sum(vals[max(0, i - 3):i + 1]) / len(vals[max(0, i - 3):i + 1]) for i in range(len(vals))]
        else:
            avg = [sum(self.by_day.get(ds[0] - timedelta(days=j), 0) for j in range(7)) / 7 / 60 for _, ds in buckets]
        marks = [len(vals) - 1, max(range(len(vals)), key=lambda i: vals[i])] if vals else []
        self.plot(X + 52, y + 50, W - 112, 140, tip, [n for n, _ in buckets], per, order, vals, labels,
                  section_y=y, goal=goal_s / 60 if goal_s else None, avg=avg,
                  avg_name="4-week avg" if weekly else "7-day avg", marks=marks)
        p_total = sum(self.by_day.get(cutoff + timedelta(days=i), 0) for i in range(days))
        p_days = sum(1 for i in range(days) if self.by_day.get(cutoff + timedelta(days=i), 0) >= 60)
        self.text(X, y + 222, f"Total {dur(p_total)}   ·   Days studied {p_days}/{days}   ·   "
                              f"Average per studied day {dur(p_total / p_days if p_days else 0)}   ·   "
                              f"Average over period {dur(p_total / days)}", DIM)
        return y + 262

    def _hourly(self, y, inner=False):
        X, W = self.X, self.W
        tip = self._head(y, "Hourly breakdown", "Total focus in each hour of the day", inner)
        order = self.order()
        per = [defaultdict(float) for _ in range(24)]
        for a, b, lab in self.iv:
            if b > self.cut_dt:
                for st, sec in split(max(a, self.cut_dt), b, "hour"):
                    per[st.hour][lab] += sec / 60
        hours = [sum(pt.values()) for pt in per]
        self.plot(X + 52, y + 50, W - 112, 120, tip, [f"{h:02d}:00–{(h + 1) % 24:02d}:00" for h in range(24)],
                  [{t: pt.get(t, 0) for t in order} for pt in per], order, hours,
                  [(h, f"{h:02d}") for h in range(0, 24, 3)], section_y=y)
        if sum(hours):
            peak = max(range(24), key=lambda h: hours[h])
            self.text(X, y + 200, f"Most productive hour {peak:02d}:00–{peak + 1:02d}:00", DIM)
        return y + 240

    def _quality(self, y, inner=False):
        X, W = self.X, self.W
        rated = [x for x in self.ss if x[3] and x[0] >= self.cut_dt]
        tip = self._head(y, "Focus quality", "Average focus rating by start hour (left) and session length (right)",
                         inner)
        if len(rated) < 3:
            self.text(X, y + 48, "Rate at least 3 sessions after you stop to see when you focus best.", DIM, self.f_ui)
            return y + 92
        by_h, by_len, th, tl = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
        for x in rated:
            b = length_bucket(x[1] / 60)
            by_h[x[0].hour].append(x[3])
            by_len[b].append(x[3])
            th[(x[2], x[0].hour)].append(x[3])
            tl[(x[2], b)].append(x[3])
        lw = (W - 112) * 0.58
        rx = X + 52 + lw + 50
        hour_labels = [(h, f"{h:02d}") for h in range(0, 24, 6)]
        len_labels = [(i, ["<15", "15", "30", "45", "60", "90", "2h"][i]) for i in range(7)]
        axis = lambda v: f"{v:.1f}"
        if self.mode == "lines":
            order, rate = self.order(), (lambda v: f"{v:.1f}★")
            mean = lambda xs: statistics.mean(xs) if xs else None
            self.plot(X + 52, y + 50, lw, 100, tip, [f"Starting {h:02d}:00" for h in range(24)],
                      [{t: mean(th[(t, h)]) for t in order} for h in range(24)], order, None,
                      hour_labels, axis, rate, top=5, section_y=y)
            self.plot(rx, y + 50, X + W - 20 - rx, 100, tip, LENGTH_NAMES,
                      [{t: mean(tl[(t, i)]) for t in order} for i in range(7)], order, None,
                      len_labels, axis, rate, top=5)
        else:
            self.bars(X + 52, y + 50, lw, 100, [statistics.mean(by_h[h]) if by_h[h] else 0 for h in range(24)], tip,
                      [f"Starting {h:02d}:00: average {statistics.mean(by_h[h]):.1f} from {len(by_h[h])} session(s)"
                       if by_h[h] else f"Starting {h:02d}:00: no rated sessions" for h in range(24)],
                      hour_labels, fmt_axis=axis, top=5)
            self.bars(rx, y + 50, X + W - 20 - rx, 100,
                      [statistics.mean(by_len[i]) if by_len[i] else 0 for i in range(7)], tip,
                      [f"{LENGTH_NAMES[i]}: average {statistics.mean(by_len[i]):.1f} from {len(by_len[i])} session(s)"
                       if by_len[i] else f"{LENGTH_NAMES[i]}: no rated sessions" for i in range(7)],
                      len_labels, fmt_axis=axis, top=5)
        notes = []
        best_h = sorted((h for h in by_h if len(by_h[h]) >= 2), key=lambda h: -statistics.mean(by_h[h]))[:2]
        if best_h:
            notes.append("Best start times " + ", ".join(f"{h:02d}:00" for h in best_h) +
                         f" (avg {statistics.mean(by_h[best_h[0]]):.1f})")
        best_l = sorted((i for i in by_len if len(by_len[i]) >= 2), key=lambda i: -statistics.mean(by_len[i]))[:1]
        if best_l:
            notes.append(f"Best length {LENGTH_NAMES[best_l[0]]} (avg {statistics.mean(by_len[best_l[0]]):.1f})")
        no_p, with_p = [x[3] for x in rated if not x[5]], [x[3] for x in rated if x[5]]
        if no_p and with_p:
            notes.append(f"No pauses {statistics.mean(no_p):.1f} vs with pauses {statistics.mean(with_p):.1f}")
        if notes:
            self.text(X, y + 180, "   ·   ".join(notes), DIM)
        return y + 220

    def _tags(self, y):
        X, W, c, today = self.X, self.W, self.c, self.today
        self.section(y, "Tags", "Per tag in the selected period  ·  click a tag to filter every chart")
        per = defaultdict(list)
        in_period = [x for x in self.all_ss if x[0] >= self.cut_dt]
        for x in in_period:
            per[x[2] or "untagged"].append(x)
        rows = sorted(per.items(), key=lambda kv: -sum(v[1] for v in kv[1]))
        grand = sum(x[1] for x in in_period) or 1
        top = max([sum(v[1] for v in lst) for _, lst in rows] or [1])
        ty = y + 50
        for cx, lab in ((0, "tag"), (150, "sessions"), (230, "total"), (320, "avg length"),
                        (420, "avg focus"), (510, "share")):
            self.text(X + cx, ty, lab, DIM)
        self.text(X + W, ty, "last", DIM, anchor="e")
        ty += 24
        for name, lst in rows:
            total = sum(v[1] for v in lst)
            rated = [v[3] for v in lst if v[3]]
            last = max(v[0] for v in lst)
            col = DIM if name == "untagged" else self.col(name)
            it = self.text(X, ty, self.fit(name, 140), col, self.f_ui)
            if name != "untagged":
                self.clickable(it, lambda n=name: self._set_tag(n))
            self.text(X + 150, ty, str(len(lst)), DIM, self.f_ui)
            self.text(X + 230, ty, dur(total), FG, self.f_ui)
            self.text(X + 320, ty, dur(total / len(lst)), DIM, self.f_ui)
            self.text(X + 420, ty, f"{statistics.mean(rated):.1f} ★" if rated else "–", DIM, self.f_ui)
            bw = max(30, min(80, W - 600)) * total / top   # narrower bar on small windows
            c.create_rectangle(X + 510, ty - 4, X + 510 + max(2, bw), ty + 4, fill=self.col(name), outline="")
            self.text(X + 516 + bw, ty, f"{100 * total / grand:.0f}%", DIM)
            self.text(X + W, ty, "today" if last.date() == today else last.strftime("%d %b"), DIM,
                      self.f_ui, anchor="e")
            ty += 24
        if not rows:
            self.text(X, ty, "No sessions in this period.", DIM)
            ty += 24
        return ty + 30

    def _lengths(self, y, inner=False):
        """Distributions of daily focus, session length and start time, each with its median marked."""
        X, W, c = self.X, self.W, self.c
        ss = [x for x in self.ss if x[0] >= self.cut_dt]
        lines = self.mode == "lines"
        tags = self.order()
        tip = self._head(y, "Distributions", "How your days and sessions are spread  ·  dashed line = median", inner)
        sec_y = y
        y += 44
        days = [self.cutoff + timedelta(days=i) for i in range(self.days)]
        daily_total = [self.by_day[d] / 60 for d in days if self.by_day.get(d, 0) >= 60]
        if lines:                                    # one curve per tag
            daily = {t: [self.tag_day[(t, d)] / 60 for d in days if self.tag_day.get((t, d), 0) >= 60] for t in tags}
        else:                                        # a day's total can't be split by tag, so one colour
            daily = {"__all__": daily_total}
        lengths = {t: [x[1] / 60 for x in ss if x[2] == t] for t in tags}
        starts = {t: [x[0].hour + x[0].minute / 60 for x in ss if x[2] == t] for t in tags}
        inf = float("inf")

        def hm_edge(m):
            return f"{int(m // 60)}h" if m >= 60 and m % 60 == 0 else (f"{int(m)}m" if m < 60 else f"{int(m // 60)}h{int(m % 60):02d}")

        def clock(h):
            return f"{int(h):02d}:{int(round(h % 1 * 60)) % 60:02d}"

        charts = [("Focus per studied day", list(range(0, 361, 30)) + [inf], daily, daily_total, hm_edge,
                   lambda m: dur(m * 60), 2, "days"),
                  ("Session length", list(range(0, 181, 10)) + [inf], lengths,
                   [x[1] / 60 for x in ss], hm_edge, lambda m: dur(m * 60), 3, "sessions"),
                  ("Start time", list(range(0, 25)), starts,
                   [x[0].hour + x[0].minute / 60 for x in ss], lambda h: f"{int(h) % 24:02d}", clock, 3, "sessions")]
        if lines:
            shown = [(t, self.col(t), [1]) for t in tags if any(lengths.get(t)) or any(daily.get(t, []))]
            self.legend(sec_y, shown)
        for title, edges, by_tag, overall, fmt_edge, fmt_val, every, unit in charts:
            n = len(edges) - 1
            order = list(by_tag)
            per = [{t: sum(1 for v in by_tag[t] if edges[i] <= v < edges[i + 1]) for t in order} for i in range(n)]
            names = [f"{fmt_edge(edges[i])}–{fmt_edge(edges[i + 1])}" if edges[i + 1] != inf else f"{fmt_edge(edges[i])}+"
                     for i in range(n)]
            self.text(X, y, title, FG, self.f_ui)
            cx, cw, ch = X + 52, W - 112, 80
            self.plot(cx, y + 18, cw, ch, tip, names, per, order, None,
                      [(i, fmt_edge(edges[i])) for i in range(0, n, every)],
                      lambda v: f"{v:.0f}", lambda v: f"{v:.0f} {unit}")
            vals = sorted(overall)
            if len(vals) >= 2:
                q1, med, q3 = statistics.quantiles(vals, n=4)
                i = next((k for k in range(n) if edges[k] <= med < edges[k + 1]), n - 1)
                frac = 0.5 if edges[i + 1] == inf else (med - edges[i]) / (edges[i + 1] - edges[i])
                mx = cx + cw * (i + frac) / n
                c.create_line(mx, y + 14, mx, y + 18 + ch, fill=FG, dash=(3, 3))
                summary = (f"median {fmt_val(med)}   ·   middle half {fmt_val(q1)}–{fmt_val(q3)}   ·   "
                           f"average {fmt_val(statistics.mean(vals))}   ·   max {fmt_val(vals[-1])}   ·   {len(vals)} {unit}")
            else:
                summary = f"{len(vals)} {unit}" + ("  ·  not enough data yet" if len(vals) < 2 else "")
            self.text(X, y + ch + 46, summary, DIM, width=W)
            y += ch + 82
        return y + 8

    def _ratings(self, y, inner=False):
        X, W = self.X, self.W
        tip = self._head(y, "Focus ratings", "", inner)
        ss = [x for x in self.ss if x[0] >= self.cut_dt]
        rated = [x for x in ss if x[3]]
        steps = [h / 2 for h in range(1, 11)]
        labels = [(0, "½"), (1, "★"), (3, "★★"), (5, "★★★"), (7, "★★★★"), (9, "★★★★★")]
        if self.mode == "lines":
            order = self.order()
            per = [{t: sum(1 for x in rated if x[2] == t and abs(x[3] - v) < 0.01) for t in order} for v in steps]
            self.plot(X + 52, y + 40, W - 112, 100, tip, [stars(v) for v in steps], per, order, None, labels,
                      lambda v: f"{v:.0f}", lambda v: f"{v:.0f}", section_y=y)
        else:
            groups = [[x for x in rated if abs(x[3] - v) < 0.01] for v in steps]
            counts = [len(g) for g in groups]
            self.bars(X + 52, y + 40, W - 112, 100, counts, tip,
                      [f"{stars(v)}  {n} session{'s' * (n != 1)}" +
                       (f", average {dur(statistics.mean(x[1] for x in g))}" if g else "")
                       for v, n, g in zip(steps, counts, groups)],
                      labels, fmt_axis=lambda v: f"{v:.0f}", stacks=[[(n, GREEN)] for n in counts])
        if rated:
            avg = statistics.mean(x[3] for x in rated)
            self.text(X, y + 170, f"Average {avg:.1f}  {stars(round(avg * 2) / 2)}   ·   "
                                  f"Rated {len(rated)}/{len(ss)} sessions", DIM)
        return y + 210

    # ------------------------------------------------------------ merged sections and new analyses
    def _head(self, y, title, subtitle="", inner=False):
        """A section title, or a sub-heading when the chart sits inside a merged section."""
        if not inner:
            return self.section(y, title, subtitle)
        self.text(self.X, y, title, FG, self.f_ui)
        if subtitle:
            self.text(self.X, y + 20, subtitle, DIM)
            self.sub_end[y] = self.X + self.small_font.measure(subtitle) / self.k + 24
        return self.text(self.X + self.W - 20, y, "", ACCENT2, anchor="e")

    def _when(self, y):
        self.section(y, "When you focus best", "Your weekly rhythm, the hours you work, and when your focus is best")
        y = self._rhythm(y + 54)
        y = self._hourly(y, inner=True)
        return self._quality(y, inner=True)

    def _patterns(self, y):
        self.section(y, "Session patterns", "How long sessions run and rate, how often you pause, when you start")
        y = self._lengths(y + 54, inner=True)
        y = self._ideal(y)
        y = self._pauses(y)
        y = self._starts(y)
        return self._ratings(y, inner=True)

    WEEKDAYS = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]

    def _rhythm(self, y):
        """Weekday x hour heatmap: average focus in each hour of each weekday over the period."""
        X, W = self.X, self.W
        tip = self._head(y, "Weekly rhythm", "Average focus in each hour of each weekday", True)
        sums = defaultdict(float)
        for a, b, _ in self.iv:
            if b > self.cut_dt:
                for s0, sec in split(max(a, self.cut_dt), b, "hour"):
                    sums[(s0.weekday(), s0.hour)] += sec
        n_wd = [0] * 7
        for i in range(self.days):
            n_wd[(self.cutoff + timedelta(days=i)).weekday()] += 1
        avg = {key: v / max(1, n_wd[key[0]]) for key, v in sums.items()}
        lx, gy = X + 64, y + 60
        cw, ch = (W - 64) / 24, 16

        def level(sec):
            m = sec / 60
            return 0 if m <= 0 else 1 if m < 3 else 2 if m < 10 else 3 if m < 20 else 4 if m < 35 else 5
        for h in range(0, 24, 3):
            self.text(lx + h * cw + cw / 2, gy - 10, f"{h:02d}", DIM, anchor="center")
        rects = []
        for r in range(7):
            self.text(X, gy + r * ch + ch / 2, self.WEEKDAYS[r][:3], DIM)
            for h in range(24):
                rects.append((lx + h * cw + 1, gy + r * ch + 1, lx + (h + 1) * cw - 1, gy + (r + 1) * ch - 1,
                              HEAT[level(avg.get((r, h), 0))]))

        def describe(px, py):
            h, r = int(px // cw), int(py // ch)
            if not (0 <= h < 24 and 0 <= r < 7):
                return ""
            return (f"{self.WEEKDAYS[r]} {h:02d}:00–{h + 1:02d}:00:  average {dur(avg.get((r, h), 0))}"
                    f"  ({dur(sums.get((r, h), 0))} in total)")
        self.raster(lx, gy, 24 * cw, 7 * ch, rects, describe, tip)
        if sums:
            br, bh = max(avg, key=avg.get)
            day_tot = [sum(avg.get((r, h), 0) for h in range(24)) for r in range(7)]
            bd = max(range(7), key=lambda r: day_tot[r])
            text = (f"Best slot {self.WEEKDAYS[br]} {bh:02d}:00–{bh + 1:02d}:00 (average {dur(avg[(br, bh)])})   ·   "
                    f"Strongest day {self.WEEKDAYS[bd][:-1]} (average {dur(day_tot[bd])})")
        else:
            text = "No sessions in this period."
        self.text(X, gy + 7 * ch + 18, text, DIM, width=W)
        return gy + 7 * ch + 62

    def _ideal(self, y):
        """Focus rating against session length, with the average per length band and the best band shaded."""
        X, W, c = self.X, self.W, self.c
        tip = self._head(y, "Ideal session length", "Rating against length  ·  white line = average  ·  "
                                                    "shaded = your best-rated length", True)
        rated = [x for x in self.ss if x[3] and x[0] >= self.cut_dt]
        if len(rated) < 3:
            self.text(X, y + 46, "Rate at least 3 sessions to find your ideal session length.", DIM, self.f_ui)
            return y + 86
        cx, cw, ch, gy, xmax = X + 52, W - 112, 110, y + 50, 180
        px = lambda m: cx + cw * min(m, xmax) / xmax
        py = lambda r: gy + ch - ch * (r - 0.5) / 4.5
        groups = defaultdict(list)
        for x in rated:
            groups[length_bucket(x[1] / 60)].append(x[3])
        good = [b for b in groups if len(groups[b]) >= 2]
        best = max(good, key=lambda b: statistics.mean(groups[b])) if good else None
        if best is not None:
            c.create_rectangle(px(LENGTH_EDGES[best]), gy, px(min(LENGTH_EDGES[best + 1], xmax)), gy + ch,
                               fill="#15261B", outline="")
        for r in (1, 3, 5):
            c.create_line(cx, py(r), cx + cw, py(r), fill=GRID, dash=(2, 4))
            self.text(cx - 8, py(r), f"{r}★", DIM, anchor="e")
        c.create_line(cx, gy + ch, cx + cw, gy + ch, fill="#333333")
        for m, lab in ((0, "0"), (30, "30m"), (60, "1h"), (90, "1h30"), (120, "2h"), (150, "2h30"), (180, "3h+")):
            self.text(px(m), gy + ch + 12, lab, DIM, anchor="center")
        pts = []
        for b in sorted(groups):
            mid = (LENGTH_EDGES[b] + min(LENGTH_EDGES[b + 1], xmax)) / 2
            pts += [px(mid), py(statistics.mean(groups[b]))]
        if len(pts) >= 4:
            c.create_line(*pts, fill="#E6E6E6", width=1.6 * self.k, joinstyle="round", capstyle="round")
        for x in rated:
            jitter = ((x[4] or 0) % 7 - 3) * 0.7          # spread identical ratings a little
            ox, oy = px(x[1] / 60), py(x[3]) + jitter
            it = c.create_oval(ox - 3, oy - 3, ox + 3, oy + 3, fill=self.col(x[2]), outline="")
            self.hover(it, tip, f"{x[0]:%a %d %b %H:%M}   {dur(x[1])}   {stars(x[3])}   "
                                f"{('#' + x[2]) if x[2] else 'untagged'}")
        if best is not None:
            summary = (f"Your best-rated sessions are {LENGTH_NAMES[best]} "
                       f"(average {statistics.mean(groups[best]):.1f}★ from {len(groups[best])} sessions)")
        else:
            summary = "Rate more sessions of different lengths to find your sweet spot."
        self.text(X, gy + ch + 34, summary, DIM, width=W)
        return gy + ch + 76

    @staticmethod
    def _mmss(s):
        return f"{int(s // 60)}m {int(s % 60):02d}s" if s < 3600 else dur(s)

    def _pauses(self, y):
        """Pauses per focused hour, week by week, with the average pause length."""
        X, W = self.X, self.W
        tip = self._head(y, "Pauses", "Pauses per hour of focus, per week  ·  timed sessions only", True)
        rows = self.app.store.pause_rows(self.cutoff, self.tag_filter)
        if not rows:
            self.text(X, y + 46, "No timed sessions in this period.", DIM, self.f_ui)
            return y + 86
        first, weeks = week_start(self.cutoff), []
        while first + timedelta(weeks=len(weeks)) <= self.today:
            weeks.append(first + timedelta(weeks=len(weeks)))
        agg = {w: [0.0, 0.0, 0] for w in weeks}
        for st, f, p, n in rows:
            w = week_start(st.date())
            if w in agg:
                agg[w][0] += f
                agg[w][1] += p
                agg[w][2] += n
        vals, tips = [], []
        for w in weeks:
            f, p, n = agg[w]
            if f < 600:
                vals.append(0)
                tips.append(f"Week of {w:%d %b}: no focus")
                continue
            vals.append(n / (f / 3600))
            tips.append(f"Week of {w:%d %b}: {n / (f / 3600):.1f} pauses per focused hour   ·   "
                        f"average pause {self._mmss(p / n) if n else '–'}   ·   {dur(p)} paused")
        step = max(1, len(weeks) // 6)
        self.bars(X + 52, y + 50, W - 112, 80, vals, tip, tips,
                  [(i, f"{w:%d %b}") for i, w in enumerate(weeks) if i % step == 0],
                  fmt_axis=lambda v: f"{v:.1f}", stacks=[[(v, AMBER)] for v in vals])
        F, P, N = sum(r[1] for r in rows), sum(r[2] for r in rows), sum(r[3] for r in rows)
        clean = sum(1 for r in rows if r[3] == 0)
        parts = [f"{N / (F / 3600):.1f} pauses per focused hour" if F else "no focus",
                 f"average pause {self._mmss(P / N)}" if N else "no pauses",
                 f"{round(100 * clean / len(rows))}% of sessions with no pause"]
        self.text(X, y + 160, "   ·   ".join(parts), DIM, width=W)
        return y + 202

    def _starts(self, y):
        """When the first session of each day began, with a 7-day average."""
        X, W, c = self.X, self.W, self.c
        tip = self._head(y, "Start time", "When your first session of the day began  ·  white line = 7-day average", True)
        first = {}
        for x in self.ss:
            if x[0] >= self.cut_dt:
                d, h = x[0].date(), x[0].hour + x[0].minute / 60
                if d not in first or h < first[d]:
                    first[d] = h
        if len(first) < 2:
            self.text(X, y + 46, "Not enough days with sessions in this period yet.", DIM, self.f_ui)
            return y + 86
        clock = lambda h: f"{int(h):02d}:{int(h % 1 * 60):02d}"
        days = [self.cutoff + timedelta(days=i) for i in range(self.days)]
        lo = max(0, int(min(first.values())) - 1)
        hi = min(24, int(max(first.values())) + 2)
        cx, cw, ch, gy = X + 52, W - 112, 90, y + 50
        n = len(days)
        bw = cw / n
        py = lambda h: gy + ch * (h - lo) / (hi - lo)             # earlier = higher up
        stepv = max(1, (hi - lo) // 3)
        for h in range(lo, hi + 1, stepv):
            c.create_line(cx, py(h), cx + cw, py(h), fill=GRID, dash=(2, 4))
            if py(h) < gy + ch - 6:                      # the bottom edge is left to the date labels
                self.text(cx - 8, py(h), f"{h:02d}:00", DIM, anchor="e")
        seg = []
        for i, d in enumerate(days + [None]):
            win = [] if d is None else [first[d - timedelta(days=j)] for j in range(7) if d - timedelta(days=j) in first]
            if not win:
                if len(seg) >= 4:
                    c.create_line(*seg, fill="#E6E6E6", width=1.6 * self.k, joinstyle="round", capstyle="round")
                seg = []
            else:
                seg += [cx + (i + 0.5) * bw, py(sum(win) / len(win))]
        for i, d in enumerate(days):
            if d in first:
                ox, oy = cx + (i + 0.5) * bw, py(first[d])
                c.create_oval(ox - 2.5, oy - 2.5, ox + 2.5, oy + 2.5, fill=ACCENT, outline="")
        for i, d in enumerate(days):
            if n <= 31 and d.weekday() == 0 or n > 31 and d.day == 1:
                self.text(cx + (i + 0.5) * bw, gy + ch + 12, d.strftime("%d %b") if n <= 31 else d.strftime("%b"),
                          DIM, anchor="center")
        tips = [f"{d:%a %d %b}: " + (f"first session {clock(first[d])}" if d in first else "no sessions") for d in days]
        self.raster(cx, gy, cw, ch, [], lambda px, _py: tips[min(n - 1, max(0, int(px // bw)))], tip)
        ws = week_start(self.today)
        this = [h for d, h in first.items() if d >= ws]
        last = [h for d, h in first.items() if ws - timedelta(days=7) <= d < ws]
        parts = [f"Typical first start {clock(statistics.median(first.values()))}",
                 f"earliest {clock(min(first.values()))}", f"latest {clock(max(first.values()))}"]
        if this and last:
            diff = (statistics.median(this) - statistics.median(last)) * 60
            parts.append(f"this week {clock(statistics.median(this))} vs last {clock(statistics.median(last))}"
                         + (" (earlier)" if diff < -10 else " (later)" if diff > 10 else ""))
        self.text(X, gy + ch + 34, "   ·   ".join(parts), DIM, width=W)
        return gy + ch + 76

    def _tagweeks(self, y):
        """For each tag, focus per week over the last 8 weeks against that tag's weekly goal."""
        X, W = self.X, self.W
        tip = self.section(y, "Weekly by tag", "Focus per week over the last 8 weeks  ·  dashed = the tag's weekly goal")
        tags = [self.tag_filter] if self.tag_filter else list(self.tag_list)
        if not tags:
            self.text(X, y + 48, "Tag your sessions to see each subject week by week.", DIM, self.f_ui)
            return y + 90
        w0 = week_start(self.today) - timedelta(weeks=7)
        weeks = [w0 + timedelta(weeks=i) for i in range(8)]
        y += 52
        for t in tags:
            vals = [sum(self.tag_day.get((t, w + timedelta(days=j)), 0) for j in range(7)) / 60 for w in weeks]
            goal = self.goals.get((t, "week"))
            right = (f"this week {dur(vals[-1] * 60)}" + (f" of {dur(goal)}" if goal else "") +
                     f"   ·   8-week average {dur(sum(vals) / 8 * 60)}")
            rw = self.small_font.measure(right) / self.k
            self.text(X, y, "#" + self.fit(t, max(60, W - rw - 40), self.f_ui), self.col(t), self.f_ui)
            self.text(X + W, y, right, DIM, anchor="e")
            self.bars(X + 52, y + 20, W - 112, 50, vals, tip,
                      [f"#{t}   week of {w:%d %b}: {dur(v * 60)}" for w, v in zip(weeks, vals)],
                      [(i, f"{w:%d %b}") for i, w in enumerate(weeks) if i % 2 == 1],
                      stacks=[[(v, self.col(t))] for v in vals], goal=goal / 60 if goal else None)
            y += 104
        return y + 14

    def _streak_runs(self, target):
        """(current streak, longest streak, last day of the longest) of days with at least `target` s."""
        met = lambda d: self.by_day.get(d, 0) >= target
        d = self.today if met(self.today) else self.today - timedelta(days=1)
        cur = 0
        while met(d):
            cur, d = cur + 1, d - timedelta(days=1)
        best, best_end, run = 0, None, 0
        if self.by_day:
            d = min(self.by_day)
            while d <= self.today:
                run = run + 1 if met(d) else 0
                if run > best:
                    best, best_end = run, d
                d += timedelta(days=1)
        return cur, best, best_end

    def _records(self, y):
        """Personal bests, all time (follow the tag filter)."""
        X, W = self.X, self.W
        self.section(y, "Personal records", "All time" + (f"  ·  #{self.tag_filter}" if self.tag_filter else ""))
        ss, bd = self.ss, {d: v for d, v in self.by_day.items() if v > 0}
        if not ss or not bd:
            self.text(X, y + 48, "No sessions yet.", DIM, self.f_ui)
            return y + 90
        recs = []
        L = max(ss, key=lambda x: x[1])
        recs.append(("Longest session", dur(L[1]), f"{L[0]:%d %b %Y}"))
        clean = [x for x in ss if not x[5]]
        if clean:
            C = max(clean, key=lambda x: x[1])
            recs.append(("Longest without a pause", dur(C[1]), f"{C[0]:%d %b %Y}"))
        d = max(bd, key=bd.get)
        recs.append(("Best day", dur(bd[d]), f"{d:%a %d %b %Y}"))
        wk, mo = defaultdict(float), defaultdict(float)
        for dd, v in bd.items():
            wk[week_start(dd)] += v
            mo[(dd.year, dd.month)] += v
        w = max(wk, key=wk.get)
        recs.append(("Best week", dur(wk[w]), f"w/c {w:%d %b %Y}"))
        m = max(mo, key=mo.get)
        recs.append(("Best month", dur(mo[m]), f"{date(m[0], m[1], 1):%B %Y}"))
        cnt = defaultdict(int)
        for x in ss:
            cnt[x[0].date()] += 1
        dc = max(cnt, key=cnt.get)
        recs.append(("Most sessions in a day", str(cnt[dc]), f"{dc:%a %d %b %Y}"))
        target = self.goals.get((self.tag_filter or "", "day")) or 3600
        _, best, end = self._streak_runs(target)
        recs.append((f"Longest streak ({dur(target)}+)", f"{best} day{'s' * (best != 1)}",
                     f"to {end:%d %b %Y}" if end else "–"))
        E = min(ss, key=lambda x: (x[0].hour, x[0].minute))
        recs.append(("Earliest start", f"{E[0]:%H:%M}", f"{E[0]:%d %b %Y}"))
        cols = 2 if W >= 720 else 1
        colw = W / cols
        rows = (len(recs) + cols - 1) // cols
        for i, (lab, val, when) in enumerate(recs):
            ci, ri = divmod(i, rows)
            x0, yy = X + ci * colw, y + 50 + ri * 26
            self.text(x0, yy, self.fit(lab, 175), DIM, self.f_ui)
            self.text(x0 + 180, yy, val, FG, self.f_ui)
            self.text(x0 + 260, yy, self.fit(when, colw - 270, self.f_small), DIM)
        return y + 50 + rows * 26 + 20

    def _badges(self, y):
        """Milestones: earned ones in gold, the rest dim with progress on hover."""
        X, W, c = self.X, self.W, self.c
        m = badge_metrics(self.all_ss, self.goals.get(("", "week")))
        got_n = sum(1 for b in BADGES if m.get(b[4], 0) >= b[5])
        tip = self.section(y, "Badges", f"{got_n} of {len(BADGES)} earned  ·  hover a badge for details")
        per_row = max(3, int(W // 118))
        cw, ch = W / per_row, 78
        for i, (bid, short, name, desc, metric, target) in enumerate(BADGES):
            r, k = divmod(i, per_row)
            cx, cy = X + k * cw + cw / 2, y + 66 + r * ch
            got = m.get(metric, 0) >= target
            o = c.create_oval(cx - 19, cy - 19, cx + 19, cy + 19, fill=AMBER if got else BG,
                              outline=AMBER if got else "#333333", width=2)
            t = self.text(cx, cy, short, BG if got else DIM, self.f_small, anchor="center")
            self.text(cx, cy + 32, self.fit(name, cw - 10, self.f_small), FG if got else DIM, anchor="center")
            val = m.get(metric, 0)
            prog = "earned" if got else (f"{int(val)} of {target}" if target > 1 else "not yet")
            for it in (o, t):
                self.hover(it, tip, f"{name}:  {desc}   ·   {prog}")
        rows = (len(BADGES) + per_row - 1) // per_row
        return y + 66 + rows * ch + 4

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

    def _search(self):
        if self.search:
            self._set_search("")
        else:
            SearchDialog(self, self.app, self._set_search)

    def _set_search(self, text):
        self.search = text
        top = self.c.yview()[0]
        self.draw()
        self.c.yview_moveto(top)

    def _toggle_recent(self):
        self.n_recent = {5: 25, 25: 100, 100: 5}.get(self.n_recent, 5)
        self.draw()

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
