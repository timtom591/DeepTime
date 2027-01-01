"""Focus time, When you focus best, Session patterns, Tags, Weekly by tag, Badges."""
import statistics
from collections import defaultdict
from datetime import timedelta
from ..config import ACCENT, ACCENT2, AMBER, BG, DIM, FG, GREEN, GRID, HEAT, PANEL, RED
from ..focus import BADGES, badge_metrics
from ..insights import first_starts, pauses_by_week, rating_by_length, weekly_rhythm, LENGTH_EDGES, LENGTH_NAMES, length_bucket, interruption_summary, finished_days, studied_denominator
from ..widgets import round_rect
from ..util import dur, split, stars, week_start, mix


class AnalysisMixin:
    """Focus time, When you focus best, Session patterns, Tags, Weekly by tag, Badges. Mixed into Stats (see base.py)."""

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
        # rolling average: 4 weeks, or 7 days (using days before the period too). The unfinished day or week
        # at the end uses the finished ones before it, so the line doesn't dip just because today isn't over.
        today = self.today
        if weekly:
            avg = []
            for i, (_, ds) in enumerate(buckets):
                lo = i - 3 if today not in ds else i - 4
                hi = i + 1 if today not in ds else i
                win = vals[max(0, lo):hi] or vals[i:i + 1]
                avg.append(sum(win) / len(win))
        else:
            avg = [sum(self.by_day.get(ds[0] - timedelta(days=j), 0)
                       for j in (range(1, 8) if ds[0] == today else range(7))) / 7 / 60 for _, ds in buckets]
        marks = [len(vals) - 1, max(range(len(vals)), key=lambda i: vals[i])] if vals else []
        self.plot(X + 52, y + 50, W - 112, 140, tip, [n for n, _ in buckets], per, order, vals, labels,
                  section_y=y, goal=goal_s / 60 if goal_s else None, avg=avg,
                  avg_name="4-week avg" if weekly else "7-day avg", marks=marks)
        period_days = [cutoff + timedelta(days=i) for i in range(days)]
        p_total = sum(self.by_day.get(d, 0) for d in period_days)
        p_days = sum(1 for d in period_days if self.by_day.get(d, 0) >= 60)
        studied_done = [self.by_day[d] for d in period_days if self.by_day.get(d, 0) >= 60 and d != today] or \
                       [self.by_day[d] for d in period_days if self.by_day.get(d, 0) >= 60]
        done = finished_days(period_days, today)
        self.text(X, y + 222, f"Total {dur(p_total)}   ·   Days studied {p_days}/"
                              f"{studied_denominator(period_days, self.by_day, today)}   ·   "
                              f"Average per studied day {dur(sum(studied_done) / len(studied_done) if studied_done else 0)}   ·   "
                              f"Average over period {dur(sum(self.by_day.get(d, 0) for d in done) / len(done))}", DIM)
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
        # where pauses come: focus minutes into the session at the first pause, and at every pause
        points = self.app.store.pause_points()
        by_sid = {x[4]: x[2] for x in ss if len(x) > 4}
        first_p = {t: [pts[0] / 60 for sid, pts in points.items() if by_sid.get(sid, "\0") == t] for t in tags}
        all_p = {t: [p / 60 for sid, pts in points.items() if by_sid.get(sid, "\0") == t for p in pts] for t in tags}
        end_at = self.app.store.end_times()                   # when sessions stop (time of day)
        ends = {t: [end_at[sid].hour + end_at[sid].minute / 60 for sid, tg in by_sid.items() if tg == t and sid in end_at]
                for t in tags}
        inf = float("inf")

        def hm_edge(m):
            return f"{int(m // 60)}h" if m >= 60 and m % 60 == 0 else (f"{int(m)}m" if m < 60 else f"{int(m // 60)}h{int(m % 60):02d}")

        def clock(h):
            return f"{int(h):02d}:{int(round(h % 1 * 60)) % 60:02d}"

        charts = [("Focus per studied day", list(range(0, 361, 30)) + [inf], daily, daily_total, hm_edge,
                   lambda m: dur(m * 60), 2, "days"),
                  ("Session length", list(range(0, 181, 10)) + [inf], lengths,
                   [x[1] / 60 for x in ss], hm_edge, lambda m: dur(m * 60), 3, "sessions"),
                  ("First pause  ·  focus before it", list(range(0, 121, 5)) + [inf], first_p,
                   [v for vs in first_p.values() for v in vs], hm_edge, lambda m: dur(m * 60), 4, "sessions"),
                  ("All pauses  ·  focus time into the session", list(range(0, 121, 5)) + [inf], all_p,
                   [v for vs in all_p.values() for v in vs], hm_edge, lambda m: dur(m * 60), 4, "pauses"),
                  ("Start time", list(range(0, 25)), starts,
                   [x[0].hour + x[0].minute / 60 for x in ss], lambda h: f"{int(h) % 24:02d}", clock, 3, "sessions"),
                  ("End time", list(range(0, 25)), ends,
                   [v for vs in ends.values() for v in vs], lambda h: f"{int(h) % 24:02d}", clock, 3, "sessions")]
        if lines:
            shown = [(t, self.col(t), [1]) for t in tags if any(lengths.get(t)) or any(daily.get(t, []))]
            self.legend(sec_y, shown)
        two = W >= self.PAIR_MIN                                      # wide window: two charts to a row
        gap, ch, row_h = 28, 80, 0
        for idx, (title, edges, by_tag, overall, fmt_edge, fmt_val, every, unit) in enumerate(charts):
            full = not two or (idx == len(charts) - 1 and idx % 2 == 0)     # a lone last chart takes the row
            r, col = divmod(idx, 2) if two else (idx, 0)
            cw_box = W if full else (W - gap) / 2
            x0 = X + (0 if full else col * (cw_box + gap))
            if two and col == 0 and idx:
                y += row_h
            n = len(edges) - 1
            order = list(by_tag)
            per = [{t: sum(1 for v in by_tag[t] if edges[i] <= v < edges[i + 1]) for t in order} for i in range(n)]
            names = [f"{fmt_edge(edges[i])}–{fmt_edge(edges[i + 1])}" if edges[i + 1] != inf else f"{fmt_edge(edges[i])}+"
                     for i in range(n)]
            self.text(x0, y, title, FG, self.f_ui)
            cx, cw = x0 + 48, cw_box - (60 if full else 52)
            if title in ("Start time", "End time"):         # one point per session
                self._dots(cx, y + 18, cw, ch, tip, names, per, order, [(i, fmt_edge(edges[i])) for i in range(0, n, every)], unit)
            else:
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
            it = self.text(x0, y + ch + 43, summary, DIM, anchor="nw", width=cw_box)            # text() scales the wrap width itself
            bb = self.c.bbox(it) or (0, 0, 0, 24)
            need = ch + 43 + (bb[3] - bb[1]) / self.k + 22          # room for however many lines it took
            row_h = need if (col == 0 or not two) else max(row_h, need)
            if not two:
                y += row_h
        return (y + row_h if two else y) + 8

    def _dots(self, x, y, w, h, tip, names, per, order, labels, unit):
        """Dot plot: every item is a point, stacked in its bin and coloured by tag. Points are as big as
        possible while the tallest column still fits."""
        c, n = self.c, len(per)
        totals = [sum(col.values()) for col in per]
        top = max(totals + [1])
        bw = w / n
        d = max(2.0, min(bw * 0.8, h / top))                     # dot spacing
        r = d * 0.42
        c.create_line(x, y + h, x + w, y + h, fill=mix(FG, PANEL, 0.75))
        for i, col in enumerate(per):
            cx, k = x + bw * (i + 0.5), 0
            for t in order:
                for _ in range(col.get(t, 0)):
                    cy = y + h - (k + 0.5) * d
                    c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=self.col(t), outline="")
                    k += 1
        for i, lab in labels:
            self.text(x + bw * (i + 0.5), y + h + 12, lab, DIM, anchor="center")

        def describe(px, _py):
            i = max(0, min(n - 1, int(px / bw)))
            parts = [f"{t or 'untagged'} {per[i][t]}" for t in order if per[i].get(t)]
            return f"{names[i]}: {totals[i]} {unit}" + (f"   ({'  ·  '.join(parts)})" if len(parts) > 1 else "")
        self.raster(x, y, w, h, [], describe, tip)

    def _ratings(self, y, inner=False):
        X, W = self.X, self.W
        tip = self._head(y, "Focus ratings", "", inner)
        ss = [x for x in self.ss if x[0] >= self.cut_dt]
        rated = [x for x in ss if x[3]]
        steps = [h / 2 for h in range(1, 11)]
        labels = [(1, "1★"), (3, "2★"), (5, "3★"), (7, "4★"), (9, "5★")]      # compact: never touch when narrow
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
        self.text(self.X, y, title, FG, self.f_subhead)
        if subtitle:
            subtitle = self.fit(subtitle, self.W, self.f_small)      # never past this chart's own width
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
        y = self._pair(y, self._ideal, lambda yy: self._ratings(yy, inner=True))
        return self._pair(y, self._pauses, self._starts)

    def _pair(self, y, first, second):
        """Two sections side by side on wide windows (one under the other when narrow). Each draws itself
        in its half by temporarily narrowing the drawing area."""
        if self.W < self.PAIR_MIN:
            return second(first(y))
        X, W = self.X, self.W
        half = (W - 28) / 2
        try:
            self.W = half
            y1 = first(y)
            self.X = X + half + 28
            y2 = second(y)
        finally:
            self.X, self.W = X, W
        return max(y1, y2)

    def _rhythm(self, y):
        """Weekday x hour heatmap: average focus in each hour of each weekday over the period."""
        X, W = self.X, self.W
        tip = self._head(y, "Weekly rhythm", "Average focus in each hour of each weekday", True)
        sums, avg = weekly_rhythm(self.iv, self.cut_dt, self.cutoff, self.days, self.today)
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
        tip = self._head(y, "Ideal session length", "Rating by length  ·  line = average  ·  shaded = best", True)
        rated = [x for x in self.ss if x[3] and x[0] >= self.cut_dt]
        if len(rated) < 3:
            self.text(X, y + 46, "Rate at least 3 sessions to find your ideal session length.", DIM, self.f_ui)
            return y + 86
        cx, cw, ch, gy, xmax = X + 52, W - 112, 110, y + 50, 180
        px = lambda m: cx + cw * min(m, xmax) / xmax
        py = lambda r: gy + ch - ch * (r - 0.5) / 4.5
        groups, best = rating_by_length(rated)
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

    def _reasons(self, y):
        """Why you pause: how often, how long and on average, for the reasons you tapped while paused."""
        X, W, c = self.X, self.W, self.c
        rows = self.app.store.pause_reason_totals(self.cutoff, self.tag_filter)
        if not rows:
            return y
        total, n_all = sum(r[2] for r in rows), sum(r[1] for r in rows)
        tip = self.section(y, "Why you pause", f"reasons you tapped while paused  \u00b7  {n_all} pause"
                                               f"{'s' * (n_all != 1)}, {dur(total)} in the selected period")
        cols = {"Phone": RED, "Food": AMBER, "Distracted": "#BF5AF2", "Stuck": ACCENT}
        top, yy = max(r[2] for r in rows), y + 56
        bx0, bx1 = X + 130, X + W - 210
        for reason, n, secs in rows:
            colour = cols.get(reason, mix(FG, PANEL, 0.45))
            self.text(X, yy, reason, FG, self.f_ui)
            round_rect(c, bx0, yy - 4, bx1, yy + 4, 4, fill=mix(FG, PANEL, 0.9), outline="")
            round_rect(c, bx0, yy - 4, bx0 + max(8, (bx1 - bx0) * secs / top), yy + 4, 4, fill=colour, outline="")
            self.text(X + W - 120, yy, dur(secs), FG, self.f_ui, anchor="e")
            self.text(X + W, yy, f"{n}\u00d7  \u00b7  avg {self._mmss(secs / n)}", DIM, anchor="e")
            hit = c.create_rectangle(X - 4, yy - 13, X + W + 4, yy + 13, fill="", outline="")
            self.hover(hit, tip, f"{reason}: {n} pause{'s' * (n != 1)}, {dur(secs)} in total "
                                 f"({secs / total * 100:.0f}% of the pause time with a reason)")
            yy += 30
        return yy + 14

    def _pauses(self, y):
        """Pauses per focused hour, week by week, with the average pause length."""
        X, W = self.X, self.W
        tip = self._head(y, "Pauses", "Pauses per hour of focus, per week  ·  timed sessions only", True)
        rows = self.app.store.pause_rows(self.cutoff, self.tag_filter)
        if not rows:
            self.text(X, y + 46, "No timed sessions in this period.", DIM, self.f_ui)
            return y + 86
        weeks, agg = pauses_by_week(rows, self.cutoff, self.today)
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
        step = max(1, -(-len(weeks) // max(2, int((W - 112) / 64))))   # as many date labels as fit
        self.bars(X + 52, y + 50, W - 112, 80, vals, tip, tips,
                  [(i, f"{w:%d %b}") for i, w in enumerate(weeks) if i % step == 0],
                  fmt_axis=lambda v: f"{v:.1f}", stacks=[[(v, AMBER)] for v in vals])
        F, P, N = sum(r[1] for r in rows), sum(r[2] for r in rows), sum(r[3] for r in rows)
        clean = sum(1 for r in rows if r[3] == 0)
        parts = [f"{N / (F / 3600):.1f} pauses per focused hour" if F else "no focus",
                 f"average pause {self._mmss(P / N)}" if N else "no pauses",
                 f"{round(100 * clean / len(rows))}% of sessions with no pause"]
        ib = interruption_summary(self.app.store.interruptions(self.cutoff, self.tag_filter))
        if ib["breaks"]:
            parts.append(f"{ib['breaks']} break{'s' * (ib['breaks'] != 1)}, avg {self._mmss(ib['break_s'] / ib['breaks'])}"
                         + (f", {ib['over']} ran over by avg {self._mmss(ib['over_s'] / ib['over'])}" if ib["over"] else ""))
        cap = self.text(X, y + 152, "   ·   ".join(parts), DIM, anchor="nw", width=W)   # below the dates
        bb = self.c.bbox(cap) or (0, 0, 0, 24)
        cap_h = (bb[3] - bb[1]) / self.k
        return y + max(202, 152 + cap_h + 24)

    def _starts(self, y):
        """When the first session of each day began, with a 7-day average."""
        X, W, c = self.X, self.W, self.c
        tip = self._head(y, "Start time", "First session of each day  ·  line = 7-day average", True)
        first = first_starts(self.ss, self.cut_dt)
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
        self.axis_labels([(cx + (i + 0.5) * bw, d.strftime("%d %b") if n <= 31 else d.strftime("%b"))
                          for i, d in enumerate(days)
                          if n <= 31 and d.weekday() == 0 or n > 31 and d.day == 1], gy + ch + 12)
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
