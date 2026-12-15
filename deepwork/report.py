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
    return dict(ws=ws, we=we, days=days, per_day=per_day, total=total, prev=prev,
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
        cx, cw, ch, cy = 40, W - 80, 120, y + 120
        top = max(s["per_day"] + [1]) * 1.15
        bw = cw / 7
        avg = s["total"] / (sum(1 for d in s["days"] if d <= date.today()) or 1)
        for i, (d, v) in enumerate(zip(s["days"], s["per_day"])):
            x0 = cx + i * bw + bw * 0.22
            x1 = cx + (i + 1) * bw - bw * 0.22
            h = ch * v / top
            future = d > date.today()
            round_rect(c, x0, cy + ch - ch, x1, cy + ch, 6, fill=mix(FG, PANEL, 0.93), outline="")      # track
            if h > 1:
                col = ACCENT if d == date.today() else mix(ACCENT, PANEL, 0.25)
                round_rect(c, x0, cy + ch - h, x1, cy + ch, min(6, (x1 - x0) / 2), fill=col, outline="")
            self.text((x0 + x1) / 2, cy + ch + 16, "MTWTFSS"[i], FG if d == date.today() else DIM, self.f_small, "center")
            if v and not future:
                it = c.create_rectangle(x0, cy, x1, cy + ch, fill="", outline="")
                c.tag_bind(it, "<Enter>", lambda e, d=d, v=v: self.c.itemconfig(self.tip, text=f"{d:%A}: {dur(v)}"))
                c.tag_bind(it, "<Leave>", lambda e: self.c.itemconfig(self.tip, text=""))
        if s["total"]:
            ay = cy + ch - ch * avg / top
            c.create_line(cx, ay, cx + cw, ay, fill=GREEN, dash=(4, 3))
            self.text(W - 40, y + 96, f"daily average {dur(avg)}", GREEN, self.f_small, "e")
        self.tip = self.text(W - 40, y + 62, "", DIM, self.f_small, "e")
        y1 = cy + ch + 34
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
