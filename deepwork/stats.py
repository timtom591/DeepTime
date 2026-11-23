"""Anki-style statistics window."""
import os
import statistics
import tkinter as tk
import tkinter.font as tkfont
from collections import defaultdict
from datetime import datetime, date, timedelta

from .config import BG, FG, DIM, GRID, ACCENT, ACCENT2, RED, AMBER, GREEN, HEAT, HEAT_MIN, EXPORT_DIR, UNTAGGED
from .util import dur, split, bar_color, week_start, mix, week_pace, deadline_status, stars
from .widgets import TagMenu
from .editor import SessionDialog, GoalsDialog

LENGTH_EDGES = [0, 15, 30, 45, 60, 90, 120, 10_000]
LENGTH_NAMES = ["<15m", "15–30m", "30–45m", "45–60m", "60–90m", "90–120m", "2h+"]


def length_bucket(minutes):
    return next(k for k in range(7) if LENGTH_EDGES[k] <= minutes < LENGTH_EDGES[k + 1])


class Stats(tk.Toplevel):
    PERIODS = [("1 month", 30), ("3 months", 91), ("1 year", 365), ("all", None)]
    W, X = 720, 40   # drawing width (recomputed from the window on every draw) and left margin
    MIN_W = 640      # narrowest layout; below this the tables would overlap

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Deep Work · Stats")
        self.configure(bg=BG)
        self.k = app.k
        self.geometry(f"{int(780 * self.k)}x{int(860 * self.k)}")
        self.minsize(int((self.MIN_W + 2 * self.X) * self.k), int(400 * self.k))
        self.f_title, self.f_head = (app.thin, 20), (app.ui, 12)
        self.f_ui, self.f_small, self.f_note = app.f_ui, app.f_small, (app.ui, 9, "italic")
        self.ui_font = tkfont.Font(font=self.f_ui)
        self.c = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.c.pack(fill="both", expand=True)
        self.c.configure(yscrollincrement=1)          # scroll in single pixels so motion can be eased
        self._pending, self._scroll_job = 0.0, None
        self.bind("<MouseWheel>", lambda e: self._smooth(-e.delta / 120 * 100))   # ~100 px per notch
        self.bind("<Up>", lambda e: self._smooth(-80))
        self.bind("<Down>", lambda e: self._smooth(80))
        self.bind("<Prior>", lambda e: self._smooth(-0.9 * self.c.winfo_height() / self.k))
        self.bind("<Next>", lambda e: self._smooth(0.9 * self.c.winfo_height() / self.k))
        self.bind("<Home>", lambda e: self.c.yview_moveto(0))
        self.bind("<End>", lambda e: self.c.yview_moveto(1))
        self._resize_job, self._drawn_w = None, None
        self.c.bind("<Configure>", self._on_resize)
        self.period, self.year, self.tag_filter = 91, date.today().year, None
        self.n_recent, self.pop, self.status_msg = 5, None, ""
        self.reload()

    # ------------------------------------------------------------ data
    def reload(self):
        st = self.app.store
        self.all_iv, self.all_ss = st.intervals(), st.sessions()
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
    def text(self, x, y, t, color=FG, font=None, anchor="w"):
        return self.c.create_text(x, y, text=t, fill=color, font=font or self.f_small, anchor=anchor)

    def measure(self, s):
        return self.ui_font.measure(s) / self.k

    def section(self, y, title, subtitle=""):
        self.text(self.X, y, title, FG, self.f_head)
        if subtitle:
            self.text(self.X, y + 20, subtitle, DIM)
        return self.text(self.X + self.W - 20, y, "", ACCENT2, anchor="e")   # hover read-out

    def hover(self, item, tip, msg):
        self.c.tag_bind(item, "<Enter>", lambda e: self.c.itemconfig(tip, text=msg))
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
                self.c.itemconfig(tip, text=describe(px, py) or "")
            self.c.tag_bind(item, "<Motion>", motion)
            self.c.tag_bind(item, "<Leave>", lambda e: self.c.itemconfig(tip, text=""))
        return item

    def pill(self, x, y, w, f, h=6):
        self.c.create_line(x, y, x + w, y, width=h * self.k, capstyle="round", fill="#1E1E1E")
        if f > 0:
            self.c.create_line(x, y, x + w * min(f, 1.0) + 0.01, y, width=h * self.k,
                               capstyle="round", fill=bar_color(f))

    def bars(self, x, y, w, h, vals, tip, tips, labels=(), fmt_axis=lambda v: dur(v * 60), cum=False, top=None, stacks=None):
        c = self.c
        top = top or (max(vals) if vals and max(vals) > 0 else 1)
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
        if cum and vals and sum(vals) > 0:
            total, run, pts = sum(vals), 0, []
            for i, v in enumerate(vals):
                run += v
                pts += [x + (i + 1) * bw, y + h - h * run / total]
            c.create_line(x, y + h, *pts, fill=ACCENT2, width=1.5)
            self.text(x + w + 8, y, dur(total * 60), ACCENT2)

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
        cw = c.winfo_width()
        if cw > 1:                                   # fit the layout to the window width
            self.W = max(self.MIN_W, cw / self.k - 2 * self.X)
        self._drawn_w = cw
        self.today = today = date.today()
        self.days = self.period or max(1, (today - (min(self.by_day) if self.by_day else today)).days + 1)
        self.cutoff = today - timedelta(days=self.days - 1)
        self.cut_dt = datetime.combine(self.cutoff, datetime.min.time())
        y = self._header(36)
        for part in (self._today, self._goals, self._deadlines, self._weekly, self._recent, self._calendar, self._focus_time,
                     self._hourly, self._quality, self._tags, self._lengths, self._ratings):
            y = part(y)
        c.scale("all", 0, 0, self.k, self.k)
        c.config(scrollregion=(0, 0, (self.W + 2 * self.X) * self.k, (y + 20) * self.k))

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
                if tx > X + W - 80:
                    tx, y = X, y + 22
        return y + 52

    def _today(self, y):
        X, today = self.X, self.today
        self.section(y, "Today")
        t_sec = self.by_day.get(today, 0)
        t_n = sum(1 for s in self.ss if s[0].date() == today)
        wk = sum(self.by_day.get(today - timedelta(days=i), 0) for i in range(today.weekday() + 1))
        self.text(X, y + 24, f"Focused {dur(t_sec)} across {t_n} session{'s' * (t_n != 1)} today."
                  if t_n else "No deep work logged yet today.", DIM, self.f_ui)
        self.text(X, y + 44, f"This week: {dur(wk)}", DIM, self.f_ui)
        return y + 82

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
            self.text(X, gy, label[:26], lcol, self.f_ui)
            self.pill(X + 200, gy, pw, f)
            self.text(X + 220 + pw, gy, f"{dur(done)} / {dur(target)}", DIM, self.f_ui)
            self.text(X + W, gy, "✓ done" if f >= 1 else f"{f * 100:.0f}%",
                      bar_color(f) if f >= 1 else DIM, self.f_ui, anchor="e")
            if f < 1:
                if kind == "day":
                    pace = f"{dur(target - done)} to go today"
                else:
                    proj, per_day, left = week_pace(done, target, today.weekday())
                    pace = (f"On pace for {dur(proj)}  ·  {dur(per_day)} a day for the {left} day"
                            f"{'s' * (left != 1)} left (including today) gets you there")
                self.text(X + 200, gy + 17, pace, DIM)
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
            self.text(X, gy, ("#" + tag)[:20], self.col(tag), self.f_ui)
            self.pill(X + 200, gy, pw, done / target)
            self.text(X + 220 + pw, gy, f"{dur(done)} / {dur(target)}", DIM, self.f_ui)
            label, colour = states[st["state"]]
            self.text(X + W, gy, label, colour, self.f_ui, anchor="e")
            if st["state"] == "done":
                detail = f"Reached by {due:%a %d %b}"
            elif st["state"] == "overdue":
                detail = f"Was due {due:%a %d %b}; finished {dur(target - st['left'])}, {dur(st['left'])} short"
            else:
                detail = (f"{dur(st['left'])} to go by {due:%a %d %b} ({st['days_left']} days)  ·  "
                          f"need {dur(st['per_day'])} a day  ·  your last 14 days: {dur(recent)} a day")
            self.text(X + 200, gy + 17, detail, DIM)
            gy += 47
        return gy + 24

    def _weekly(self, y):
        X, today = self.X, self.today
        ws, n = week_start(today), today.weekday() + 1
        lws = ws - timedelta(days=7)

        def window(start):
            ds = {start + timedelta(days=i) for i in range(n)}
            sess = [s for s in self.ss if s[0].date() in ds]
            rated = [s[3] for s in sess if s[3]]
            return dict(time=sum(self.by_day.get(d, 0) for d in ds), n=len(sess),
                        avg=sum(s[1] for s in sess) / len(sess) if sess else None,
                        focus=statistics.mean(rated) if rated else None)

        a, b = window(ws), window(lws)
        self.section(y, "Weekly review",
                     f"This week so far vs last week up to {(lws + timedelta(days=n - 1)):%A}")
        ry = y + 50
        for cx, lab in ((200, "this week"), (330, "last week"), (460, "change")):
            self.text(X + cx, ry, lab, DIM)
        ry += 24
        for name, key, f, absolute in (("Focus time", "time", dur, False), ("Sessions", "n", str, False),
                                       ("Average session", "avg", dur, False),
                                       ("Average focus", "focus", lambda v: f"{v:.1f}", True)):
            va, vb = a[key], b[key]
            self.text(X, ry, name, FG, self.f_ui)
            self.text(X + 200, ry, "–" if va is None else f(va), FG, self.f_ui)
            self.text(X + 330, ry, "–" if vb is None else f(vb), DIM, self.f_ui)
            self.delta(X + 460, ry, va, vb, absolute)
            ry += 24
        if self.tag_filter is None:
            cur = {t: sum(self.tag_day.get((t, ws + timedelta(days=i)), 0) for i in range(n)) for t in self.tag_list}
            prev = {t: sum(self.tag_day.get((t, lws + timedelta(days=i)), 0) for i in range(n)) for t in self.tag_list}
            shown = sorted((t for t in self.tag_list if cur[t] or prev[t]), key=lambda t: -(cur[t] + prev[t]))[:6]
            if shown:
                ry += 8
                for t in shown:
                    self.text(X, ry, "#" + t[:20], self.col(t), self.f_ui)
                    self.text(X + 200, ry, dur(cur[t]), FG, self.f_ui)
                    self.text(X + 330, ry, dur(prev[t]), DIM, self.f_ui)
                    self.delta(X + 460, ry, cur[t], prev[t])
                    ry += 24
        return ry + 30

    def _recent(self, y):
        X, W, today = self.X, self.W, self.today
        self.section(y, "Recent sessions", "Click the time to edit or delete a session, or the tag to change it")
        nxt = {5: 25, 25: 100, 100: 5}.get(self.n_recent, 5)
        more = self.text(X + W, y, "show fewer" if nxt == 5 else "show more", DIM, self.f_ui, anchor="e")
        self.clickable(more, self._toggle_recent)
        ry = y + 46
        rec = self.app.store.recent(self.n_recent, self.tag_filter)
        if not rec:
            self.text(X, ry, "No sessions yet.", DIM, self.f_ui)
            ry += 26
        for sid, st, en, secs, label, rating, pauses, note, manual in rec:
            st, en = datetime.fromisoformat(st), datetime.fromisoformat(en)
            when = ("Today" if st.date() == today else
                    "Yesterday" if st.date() == today - timedelta(days=1) else st.strftime("%a %d %b"))
            it = self.text(X, ry, f"{when}   {st:%H:%M}–{en:%H:%M}", DIM, self.f_ui)
            self.clickable(it, lambda i=sid: self._edit_session(i))
            self.text(X + 230, ry, dur(secs), FG, self.f_ui)
            it = self.text(X + 320, ry, ("#" + label) if label else "+ add tag",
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
        yr = self.year
        first_year = min([d.year for d in self.by_day] + [today.year])
        for txt, new, xx in (("‹", yr - 1, X + 96), (str(yr), None, X + 116), ("›", yr + 1, X + 160)):
            ok = new is None or first_year <= new <= today.year
            it = self.text(xx, y, txt, FG if new is None else (DIM if ok else GRID), self.f_head)
            if new is not None and ok:
                self.clickable(it, lambda n=new: self._set_year(n))
        jan1, dec31 = date(yr, 1, 1), date(yr, 12, 31)
        start = week_start(jan1)
        step = min(22.0, (W - 30) / 54)              # squares grow with the window
        gx, gy, cs = X + 26, y + 40, step * 0.8
        for r, lab in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
            self.text(X, gy + r * step + cs / 2, lab, DIM)
        base = self.col(self.tag_filter) if self.tag_filter else None   # filtered: shades of the tag colour
        heat = ([HEAT[0]] + [mix(HEAT[0], base, t) for t in (0.3, 0.5, 0.7, 0.9)] + [mix(base, "#FFFFFF", 0.3)]
                if base else HEAT)
        cells, d = [], jan1
        while d <= dec31:
            col, row = (d - start).days // 7, d.weekday()
            if d.day == 1:
                self.text(gx + col * step, gy - 12, d.strftime("%b"), DIM)
            mins = self.by_day.get(d, 0) / 60
            lvl = max(i for i, t in enumerate(HEAT_MIN) if mins >= t) if mins > 0 else 0
            x0, y0 = gx + col * step, gy + row * step
            cells.append((x0, y0, x0 + cs, y0 + cs, heat[lvl] if d <= today else "#141414"))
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
        self.text(X, gy + 7 * step + 22,
                  f"{yr}: days studied {len(studied)}/{span} ({100 * len(studied) // span}%)   ·   "
                  f"Total {dur(sum(self.by_day[d] for d in studied))}   ·   "
                  f"Average per studied day {dur(avg)}   ·   Current streak {cur}d   ·   Longest {longest}d", DIM)
        lx = X + W - len(HEAT) * 14 - 230
        self.text(lx, y, "less", DIM, anchor="e")
        for k, col in enumerate(heat):
            c.create_rectangle(lx + 6 + k * 14, y - 5, lx + 16 + k * 14, y + 5, fill=col, outline="")
        self.text(lx + 10 + len(HEAT) * 14, y, "more", DIM)
        return gy + 7 * step + 64

    def _focus_time(self, y):
        X, W, today, days, cutoff = self.X, self.W, self.today, self.days, self.cutoff
        weekly = days > 120
        tip = self.section(y, "Focus time",
                           ("Per week" if weekly else "Per day") + " in the selected period, with cumulative total")
        vals, tips, labels, stacks = [], [], [], []
        order = [self.tag_filter] if self.tag_filter else self.tag_list + [None]

        def segs(days_list):                       # minutes per tag, stacked in tag colours
            out = [(sum(self.tag_day.get((t, d), 0) for d in days_list) / 60, self.col(t)) for t in order]
            return [x for x in out if x[0] > 0]
        if weekly:
            first, k = week_start(cutoff), 0
            while first + timedelta(weeks=k) <= today:
                wk0 = first + timedelta(weeks=k)
                v = sum(self.by_day.get(wk0 + timedelta(days=j), 0) for j in range(7)) / 60
                vals.append(v)
                stacks.append(segs([wk0 + timedelta(days=j) for j in range(7)]))
                tips.append(f"Week of {wk0.strftime('%d %b %Y')}: {dur(v * 60)}")
                if wk0.day <= 7:
                    labels.append((k, wk0.strftime("%b")))
                k += 1
        else:
            for i in range(days):
                d = cutoff + timedelta(days=i)
                v = self.by_day.get(d, 0) / 60
                vals.append(v)
                stacks.append(segs([d]))
                tips.append(f"{d.strftime('%a %d %b')}: {dur(v * 60)}")
                if days <= 31 and d.weekday() == 0 or days > 31 and d.day == 1:
                    labels.append((i, d.strftime("%d %b") if days <= 31 else d.strftime("%b")))
        self.bars(X + 52, y + 50, W - 112, 140, vals, tip, tips, labels, cum=True, stacks=stacks)
        p_total = sum(self.by_day.get(cutoff + timedelta(days=i), 0) for i in range(days))
        p_days = sum(1 for i in range(days) if self.by_day.get(cutoff + timedelta(days=i), 0) >= 60)
        self.text(X, y + 222, f"Total {dur(p_total)}   ·   Days studied {p_days}/{days}   ·   "
                              f"Average per studied day {dur(p_total / p_days if p_days else 0)}   ·   "
                              f"Average over period {dur(p_total / days)}", DIM)
        return y + 262

    def _hourly(self, y):
        X, W = self.X, self.W
        tip = self.section(y, "Hourly breakdown", "When in the day you do deep work")
        hours = [0.0] * 24
        per = [defaultdict(float) for _ in range(24)]
        for a, b, lab in self.iv:
            if b > self.cut_dt:
                for s, sec in split(max(a, self.cut_dt), b, "hour"):
                    hours[s.hour] += sec / 60
                    per[s.hour][lab] += sec / 60
        order = [self.tag_filter] if self.tag_filter else self.tag_list + [None]
        stacks = [[(p[t], self.col(t)) for t in order if p.get(t)] for p in per]
        self.bars(X + 52, y + 50, W - 112, 120, hours, tip,
                  [f"{h:02d}:00–{(h + 1) % 24:02d}:00: {dur(v * 60)}" for h, v in enumerate(hours)],
                  [(h, f"{h:02d}") for h in range(0, 24, 3)], stacks=stacks)
        if sum(hours):
            peak = max(range(24), key=lambda h: hours[h])
            self.text(X, y + 200, f"Most productive hour {peak:02d}:00–{peak + 1:02d}:00", DIM)
        return y + 240

    def _quality(self, y):
        X, W = self.X, self.W
        rated = [s for s in self.ss if s[3] and s[0] >= self.cut_dt]
        tip = self.section(y, "Focus quality", "Average focus rating by start hour (left) and session length (right)")
        if len(rated) < 3:
            self.text(X, y + 48, "Rate at least 3 sessions (1–5 after you stop) to see when you focus best.",
                      DIM, self.f_ui)
            return y + 92
        by_h, by_len = defaultdict(list), defaultdict(list)
        for s in rated:
            by_h[s[0].hour].append(s[3])
            by_len[length_bucket(s[1] / 60)].append(s[3])
        lw = (W - 112) * 0.58
        self.bars(X + 52, y + 50, lw, 100, [statistics.mean(by_h[h]) if by_h[h] else 0 for h in range(24)], tip,
                  [f"Starting {h:02d}:00: average {statistics.mean(by_h[h]):.1f} from {len(by_h[h])} session(s)"
                   if by_h[h] else f"Starting {h:02d}:00: no rated sessions" for h in range(24)],
                  [(h, f"{h:02d}") for h in range(0, 24, 6)], fmt_axis=lambda v: f"{v:.1f}", top=5)
        rx = X + 52 + lw + 50
        self.bars(rx, y + 50, X + W - 20 - rx, 100,
                  [statistics.mean(by_len[i]) if by_len[i] else 0 for i in range(7)], tip,
                  [f"{LENGTH_NAMES[i]}: average {statistics.mean(by_len[i]):.1f} from {len(by_len[i])} session(s)"
                   if by_len[i] else f"{LENGTH_NAMES[i]}: no rated sessions" for i in range(7)],
                  [(i, ["<15", "15", "30", "45", "60", "90", "2h"][i]) for i in range(7)],
                  fmt_axis=lambda v: f"{v:.1f}", top=5)
        notes = []
        best_h = sorted((h for h in by_h if len(by_h[h]) >= 2), key=lambda h: -statistics.mean(by_h[h]))[:2]
        if best_h:
            notes.append("Best start times " + ", ".join(f"{h:02d}:00" for h in best_h) +
                         f" (avg {statistics.mean(by_h[best_h[0]]):.1f})")
        best_l = sorted((i for i in by_len if len(by_len[i]) >= 2), key=lambda i: -statistics.mean(by_len[i]))[:1]
        if best_l:
            notes.append(f"Best length {LENGTH_NAMES[best_l[0]]} (avg {statistics.mean(by_len[best_l[0]]):.1f})")
        no_p, with_p = [s[3] for s in rated if not s[5]], [s[3] for s in rated if s[5]]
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
            it = self.text(X, ty, name[:16], col, self.f_ui)
            if name != "untagged":
                self.clickable(it, lambda n=name: self._set_tag(n))
            self.text(X + 150, ty, str(len(lst)), DIM, self.f_ui)
            self.text(X + 230, ty, dur(total), FG, self.f_ui)
            self.text(X + 320, ty, dur(total / len(lst)), DIM, self.f_ui)
            self.text(X + 420, ty, f"{statistics.mean(rated):.1f} ★" if rated else "–", DIM, self.f_ui)
            bw = 80 * total / top
            c.create_rectangle(X + 510, ty - 4, X + 510 + max(2, bw), ty + 4, fill=self.col(name), outline="")
            self.text(X + 516 + bw, ty, f"{100 * total / grand:.0f}%", DIM)
            self.text(X + W, ty, "today" if last.date() == today else last.strftime("%d %b"), DIM,
                      self.f_ui, anchor="e")
            ty += 24
        if not rows:
            self.text(X, ty, "No sessions in this period.", DIM)
            ty += 24
        return ty + 30

    def _lengths(self, y):
        X, W = self.X, self.W
        tip = self.section(y, "Session lengths")
        lens = [s[1] / 60 for s in self.ss if s[0] >= self.cut_dt]
        counts = [sum(1 for m in lens if length_bucket(m) == i) for i in range(7)]
        self.bars(X + 52, y + 40, W - 112, 110, counts, tip,
                  [f"{LENGTH_NAMES[i]}: {counts[i]} session{'s' * (counts[i] != 1)}" for i in range(7)],
                  list(enumerate(LENGTH_NAMES)), fmt_axis=lambda v: f"{v:.0f}")
        if lens:
            self.text(X, y + 180, f"Sessions {len(lens)}   ·   Average {dur(statistics.mean(lens) * 60)}   ·   "
                                  f"Median {dur(statistics.median(lens) * 60)}   ·   "
                                  f"Longest {dur(max(lens) * 60)}", DIM)
        return y + 220

    def _ratings(self, y):
        X, W = self.X, self.W
        tip = self.section(y, "Focus ratings")
        ss = [s for s in self.ss if s[0] >= self.cut_dt]
        rated = [s for s in ss if s[3]]
        steps = [h / 2 for h in range(1, 11)]            # ½ … ★★★★★
        groups = [[s for s in rated if abs(s[3] - v) < 0.01] for v in steps]
        counts = [len(g) for g in groups]
        self.bars(X + 52, y + 40, W - 112, 100, counts, tip,
                  [f"{stars(v)}  {n} session{'s' * (n != 1)}" + (f", average {dur(statistics.mean(x[1] for x in g))}" if g else "")
                   for v, n, g in zip(steps, counts, groups)],
                  [(0, "½"), (1, "★"), (3, "★★"), (5, "★★★"), (7, "★★★★"), (9, "★★★★★")],
                  fmt_axis=lambda v: f"{v:.0f}", stacks=[[(n, GREEN)] for n in counts])
        if rated:
            avg = statistics.mean(s[3] for s in rated)
            self.text(X, y + 170, f"Average {avg:.1f}  {stars(round(avg * 2) / 2)}   ·   "
                                  f"Rated {len(rated)}/{len(ss)} sessions", DIM)
        return y + 210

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

    def _toggle_recent(self):
        self.n_recent = {5: 25, 25: 100, 100: 5}.get(self.n_recent, 5)
        self.draw()

    def _set_year(self, y):
        self.year = y
        self.draw()

    def _set_period(self, d):
        self.period = d
        self.draw()
