"""Weekly report: a Screen Time-style summary of one week (focus time and change, daily bars,
sessions, focus efficiency, best day and hours, subjects). Uses only the Store and the pure core."""
import tkinter as tk
from collections import defaultdict
from datetime import date, datetime, timedelta

from .config import BG, FG, DIM, PANEL, ACCENT, GREEN, RED
from .insights import best_window
from .util import dur, mix, week_start
from .widgets import round_rect, PillButton
from .winapi import style_window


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


class WeeklyReport(tk.Toplevel):
    """The report window. ‹ › steps through earlier weeks."""
    W = 540

    def __init__(self, app, ws=None):
        super().__init__(app)
        style_window(self)
        self.app, self.k = app, app.k
        self.ws = ws or week_start(date.today())
        self.title("Weekly report")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.f_title = (app.ui, 22, "bold")
        self.f_big = (app.ui, 30, "bold")
        self.f_head = (app.ui, 12, "bold")
        self.f_ui, self.f_small = app.f_ui, app.f_small
        self.c = tk.Canvas(self, bg=BG, highlightthickness=0, width=int(self.W * self.k))
        self.c.pack()
        foot = tk.Frame(self, bg=BG)
        foot.pack(fill="x", padx=int(24 * self.k), pady=(0, int(18 * self.k)))
        PillButton(foot, "Done", self.destroy, self.f_ui, "primary", self.k).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Left>", lambda e: self.step(-1))
        self.bind("<Right>", lambda e: self.step(1))
        self.draw()

    def step(self, d):
        nxt = self.ws + timedelta(days=7 * d)
        if nxt <= week_start(date.today()):
            self.ws = nxt
            self.draw()

    # drawing helpers (logical units, scaled once at the end)
    def text(self, x, y, s, fill=FG, font=None, anchor="w"):
        return self.c.create_text(x, y, text=s, fill=fill, font=font or self.f_ui, anchor=anchor)

    def card(self, y0, y1):
        r = round_rect(self.c, 20, y0, self.W - 20, y1, 16, fill=PANEL, outline="")
        self.c.tag_lower(r)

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
                self.text((x0 + x1) / 2, py(v) - 9, dur(v), FG if d == date.today() else DIM, self.f_small, "center")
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
        tw, th = (W - 40 - 12) / 2, 92
        for i, (label, value, sub) in enumerate(tiles):
            r, col = divmod(i, 2)
            x0, ty = 20 + col * (tw + 12), y + r * (th + 12)
            round_rect(c, x0, ty, x0 + tw, ty + th, 16, fill=PANEL, outline="")
            self.text(x0 + 20, ty + 24, label, DIM, self.f_small)
            self.text(x0 + 20, ty + 52, value, FG, (self.app.ui, 18, "bold"))
            self.text(x0 + 20, ty + 76, sub, DIM, self.f_small)
        y = y + 2 * (th + 12) + 4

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

        c.config(height=int(y * self.k))
        c.scale("all", 0, 0, self.k, self.k)
