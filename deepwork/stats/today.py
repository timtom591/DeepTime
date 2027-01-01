"""All time, Overview, Today, Plan for today, Goals and Deadlines."""
import statistics
from collections import defaultdict
from datetime import datetime, timedelta
from ..config import ACCENT, ACCENT2, AMBER, DIM, FG, GREEN, GRID, PANEL, RED
from ..plan import todays_plan
from ..widgets import hatch, round_rect
from ..insights import (best_window, streaks, week_progress, interruption_summary, cumulative_curve, usual_curve,
                        pace_verdict, finished_days, so_far_on, goal_on, session_segments, segment_counts)
from ..util import (bar_color, deadline_status, decreasing_weighted_avg, dur, mix, stars, week_pace, week_start)


class TodayMixin:
    """All time, Overview, Today, Plan for today, Goals and Deadlines. Mixed into Stats (see base.py)."""

    def _alltime(self, y):
        """One line: everything so far (follows the tag filter)."""
        X, W = self.X, self.W
        total, n = sum(self.by_day.values()), len(self.ss)
        studied = sum(1 for v in self.by_day.values() if v >= 60)
        done = [v for d, v in self.by_day.items() if v >= 60 and d != self.today] or \
               [v for v in self.by_day.values() if v >= 60]        # today joins once it's the only study day
        parts = [dur(total), f"{n} session{'s' * (n != 1)}"]
        if self.by_day:
            parts += [f"since {min(self.by_day):%d %b %Y}", f"{studied} day{'s' * (studied != 1)} studied",
                      f"{dur(sum(done) / len(done) if done else 0)} per studied day"]
        self.text(X, y, "All time", FG, self.f_head)
        line = "   ·   ".join(parts)
        if self.measure(line) > W - 96:                      # narrow window: tighter wording before cutting anything
            line = "  ·  ".join(parts).replace(" per studied day", " a day")
        self.text(X + 96, y, self.fit(line, W - 96), DIM, self.f_ui)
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
        goal = self.goals.get((tag or "", "week"))
        wp = week_progress(self.by_day, today, goal)
        wk, pace, frac = wp["total"], wp["pace"], wp["frac"]
        if goal:
            lines1 = [f"of {dur(goal)} goal", "goal met ✓" if not wp["left"] else f"need {dur(wp['need_per_day'])} a day"]
        else:
            lines1 = ["no weekly goal set", ""]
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
        hist = self.app.store.goal_history(tag or "", "day")
        day_target = (lambda d: goal_on(hist, d) or 3600) if hist else (lambda d: target)   # each day's own goal
        met = lambda d: self.by_day.get(d, 0) >= day_target(d)
        rest = self._rest_days()
        cur, best, _ = streaks(self.by_day, today, day_target, rest)

        def v_streak(x0, y0, x1):
            n = 14
            sw = (x1 - x0) / n
            for i in range(n):
                dd = today - timedelta(days=n - 1 - i)
                fill = (GREEN if met(dd) else "#30363D" if dd.weekday() in rest    # a rest day: kept, not missed
                        else ("#262626" if self.by_day.get(dd, 0) > 0 else "#1C1C1C"))
                c.create_rectangle(x0 + i * sw + 1, y0 - 4, x0 + (i + 1) * sw - 1, y0 + 4, fill=fill,
                                   outline=FG if dd == today else "")
        need = day_target(today) - self.by_day.get(today, 0)
        streak_sub = (["rest day today", "your streak is safe", f"longest {best} day{'s' * (best != 1)}"]
                      if need > 0 and today.weekday() in rest else
                      [f"{dur(need)} more today", "keeps it going" if cur else "starts a streak",
                       f"longest {best} day{'s' * (best != 1)}"] if need > 0 else
                      [f"longest {best} day{'s' * (best != 1)}", f"{dur(target)}+ a day",
                       "your daily goal" if dgoal else "no daily goal set"])
        cards.append(("Streak", f"{cur} day{'s' * (cur != 1)}", streak_sub, v_streak,
                      f"Days in a row with at least {dur(target)} of focus" +
                      (" (your daily goal)" if dgoal else " (set a daily goal to use it instead)") +
                      "; squares = last 14 days"))

        pname = next((n for n, dd in self.PERIODS if dd == self.period), "selected period")
        # 3. focus efficiency: today (live), against your best day. Not a red/amber/green score: nobody
        #    focuses 100% of session time, so the yardstick is your own best day (days with 1h+ of focus).
        today = self.today
        per_day = defaultdict(lambda: [0.0, 0.0])
        for d0, fs, ps, _ in st.pause_rows(self.today.replace(year=self.today.year - 5), tag):
            per_day[d0.date()][0] += fs
            per_day[d0.date()][1] += ps
        tf, tp = per_day.get(today, (0.0, 0.0))
        if self.app.running and (tag is None or self.app.cur_tag == tag):     # the session in progress counts too
            tf, tp = tf + self.app.elapsed, tp + self.app.paused_total()
        eff = tf / (tf + tp) if tf + tp > 0 else None
        past = {d: f / (f + q) for d, (f, q) in per_day.items() if d != today and f >= 3600 and f + q > 0}
        best_d = max(past, key=past.get) if past else None
        best = past.get(best_d)
        if eff is None:
            e_sub = ["nothing timed yet today", f"best day {round(best * 100)}%" if best else "", f"{best_d:%a %d %b}" if best_d else ""]
        elif best is None:
            e_sub = ["focused today", "best day appears", "after 1h+ in a day"]
        elif eff >= best:
            e_sub = ["focused today", "\u25b2 personal best", f"was {round(best * 100)}%"]
        else:
            e_sub = ["focused today", f"best day {round(best * 100)}%", f"{best_d:%a %d %b}"]

        def v_eff(x0, y0, x1):
            if eff is None:
                return
            scale = max(best or 0, eff) or 1                 # the bar runs to your best day, not to 100%
            c.create_line(x0, y0, x1, y0, width=5 * self.k, capstyle="round", fill="#1E1E1E")
            c.create_line(x0, y0, x0 + (x1 - x0) * eff / scale + 0.01, y0, width=5 * self.k, capstyle="round",
                          fill=GREEN if best and eff >= best else ACCENT)
            if best:
                bx = x0 + (x1 - x0) * best / scale
                c.create_line(bx, y0 - 5 * self.k, bx, y0 + 5 * self.k, fill=FG, width=2)
        cards.append(("Focus efficiency", "–" if eff is None else f"{round(eff * 100)}%", e_sub, v_eff,
                      "Share of today's session time actually focused (pauses are the rest), compared with your best "
                      "day. Only days with at least an hour of timed focus count as a best day."))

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
        hours, bh, share = best_window(self.iv, self.cut_dt)
        tot = sum(hours)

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
            box = round_rect(c, x0, y0, x0 + cw, y0 + chh, 12, fill=mix(FG, PANEL, 0.91), outline="")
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
        rep = self.text(self.X + self.W, y, "Today report", ACCENT2, self.f_ui, anchor="e")
        self.clickable(rep, self._today_report)
        sess = [x for x in self.ss if x[0].date() == today]
        t_sec = self.by_day.get(today, 0)
        rated = [x[3] for x in sess if x[3]]
        week_days = [week_start(today) + timedelta(days=i) for i in range(today.weekday() + 1)]
        done_days = finished_days(week_days, today)              # today isn't over: it doesn't drag this down
        week_avg = sum(self.by_day.get(d, 0) for d in done_days) / len(done_days)
        last_same = so_far_on(self.iv, today - timedelta(days=7), datetime.now())   # last week, same time of day

        def change(prev):
            if not t_sec and not prev:
                return "–", DIM
            d = t_sec - prev
            if abs(d) < 60:
                return "→ same", DIM
            return (f"▲ {dur(d)}", GREEN) if d > 0 else (f"▼ {dur(-d)}", RED)

        tiles = [("focused", dur(t_sec), FG, self.f_big), ("sessions", str(len(sess)), FG, self.f_big),
                 ("average focus" if rated else "longest stretch",
                  stars(round(statistics.mean(rated) * 2) / 2) if rated else (dur(self._longest_stretch(today)) or "–"),
                  GREEN if rated else FG, self.f_big_stars if rated else self.f_big),
                 ("per day this week",
                  dur(week_avg), FG, self.f_big),
                 (f"vs last {today:%a} by now", *change(last_same), self.f_big)]
        tw = W / len(tiles)
        for i, (label, value, colour, font) in enumerate(tiles):
            self.text(X + i * tw, y + 54, value, colour, font)
            self.text(X + i * tw, y + 80, label[:1].upper() + label[1:], DIM)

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
        y = self._pace(ty + 50)                           # today's running total vs your usual day
        return self._today_details(y, sess)

    def _pace(self, y):
        """Running total of focus through the day: today (blue) against your usual day (grey), with the
        current time marked and a verdict. 'Usual' = average of your study days in the last 4 weeks."""
        X, W, c, today = self.X, self.W, self.c, self.today
        now = datetime.now()
        step = 5
        # usual = your last 7 study days (most recent days with any focus, looking back up to 90 days)
        days = [d for d in (today - timedelta(days=i) for i in range(1, 91)) if self.by_day.get(d, 0) > 0][:7]
        usual, n_days = usual_curve(self.iv, days, step)
        cur = cumulative_curve(self.iv, today, step, until=now)
        n = len(cur)
        idx = min(n - 1, (now.hour * 60 + now.minute) // step)
        t_now = next((v for v in reversed(cur[:idx + 1]) if v is not None), 0.0)
        self.text(X, y, "Today vs your usual day", FG, self.f_subhead)
        if usual:
            kind, diff = pace_verdict(t_now, usual[idx])
            verdict, colour = {"above": (f"▲ Above your usual by {dur(diff)} at {now:%H:%M}", GREEN),
                               "below": (f"▼ Below your usual by {dur(-diff)} at {now:%H:%M}", RED),
                               "on": (f"Right on your usual pace at {now:%H:%M}", ACCENT2)}[kind]
            self.text(X + W, y, verdict, colour, self.f_ui, anchor="e")
            sub = f"Running total of focus through the day  ·  usual = average of your last {n_days} study days"
        else:
            sub = "Running total of focus through the day  ·  your usual day appears once you have some history"
        self.text(X, y + 20, sub, DIM)
        cx, cw, ch, gy = X + 52, W - 112, 120, y + 54
        top = max([v for v in cur if v] + (usual or [0.0]) + [3600.0]) * 1.08
        px = lambda i: cx + cw * i / (n - 1)
        py = lambda v: gy + ch - ch * v / top
        peak = top / 1.08                              # round gridlines: 30m, 1h, 2h or 3h apart, at most 4
        tick = next((t for t in (1800, 3600, 7200, 10800, 14400) if peak / t <= 4), 21600)
        v = tick
        while v <= top:
            c.create_line(cx, py(v), cx + cw, py(v), fill=GRID, dash=(2, 4))
            self.text(cx - 8, py(v), f"{v // 3600}h" if v % 3600 == 0 else dur(v), DIM, anchor="e")
            v += tick
        c.create_line(cx, gy + ch, cx + cw, gy + ch, fill=mix(FG, PANEL, 0.80))
        for h in range(0, 25, 3):
            self.text(px(h * 60 // step), gy + ch + 12, f"{h:02d}", DIM, anchor="center")
        if usual:
            pts = [coord for i, v in enumerate(usual) for coord in (px(i), py(v))]
            c.create_line(*pts, fill=mix(FG, PANEL, 0.45), width=2, joinstyle="round")
        pts = [coord for i, v in enumerate(cur) if v is not None for coord in (px(i), py(v))]
        if len(pts) >= 4:
            c.create_line(*pts, fill=ACCENT, width=2.6, joinstyle="round", capstyle="round")
        nx = cx + cw * ((now.hour * 60 + now.minute) / step) / (n - 1)
        c.create_line(nx, gy - 6, nx, gy + ch, fill=mix(ACCENT2, PANEL, 0.35), dash=(3, 3))
        for v, col in ((usual[idx] if usual else None, mix(FG, PANEL, 0.25)), (t_now, ACCENT)):
            if v is not None:
                c.create_oval(nx - 4, py(v) - 4, nx + 4, py(v) + 4, fill=col, outline=PANEL, width=2)
        lx = X
        for name, col in (("Today", ACCENT), ("Usual day", mix(FG, PANEL, 0.45))):
            c.create_oval(lx, gy + ch + 32, lx + 8, gy + ch + 40, fill=col, outline="")
            self.text(lx + 14, gy + ch + 36, name, DIM)
            lx += self.measure(name) + 40

        def describe(px_, _py):
            i = max(0, min(n - 1, round(px_ / cw * (n - 1))))
            m = i * step
            parts = [f"{m // 60:02d}:{m % 60:02d}"]
            if cur[i] is not None:
                parts.append(f"today {dur(cur[i])}")
            if usual:
                parts.append(f"usual {dur(usual[i])}")
            return "   ·   ".join(parts)
        self.raster(cx, gy, cw, ch, [], describe, self.tip_today)
        return gy + ch + 62

    def _today_details(self, y, sess):
        """Today in more detail: a few numbers, time per tag, and every session with its note."""
        if not sess and not self.app.running:                  # nothing yet: one friendly line, no empty placeholders
            self.text(self.X, y + 4, "No sessions yet today  ·  press Start, Space or Insert to begin", DIM, self.f_ui)
            return y + 44
        X, W, c, today = self.X, self.W, self.c, self.today
        st, tag = self.app.store, self.tag_filter
        rows = [r for r in st.recent(300, tag) if datetime.fromisoformat(r[1]).date() == today]
        rows.sort(key=lambda r: r[1])                # the day in order
        f_s, p_s = st.focus_paused(today, tag)
        prow = st.pause_rows(today, tag)
        firsts = [x[0] for x in sess]
        stats_row = [("longest", dur(max(x[1] for x in sess)) if sess else "–"),
                     ("first start", f"{min(firsts):%H:%M}" if firsts else "–"),
                     ("focus efficiency", f"{round(100 * f_s / (f_s + p_s))}%" if f_s + p_s else "–"),
                     ("pauses  ·  breaks", self._pause_break_text(st, today, tag) if prow else "–")]
        cw = W / len(stats_row)
        for k, (label, value) in enumerate(stats_row):
            self.text(X + k * cw, y, value, FG, self.f_ui)
            self.text(X + k * cw, y + 18, label[:1].upper() + label[1:], DIM)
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
        lx = X                                          # what the colours on each session's timeline mean
        for name, col in (("focus (tag colour)", None), ("pause", "pause"), ("break", "break")):
            if col is None:
                self.c.create_rectangle(lx, y + 20, lx + 10, y + 26, fill=ACCENT, outline="")
            else:
                self.c.create_rectangle(lx, y + 20, lx + 10, y + 26, fill=mix(FG, PANEL, 0.9), outline="")
                hatch(self.c, lx, y + 20, lx + 10, y + 26, GREEN if col == "break" else mix(FG, PANEL, 0.45),
                      gap=3 * self.k, width=max(1, self.k))
            self.text(lx + 15, y + 23, name, DIM)
            lx += self.measure(name) + 34
        y += 44
        app = self.app
        if app.running and (tag is None or app.cur_tag == tag):
            it = self.text(X, y, f"now   {app.start_dt:%H:%M}–", ACCENT2, self.f_ui)
            self.text(X + 185, y, dur(app.elapsed), ACCENT2, self.f_ui)
            self.text(X + 262, y, self.fit("#" + app.cur_tag, 120) if app.cur_tag else "untagged",
                      self.col(app.cur_tag), self.f_ui)
            self.text(X + 392, y, "paused" if app.paused else "running", DIM, self.f_ui)
            try:
                live_note = app.plan.value()
            except Exception:
                live_note = ""
            if live_note:
                self.text(X + 16, y + 19, "“" + self.fit(live_note, W - 30, self.f_note) + "”", DIM, self.f_note)
                y += 19
            y = self._session_bar(y + 24, app.live_segments(), tag=app.cur_tag) + 11
        if not rows and not app.running:
            self.text(X, y, "No sessions yet today. Press start, Space or Insert to begin.", DIM, self.f_ui)
            y += 26
        for sid, st_, en, secs, label, rating, pauses, note, manual in rows:
            a, b = datetime.fromisoformat(st_), datetime.fromisoformat(en)
            it = self.text(X, y, f"{a:%H:%M}–{b:%H:%M}", DIM, self.f_ui)
            self.clickable(it, lambda i=sid: self._edit_session(i))
            self.text(X + 185, y, dur(secs), FG, self.f_ui)
            it = self.text(X + 262, y, self.fit("#" + label, 120) if label else "+ add tag",
                           self.col(label) if label else DIM, self.f_ui)
            self.clickable(it, lambda i=sid, l=label: self._retag_menu(i, l))
            segs = [] if manual else session_segments(self.app.store.session_events(sid))
            n_p, _, n_b, _, _ = segment_counts(segs)
            extra = ("added by hand" if manual else "  ·  ".join(x for x in (
                f"{n_p} pause{'s' * (n_p != 1)}" if n_p else "", f"{n_b} break{'s' * (n_b != 1)}" if n_b else "") if x)
                or "no pauses")
            self.text(X + 392, y, extra, DIM, self.f_ui)
            self.text(X + W, y, stars(rating) if rating else "unrated", GREEN if rating else DIM, self.f_ui, anchor="e")
            if note:
                self.text(X + 16, y + 19, "“" + self.fit(note, W - 30, self.f_note) + "”", DIM, self.f_note)
                y += 19
            y = self._session_bar(y + 24, segs or [("focus", 0.0, float(secs))], None if manual else sid, label) + 11
        return y + 30

    def _today_report(self):
        from ..report import TodayReport
        TodayReport(self.app)

    def _longest_stretch(self, day):
        """The longest stretch of focus today without a pause (seconds)."""
        spans = [(b - a).total_seconds() for a, b, _ in self.iv if a.date() == day]
        return max(spans, default=0)

    def _session_bar(self, y, segs, sid=None, tag=None):
        """One session from 0 to its full length: focus in the tag's colour, pauses as grey stripes, breaks
        as green stripes (sleep is left as empty track), with hover details."""
        if not segs:
            return y
        X, W, c = self.X, self.W, self.c
        total = max(b for _, _, b in segs) or 1
        w = W - 64
        round_rect(c, X, y - 3, X + w, y + 3, 3, fill=mix(FG, PANEL, 0.9), outline="")
        for kind, a, b in segs:
            x0, x1 = X + w * a / total, max(X + w * b / total, X + w * a / total + 1.5)
            if kind == "focus":
                c.create_rectangle(x0, y - 3, x1, y + 3, fill=self.col(tag), outline="")
            elif kind in ("pause", "break"):
                hatch(c, x0, y - 3, x1, y + 3, GREEN if kind == "break" else mix(FG, PANEL, 0.45),
                      gap=4 * self.k, width=max(1, 1.2 * self.k))
        self.text(X + W, y, dur(total), DIM, anchor="e")

        def clock(s):
            return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}"

        def describe(px, _py):
            at = px / w * total
            for kind, a, b in segs:
                if a <= at <= b and kind != "sleep":
                    return f"{kind}  {dur(b - a)}   ·   {clock(a)} to {clock(b)} into the session"
            return ""
        item = self.raster(X, y - 7, w, 14, [], describe, self.tip_today)
        if sid is not None:                              # click: this session in detail
            from ..editor import SessionDetails
            self.clickable(item, lambda: SessionDetails(self, self.app, sid))
            self.c.tag_bind(item, "<Leave>", lambda e: (self._bubble(None), self.c.config(cursor="")), add="+")
        return y + 8

    def _pause_break_text(self, st, since, tag):
        s = interruption_summary(st.interruptions(since, tag))
        if not s["pauses"] and not s["breaks"]:
            return "none"
        return f"{s['pauses']} pause{'s' * (s['pauses'] != 1)}  ·  {s['breaks']} break{'s' * (s['breaks'] != 1)}"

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

    def _goals(self, y):
        X, W, today = self.X, self.W, self.today
        ws, g, rows = week_start(today), self.goals, []

        def week_done(tag):
            days = [ws + timedelta(days=i) for i in range(7)]
            return sum(self.tag_day.get((tag, d), 0) for d in days) if tag else sum(self.day_all.get(d, 0) for d in days)

        if ("", "day") in g:
            rows.append(("Today", FG, self.day_all.get(today, 0), g[("", "day")], "day", 0))
        if ("", "week") in g:
            rows.append(("This week", FG, week_done(None), g[("", "week")], "week", self.day_all.get(today, 0)))
        for (tag, period), target in sorted(g.items()):
            if tag and period == "week":
                rows.append(("#" + tag + " this week", self.col(tag), week_done(tag), target, "week",
                             self.tag_day.get((tag, today), 0)))
        self.section(y, "Goals")
        edit = self.text(X + W, y, "edit goals" if rows else "set goals", ACCENT2 if not rows else DIM,
                         self.f_ui, anchor="e")
        self.clickable(edit, self._edit_goals)
        if not rows:
            self.text(X, y + 26, "No goals yet. Set daily, weekly, per-tag or deadline targets.", DIM, self.f_ui)
            return y + 70
        gy, pw = y + 34, max(160, min(520, W - 440))
        for label, lcol, done, target, kind, today_s in rows:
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
                    proj, per_day, left = week_pace(done, target, today.weekday(), today_s)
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
