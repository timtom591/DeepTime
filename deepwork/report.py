"""Weekly report: a Screen Time-style summary of one week (focus time and change, daily bars,
sessions, focus efficiency, best day and hours, subjects). Uses only the Store and the pure core."""
import tkinter as tk
from collections import defaultdict
from datetime import date, datetime, timedelta

from .config import BG, FG, DIM, PANEL, ACCENT, ACCENT2, GREEN, RED
from .insights import best_window, session_segments, segment_counts, usual_curve, pace_verdict
from .util import dur, mix, week_start
from .widgets import hatch, round_rect, smooth_cards
from .logo import logo_image
from .winapi import copy_widget_image
from .pages import Page


def weekly_summary(store, ws):
    """Everything the report shows for the week starting on Monday `ws` (pure data, no window)."""
    we = ws + timedelta(days=6)
    days = [ws + timedelta(days=i) for i in range(7)]
    per_day = [store.total_between(d, d) for d in days]
    total = sum(per_day)
    prev = store.total_between(ws - timedelta(days=7), ws - timedelta(days=1))
    sess = [x for x in store.sessions() if ws <= x[0].date() <= we]
    rows = [r for r in store.pause_rows(ws) if r[0].date() <= we]
    f_s, p_s = sum(r[1] for r in rows), sum(r[2] for r in rows)
    start, end = datetime.combine(ws, datetime.min.time()), datetime.combine(we + timedelta(days=1), datetime.min.time())
    iv = [(max(a, start), min(b, end), t) for a, b, t in store.intervals() if b > start and a < end]
    hours, bh, share = best_window(iv, start)
    tags = defaultdict(float)
    for t in store.tags():
        v = store.total_between(ws, we, t)
        if v > 0:
            tags[t] = v
    untagged = total - sum(tags.values())
    if untagged > 60:
        tags[None] = untagged
    best_i = max(range(7), key=lambda i: per_day[i]) if total else None
    day_tags = []
    for d, v in zip(days, per_day):
        parts = {t: store.total_between(d, d, t) for t, _ in tags.items() if t}
        parts = {t: x for t, x in parts.items() if x > 0}
        rest = v - sum(parts.values())
        if rest > 30:
            parts[None] = rest
        day_tags.append(parts)
    return dict(ws=ws, we=we, days=days, per_day=per_day, day_tags=day_tags, total=total, prev=prev,
                change=(total - prev) / prev if prev else None, sessions=len(sess),
                avg_session=total / len(sess) if sess else 0, efficiency=f_s / (f_s + p_s) if f_s + p_s else None,
                best_day=(days[best_i], per_day[best_i]) if best_i is not None else None,
                best_hours=(bh, share) if bh is not None else None,
                tags=sorted(tags.items(), key=lambda kv: -kv[1]), goal=store.goals().get(("", "week")))


class _Report(Page):
    """What the reports share: a page in Stats with Copy as image, drawing helpers in logical units (scaled once at
    the end), the 2 x 2 tiles and the DeepTime brand line."""
    W = 540
    COLUMN = 540

    def __init__(self, app, title):
        if app.stats_win is None or not app.stats_win.winfo_exists():
            app._open_stats()                               # reports live in the Stats window
        super().__init__(app.stats_win, app)                # the report draws its own title, so the image has it
        self.k = app.k
        self.f_title = (app.ui, 22, "bold")
        self.f_big = (app.ui, 30, "bold")
        self.f_head = (app.ui, 12, "bold")
        self.c = tk.Canvas(self, bg=BG, highlightthickness=0, width=int(self.W * self.k))
        self.c._rr = []                                     # rounded shapes: smoothed after scaling
        self.c.pack()
        self.copy_btn = self.footer([("copy as image", self._copy, ACCENT2, "left")])["copy as image"]

    def _copy(self):
        c, arrows, pad = self.c, set(), 8 * self.k            # the picture is for sharing: leave out the arrow buttons
        for i in c.find_all():
            if c.type(i) == "text" and c.itemcget(i, "text") in ("\u2039", "\u203a"):
                x0, y0, x1, y1 = c.bbox(i)
                arrows |= set(c.find_overlapping(x0 - pad, y0 - pad, x1 + pad, y1 + pad))
        for i in arrows:
            c.itemconfig(i, state="hidden")
        ok = copy_widget_image(c, self.view)                # all of it, even the part you'd have to scroll to
        for i in arrows:
            c.itemconfig(i, state="normal")
        self.copy_btn.config(text="Copied \u2713" if ok else "Couldn\u2019t copy")
        self.after(2000, lambda: self.copy_btn.winfo_exists() and self.copy_btn.config(text="Copy as image"))

    def text(self, x, y, s, fill=FG, font=None, anchor="w"):
        return self.c.create_text(x, y, text=s, fill=fill, font=font or self.f_ui, anchor=anchor)

    def card(self, y0, y1):
        r = round_rect(self.c, 20, y0, self.W - 20, y1, 16, fill=PANEL, outline="")
        self.c.tag_lower(r)

    def tiles(self, y, tiles):
        """Four (label, value, sub) tiles in a 2 x 2 grid from y; returns the y below them."""
        tw, th = (self.W - 40 - 12) / 2, 92
        for i, (label, value, sub) in enumerate(tiles):
            r, col = divmod(i, 2)
            x0, ty = 20 + col * (tw + 12), y + r * (th + 12)
            round_rect(self.c, x0, ty, x0 + tw, ty + th, 16, fill=PANEL, outline="")
            self.text(x0 + 20, ty + 24, label, DIM, self.f_small)
            self.text(x0 + 20, ty + 52, value, FG, (self.app.ui, 18, "bold"))
            self.text(x0 + 20, ty + 76, sub, DIM, self.f_small)
        return y + 2 * (th + 12) + 4

    def finish(self, y):
        """Size the canvas, scale to the screen, and put the DeepTime brand line above everything."""
        c, top = self.c, 34
        c.tag_raise("vpatch")                              # chart values above every line drawn after them
        c.tag_raise("vlabel")
        c.move("all", 0, top)
        c.config(height=int((y + top) * self.k))
        c.scale("all", 0, 0, self.k, self.k)
        smooth_cards(c, self.k)
        self._logo = logo_image(self, int(22 * self.k))
        c.create_image(int(24 * self.k), int(14 * self.k), image=self._logo, anchor="nw")
        c.create_text(int(24 * self.k) + self._logo.width() + int(8 * self.k), int(14 * self.k) + self._logo.height() / 2,
                      text="DeepTime", fill=FG, font=(self.app.ui, 12, "bold"), anchor="w")


class WeeklyReport(_Report):
    """The report window. ‹ › steps through earlier weeks."""

    def __init__(self, app, ws=None):
        super().__init__(app, "Weekly report")
        self.ws = ws or week_start(date.today())
        self.bind("<Left>", lambda e: self.step(-1))
        self.bind("<Right>", lambda e: self.step(1))
        self.draw()

    def step(self, d):
        nxt = self.ws + timedelta(days=7 * d)
        if nxt <= week_start(date.today()):
            self.ws = nxt
            self.draw()

    def draw(self):
        c, W = self.c, self.W
        c.delete("all")
        s = weekly_summary(self.app.store, self.ws)
        this_week = self.ws == week_start(date.today())

        # header
        self.text(24, 36, "Weekly report", FG, self.f_title)
        rng = f"{s['ws']:%d %b} – {s['we']:%d %b %Y}" + ("  ·  so far" if this_week else "")
        self.text(24, 66, rng, DIM, self.f_small)
        for i, (glyph, d, ok) in enumerate((("‹", -1, True), ("›", 1, not this_week))):
            x = W - 24 - (1 - i) * 40 - 30
            b = round_rect(c, x, 22, x + 32, 50, 14, fill=mix(FG, BG, 0.86 if ok else 0.94), outline="")
            t = self.text(x + 16, 36, glyph, FG if ok else mix(FG, BG, 0.6), self.f_ui, "center")
            if ok:
                for it in (b, t):
                    c.tag_bind(it, "<Button-1>", lambda e, d=d: self.step(d))

        # focus time: headline, change, daily bars with average line
        y = 96
        self.text(40, y + 26, "FOCUS TIME", DIM, self.f_small)
        self.text(40, y + 62, dur(s["total"]) if s["total"] else "0m", FG, self.f_big)
        if this_week and s["prev"]:                 # a week in progress isn't compared with a whole week
            self.text(40, y + 96, f"so far  ·  last week {dur(s['prev'])}", DIM, self.f_small)
        elif s["change"] is not None:
            up = s["change"] >= 0
            self.text(40, y + 96, f"{'▲' if up else '▼'} {abs(s['change']) * 100:.0f}% from last week",
                      GREEN if up else RED, self.f_small)
        elif s["total"]:
            self.text(40, y + 96, "your first tracked week", DIM, self.f_small)
        if s["goal"]:
            self.text(W - 40, y + 26, f"goal {dur(s['goal'])}  ·  {min(999, s['total'] / s['goal'] * 100):.0f}%",
                      GREEN if s["total"] >= s["goal"] else DIM, self.f_small, "e")
        # the chart: each bar is a day's focus split by subject, on a labelled hour scale
        self.text(40, y + 116, "Each bar is a day's focus, split by subject", DIM, self.f_small)
        cx, cw, ch, cy = 78, W - 78 - 40, 130, y + 146
        colours = {t: (self.app.store.tag_colors().get(t) or ACCENT) if t else mix(FG, PANEL, 0.45)
                   for parts in s["day_tags"] for t in parts}
        dgoal = self.app.store.goals().get(("", "day")) or (s["goal"] / 7 if s["goal"] else None)
        # average over finished days only: today isn't over yet (on a Monday, today stands in until then)
        done = [v for d, v in zip(s["days"], s["per_day"]) if d < date.today()]
        if not done:
            done = [v for d, v in zip(s["days"], s["per_day"]) if d <= date.today()] or [0]
        avg = sum(done) / len(done)
        peak = max(s["per_day"] + [dgoal or 0, 3600])
        tick = next((t for t in (1800, 3600, 7200, 10800, 14400) if peak / t <= 4), 21600)
        top = (int(peak // tick) + 1) * tick                   # the scale always ends on a round line
        py = lambda v: cy + ch - ch * v / top
        v = tick
        while v <= top:                                    # gridlines with round labels
            c.create_line(cx, py(v), cx + cw, py(v), fill=mix(FG, PANEL, 0.88))
            self.text(cx - 10, py(v), f"{v // 3600}h" if v % 3600 == 0 else dur(v), DIM, self.f_small, "e")
            v += tick
        c.create_line(cx, cy + ch, cx + cw, cy + ch, fill=mix(FG, PANEL, 0.75))
        bw = cw / 7
        for i, (d, v, parts) in enumerate(zip(s["days"], s["per_day"], s["day_tags"])):
            x0, x1 = cx + i * bw + bw * 0.24, cx + (i + 1) * bw - bw * 0.24
            base = cy + ch
            order = sorted(parts.items(), key=lambda kv: (kv[0] is None, -kv[1]))
            for j, (t, secs) in enumerate(order):        # stacked segments, the biggest subject at the bottom
                h = ch * secs / top
                if h < 0.8:
                    continue
                top_seg = j == len(order) - 1
                if top_seg:
                    round_rect(c, x0, base - h, x1, base, min(5, (x1 - x0) / 2, h / 2), fill=colours[t], outline="")
                    if h > 5:                              # square off the bottom so only the top is rounded
                        c.create_rectangle(x0, base - min(h, 5), x1, base, fill=colours[t], outline="")
                else:
                    c.create_rectangle(x0, base - h, x1, base, fill=colours[t], outline="")
                base -= h
            if v >= 60:                                   # the day's total above its bar
                lab = self.text((x0 + x1) / 2, py(v) - 9, dur(v), FG if d == date.today() else DIM, self.f_small, "center")
            bb = self.c.bbox(lab)                        # a card-coloured patch: lines pass behind the number
            if bb:
                self.c.create_rectangle(bb[0] - 3, bb[1] - 1, bb[2] + 3, bb[3] + 1, fill=PANEL, outline="", tags="vpatch")
                self.c.addtag_withtag("vlabel", lab)
            self.text((x0 + x1) / 2, cy + ch + 16, "MTWTFSS"[i], FG if d == date.today() else DIM, self.f_small, "center")
            if v:
                it = c.create_rectangle(x0, cy, x1, cy + ch, fill="", outline="")
                detail = "   ·   ".join(f"{t or 'untagged'} {dur(x)}" for t, x in order)
                c.tag_bind(it, "<Enter>", lambda e, d=d, txt=detail: self.c.itemconfig(self.tip, text=f"{d:%a}: {txt}"))
                c.tag_bind(it, "<Leave>", lambda e: self.c.itemconfig(self.tip, text=""))
        if s["total"]:
            c.create_line(cx, py(avg), cx + cw, py(avg), fill=FG, dash=(2, 3))
        if dgoal:
            c.create_line(cx, py(dgoal), cx + cw, py(dgoal), fill=GREEN, dash=(6, 4), width=2)
        # legend: subjects, then the two lines
        lx, ly = 40, cy + ch + 42
        for t in sorted(colours, key=lambda t: (t is None, t or "")):
            c.create_oval(lx, ly - 4, lx + 8, ly + 4, fill=colours[t], outline="")
            self.text(lx + 14, ly, t or "untagged", DIM, self.f_small)
            lx += 26 + len(t or "untagged") * 7
        lx, ly = 40, ly + 22
        if s["total"]:
            c.create_line(lx, ly, lx + 18, ly, fill=FG, dash=(2, 3))
            self.text(lx + 24, ly, f"daily average {dur(avg)}" + ("  (finished days)" if this_week else ""), DIM, self.f_small)
            lx += 40 if this_week else 0
            lx += 200
        if dgoal:
            c.create_line(lx, ly, lx + 18, ly, fill=GREEN, dash=(6, 4), width=1.5)
            self.text(lx + 24, ly, f"daily goal {dur(dgoal)}", GREEN, self.f_small)
        self.tip = self.text(W - 40, y + 62, "", DIM, self.f_small, "e")
        y1 = cy + ch + 96
        self.card(y, y1)

        # four tiles
        y = y1 + 16
        tiles = [("SESSIONS", str(s["sessions"]), f"average {dur(s['avg_session'])}" if s["sessions"] else "none yet"),
                 ("FOCUS EFFICIENCY", f"{s['efficiency'] * 100:.0f}%" if s["efficiency"] is not None else "–",
                  "of session time focused"),
                 ("BEST DAY", f"{s['best_day'][0]:%A}" if s["best_day"] and s["best_day"][1] else "–",
                  dur(s["best_day"][1]) if s["best_day"] and s["best_day"][1] else ""),
                 ("BEST HOURS", f"{s['best_hours'][0]:02d}–{s['best_hours'][0] + 2:02d}" if s["best_hours"] else "–",
                  f"{s['best_hours'][1] * 100:.0f}% of the week's focus" if s["best_hours"] else "")]
        y = self.tiles(y, tiles)

        # subjects
        if s["tags"]:
            rows = s["tags"][:6]
            y0 = y
            self.text(40, y + 26, "SUBJECTS", DIM, self.f_small)
            yy, mx = y + 58, max(v for _, v in rows)
            for t, v in rows:
                colour = (self.app.store.tag_colors().get(t) or ACCENT) if t else DIM
                c.create_oval(40, yy - 5, 50, yy + 5, fill=colour, outline="")
                self.text(60, yy, t or "untagged", FG, self.f_ui)
                bx0, bx1 = 200, W - 130
                round_rect(c, bx0, yy - 4, bx1, yy + 4, 4, fill=mix(FG, PANEL, 0.90), outline="")
                round_rect(c, bx0, yy - 4, bx0 + max(8, (bx1 - bx0) * v / mx), yy + 4, 4, fill=colour, outline="")
                self.text(W - 40, yy, dur(v), FG, self.f_ui, "e")
                yy += 32
            self.card(y0, yy - 6)
            y = yy + 6
        elif not s["total"]:
            self.card(y, y + 70)
            self.text(W / 2, y + 35, "No focus tracked this week yet.", DIM, self.f_ui, "center")
            y += 82

        self.finish(y)



class TodayReport(_Report):
    """Today on one page: the total and how it compares with your usual day, a few numbers, the 24-hour
    timeline, subjects and every session with its own timeline. Copy as image to share it."""

    def __init__(self, app):
        super().__init__(app, "Today report")
        self.draw()

    def draw(self):
        c, W, app, st = self.c, self.W, self.app, self.app.store
        c.delete("all")
        now = datetime.now()
        today, d0 = now.date(), datetime(now.year, now.month, now.day)
        colours = st.tag_colors()
        col = lambda t: (colours.get(t) or ACCENT) if t else mix(FG, PANEL, 0.45)
        iv = [(max(a, d0), b, t) for a, b, t in st.intervals() if b > d0]
        live = []
        if app.running and app.ev:
            live = [(app.start_dt + timedelta(seconds=a), app.start_dt + timedelta(seconds=b), app.cur_tag)
                    for kind, a, b in app.live_segments() if kind == "focus"]
        spans = iv + live
        total = sum((b - a).total_seconds() for a, b, _ in spans)
        sess = [x for x in st.sessions() if x[0].date() == today]

        self.text(24, 36, "Today report", FG, (app.ui, 22, "bold"))
        self.text(24, 66, f"{now:%A %d %B %Y}  \u00b7  so far, at {now:%H:%M}", DIM, self.f_small)

        # headline: total, and how it compares with your usual day at this time
        y = 96
        self.text(40, y + 26, "FOCUS TIME", DIM, self.f_small)
        self.text(40, y + 62, dur(total) if total else "0m", FG, (app.ui, 30, "bold"))
        days = [d for d in (today - timedelta(days=i) for i in range(1, 91))
                if st.total_between(d, d) > 0][:7]
        usual, n = usual_curve(st.intervals(), days, 5)
        if usual:
            idx = min(len(usual) - 1, (now.hour * 60 + now.minute) // 5)
            kind, diff = pace_verdict(total, usual[idx])
            msg, colour = {"above": (f"\u25b2 {dur(diff)} above your usual day", GREEN),
                           "below": (f"\u25bc {dur(-diff)} below your usual day", RED),
                           "on": ("right on your usual pace", ACCENT2)}[kind]
            self.text(40, y + 96, msg, colour, self.f_small)
        goal = st.goals().get(("", "day"))
        if goal:
            self.text(W - 40, y + 26, f"goal {dur(goal)}  \u00b7  {min(999, total / goal * 100):.0f}%",
                      GREEN if total >= goal else DIM, self.f_small, "e")
        # the day, 00:00 to 24:00
        bx, bw, by = 40, W - 80, y + 128
        round_rect(c, bx, by - 7, bx + bw, by + 7, 5, fill=mix(FG, PANEL, 0.9), outline="")
        for a, b, t in spans:
            x0 = bx + bw * (a - d0).total_seconds() / 86400
            x1 = bx + bw * (b - d0).total_seconds() / 86400
            c.create_rectangle(x0, by - 7, max(x1, x0 + 1.5), by + 7, fill=col(t), outline="")
        nx = bx + bw * (now - d0).total_seconds() / 86400
        c.create_line(nx, by - 11, nx, by + 11, fill=ACCENT2, width=2)
        for h in range(0, 25, 3):
            self.text(bx + bw * h / 24, by + 22, f"{h:02d}", DIM, self.f_small, "center")
        y1 = by + 40
        self.card(y, y1)

        # four tiles
        rows = st.pause_rows(today)
        f_s, p_s = sum(r[1] for r in rows), sum(r[2] for r in rows)
        if app.running:
            f_s, p_s = f_s + app.elapsed, p_s + app.paused_total()
        segs_all = [session_segments(st.session_events(x[4])) for x in sess]
        if app.running:
            segs_all.append(app.live_segments())
        n_p = sum(segment_counts(sg)[0] for sg in segs_all)
        n_b = sum(segment_counts(sg)[2] for sg in segs_all)
        longest = max([(b - a).total_seconds() for a, b, _ in spans] or [0])
        n_sess = len(sess) + (1 if app.running else 0)
        tiles = [("SESSIONS", str(n_sess), f"average {dur(total / n_sess)}" if n_sess else "none yet"),
                 ("FOCUS EFFICIENCY", f"{round(f_s / (f_s + p_s) * 100)}%" if f_s + p_s else "\u2013", "of session time focused"),
                 ("LONGEST STRETCH", dur(longest) if longest else "\u2013", "without a pause"),
                 ("PAUSES  \u00b7  BREAKS", f"{n_p}  \u00b7  {n_b}", "today")]
        y = y1 + 16
        y = self.tiles(y, tiles)

        # sessions, each with its timeline
        items = [(x[0], x[1], x[2], sg) for x, sg in zip(sess, segs_all)]
        if app.running:
            items.append((app.start_dt, app.elapsed, app.cur_tag, segs_all[-1]))
        if items:
            y0 = y
            self.text(40, y + 26, "SESSIONS", DIM, self.f_small)
            yy = y + 56
            for start, secs, tag, sg in items[:8]:
                self.text(40, yy, f"{start:%H:%M}", DIM, self.f_small)
                self.text(96, yy, dur(secs), FG, self.f_ui)
                self.text(170, yy, ("#" + tag) if tag else "untagged", col(tag), self.f_small)
                tot = max([b for _, _, b in sg] or [secs or 1]) or 1
                lx0, lw = 270, W - 270 - 40
                round_rect(c, lx0, yy - 3, lx0 + lw, yy + 3, 3, fill=mix(FG, PANEL, 0.9), outline="")
                for kind, a, b in (sg or [("focus", 0, secs)]):
                    xa, xb = lx0 + lw * a / tot, max(lx0 + lw * b / tot, lx0 + lw * a / tot + 1.5)
                    if kind == "focus":
                        c.create_rectangle(xa, yy - 3, xb, yy + 3, fill=col(tag), outline="")
                    elif kind in ("pause", "break"):
                        hatch(c, xa, yy - 3, xb, yy + 3, GREEN if kind == "break" else mix(FG, PANEL, 0.45), gap=4)
                yy += 26
            self.card(y0, yy - 4)
            y = yy + 8
        self.finish(y)                                    # with the brand line, like the weekly report



class YearReview(_Report):
    """The year on one page: totals, the best of it, hours per month and your subjects. Copy as image."""

    def __init__(self, app, year=None):
        today = date.today()
        self.years = sorted({x[0].year for x in app.store.sessions()} | {today.year})
        # in January it's last year you want to look back on
        self.year = year or (today.year - 1 if today.month == 1 and today.year - 1 in self.years else today.year)
        super().__init__(app, f"{self.year} in review")
        self.bind("<Left>", lambda e: self.step(-1))
        self.bind("<Right>", lambda e: self.step(1))
        self.draw()

    def step(self, d):
        i = self.years.index(self.year) + d if self.year in self.years else -1
        if 0 <= i < len(self.years):
            self.year = self.years[i]
            self.draw()
            self.view.yview_moveto(0)

    def draw(self):
        from statistics import median
        c, W, app, st = self.c, self.W, self.app, self.app.store
        c.delete("all")
        rows = [x for x in st.sessions() if x[0].year == self.year]
        colours = st.tag_colors()
        col = lambda t: (colours.get(t) or ACCENT) if t else mix(FG, PANEL, 0.45)
        self.text(24, 36, f"{self.year} in review", FG, (app.ui, 22, "bold"))
        for x, lab, d, on in ((W - 74, "\u2039", -1, self.year > self.years[0]), (W - 36, "\u203a", 1, self.year < self.years[-1])):
            r = round_rect(c, x - 15, 21, x + 15, 51, 15, fill=mix(FG, BG, 0.88 if on else 0.94), outline="")
            t = self.text(x, 36, lab, FG if on else mix(FG, BG, 0.7), self.f_head, "center")
            for it in (r, t) if on else ():
                c.tag_bind(it, "<Button-1>", lambda e, d=d: self.step(d))
                c.tag_bind(it, "<Enter>", lambda e: c.config(cursor="hand2"))
                c.tag_bind(it, "<Leave>", lambda e: c.config(cursor=""))
        self.text(24, 66, "your year of focus, so far" if self.year == date.today().year else "your year of focus", DIM, self.f_small)
        y = 96
        if not rows:
            self.text(40, y + 30, "No sessions this year yet.", DIM)
            return self.finish(y + 60)
        total = sum(x[1] for x in rows)
        by_day, by_month, by_tag = {}, {}, {}
        for start, secs, tag, *_ in rows:
            by_day[start.date()] = by_day.get(start.date(), 0) + secs
            by_month[start.month] = by_month.get(start.month, 0) + secs
            by_tag[tag] = by_tag.get(tag, 0) + secs
        days = sorted(by_day)
        run = best_run = 0
        prev = None
        for d in days:                                     # longest run of days in a row with focus
            run = run + 1 if prev and (d - prev).days == 1 else 1
            best_run, prev = max(best_run, run), d
        firsts = {}
        for start, *_ in rows:
            firsts[start.date()] = min(firsts.get(start.date(), start), start)
        mid = median(f.hour * 60 + f.minute for f in firsts.values())
        hours = {}
        for a, b, _ in st.intervals():
            if a.year == self.year:
                hours[a.hour] = hours.get(a.hour, 0) + (b - a).total_seconds()
        best_hour = max(hours, key=hours.get) if hours else None
        best_d = max(by_day, key=by_day.get)
        best_m = max(by_month, key=by_month.get)
        longest = max(rows, key=lambda x: x[1])
        # headline
        self.text(40, y + 26, "FOCUS TIME", DIM, self.f_small)
        self.text(40, y + 62, dur(total), FG, (app.ui, 30, "bold"))
        self.text(40, y + 96, f"{len(rows)} sessions  \u00b7  {len(by_day)} days studied  \u00b7  "
                              f"{dur(total / len(by_day))} a studied day", DIM, self.f_small)
        # hours per month
        bx, bw, by, bh = 40, W - 80, y + 128, 80
        top = max(by_month.values())
        slot = bw / 12
        for m in range(1, 13):
            v = by_month.get(m, 0)
            x0 = bx + (m - 1) * slot + 4
            if v:
                h = max(3, bh * v / top)
                round_rect(c, x0, by + bh - h, x0 + slot - 8, by + bh, 4,
                           fill=ACCENT if m == best_m else mix(ACCENT, PANEL, 0.45), outline="")
            self.text(x0 + (slot - 8) / 2, by + bh + 14, "JFMAMJJASOND"[m - 1], DIM, self.f_small, "center")
        y1 = by + bh + 34
        self.card(y, y1)
        y = self.tiles(y1 + 16, [
            ("BEST DAY", dur(by_day[best_d]), f"{best_d:%a %d %b}"),
            ("BEST MONTH", dur(by_month[best_m]), date(self.year, best_m, 1).strftime("%B")),
            ("LONGEST SESSION", dur(longest[1]), f"{longest[0]:%d %b}" + (f"  \u00b7  #{longest[2]}" if longest[2] else "")),
            ("LONGEST RUN", f"{best_run} day{'s' * (best_run != 1)}", "studying every day")])
        # subjects + habits
        y0 = y
        self.text(40, y + 26, "SUBJECTS", DIM, self.f_small)
        yy = y + 56
        tops = sorted(by_tag.items(), key=lambda kv: -kv[1])[:6]
        for t, v in tops:
            self.text(40, yy, ("#" + t) if t else "untagged", col(t), self.f_small)
            lx0, lx1 = 170, W - 150
            round_rect(c, lx0, yy - 4, lx1, yy + 4, 4, fill=mix(FG, PANEL, 0.9), outline="")
            round_rect(c, lx0, yy - 4, lx0 + max(8, (lx1 - lx0) * v / tops[0][1]), yy + 4, 4, fill=col(t), outline="")
            self.text(W - 40, yy, f"{dur(v)}  \u00b7  {v / total * 100:.0f}%", FG, self.f_small, "e")
            yy += 26
        yy += 8
        habits = f"usually starting around {int(mid // 60):02d}:{int(mid % 60):02d}"
        if best_hour is not None:
            habits += f"  \u00b7  most focused {best_hour:02d}:00\u2013{(best_hour + 1) % 24:02d}:00"
        self.text(40, yy, habits, DIM, self.f_small)
        self.card(y0, yy + 22)
        self.finish(yy + 34)
