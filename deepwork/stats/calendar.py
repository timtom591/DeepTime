"""Calendar: year heatmap, month grid and week timelines."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from ..insights import finished_days, studied_denominator
from .common import HEAT
from ..config import ACCENT2, BG, DIM, FG
from ..util import dur, mix, split, week_start


def last_12_months(today):
    """(first day, last day) of the twelve calendar months that end with this one."""
    following = date(today.year + today.month // 12, today.month % 12 + 1, 1)
    return following.replace(year=following.year - 1), following - timedelta(days=1)


class CalendarMixin:
    """Calendar: year heatmap, month grid and week timelines. Mixed into Stats (see base.py)."""

    def _calendar(self, y):
        X, W, c, today = self.X, self.W, self.c, self.today
        tip = self.section(y, "Calendar")
        kind = self.cal_kind
        base = self.col(self.tag_filter) if self.tag_filter else None   # filtered: shades of the tag colour
        heat = ([HEAT[0]] + [mix(HEAT[0], base, t) for t in (0.3, 0.5, 0.7, 0.9)] + [mix(base, "#FFFFFF", 0.3)]
                if base else HEAT)
        if kind == "year":
            label = str(self.year) if self.year < today.year else "Last 12 months"
            first_year = min([d.year for d in self.by_day] + [today.year])
            back, fwd = self.year > first_year, self.year < today.year
        else:
            s0, s1 = self._cal_bounds()
            label = f"{s0:%B %Y}" if kind == "month" else f"{s0:%d %b} – {s1:%d %b %Y}"
            back, fwd = True, self.cal_offset < 0
        away = self.year != today.year if kind == "year" else self.cal_offset < 0
        nav_end = self.nav(X + 96, y, label, self._cal_step, back, fwd, self._cal_now if away else None)
        px = self.seg(X + W, y, [("year", "Year"), ("month", "Month"), ("week", "Week")], kind, self._set_cal_kind)
        lx = px - 30 - len(heat) * 14                # less ▪▪▪▪▪▪ more, only if there is room
        if kind != "week" and lx - 6 - self.small_font.measure("less") / self.k > nav_end + 16:
            self.text(lx - 6, y, "less", DIM, anchor="e")
            for k, colour in enumerate(heat):
                c.create_rectangle(lx + k * 14, y - 5, lx + 10 + k * 14, y + 5, fill=colour, outline="")
            self.text(lx + len(heat) * 14 + 2, y, "more", DIM)
        return {"year": self._cal_year, "month": self._cal_month, "week": self._cal_week}[kind](y, tip, heat)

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
        jan1, dec31, name = date(yr, 1, 1), date(yr, 12, 31), str(yr)
        if yr == today.year:                         # the last 12 months, so a new year doesn't start blank
            (jan1, dec31), name = last_12_months(today), "Last 12 months"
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
                          heat[self._level(self.by_day.get(d, 0) / 60)] if d <= today else "#242426"))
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
        studied = [d for d in self.by_day if jan1 <= d <= dec31 and self.by_day[d] >= 60]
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
        begun = max(jan1, min(self.by_day, default=jan1))     # days before your first session don't count against you
        year_days = [begun + timedelta(days=i) for i in range(max(1, (min(dec31, today) - begun).days + 1))]
        span = max(1, studied_denominator(year_days, self.by_day, today))
        done = [d for d in studied if d != today] or studied        # an unfinished today doesn't drag the average
        avg = sum(self.by_day[d] for d in done) / len(done) if done else 0
        self._summary(tip,
                  f"{name}: days studied {len(studied)}/{span} ({100 * len(studied) // span}%)   ·   "
                  f"Total {dur(sum(self.by_day[d] for d in studied))}   ·   "
                  f"Average per studied day {dur(avg)}   ·   {cur} day{'s' * (cur != 1)} in a row   ·   longest run {longest}")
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
                                                fill=heat[lvl] if d <= today else "#242426",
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
        done = finished_days(days, today) if days else []
        avg = sum(self.by_day.get(x, 0) for x in done) / len(done) if done else 0
        parts = [f"Total {dur(total)}", f"Days studied {len(studied)}/{studied_denominator(days, self.by_day, today)}",
                 f"Daily average {dur(avg)}"]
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
            c.create_line(x, gy - 10, x, gy + 6 * rh + th / 2 + 2, fill="#3A3A3C")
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
                               fill="#2C2C2E" if d <= today else "#242426", outline="")
            for a, b, summary in cal.get(d, []):
                x0, x1 = max(lx, px(a, d0)), min(lx + tw, px(b, d0))
                if x1 > x0:
                    it = c.create_rectangle(x0, cy - th / 2 - 5, x1, cy - th / 2 - 2, fill=DIM, outline="")
                    self.hover(it, tip, f"{d:%a %d %b}   calendar:  {summary}   {a:%H:%M}–{b:%H:%M}")
            for a, b, lab in spans.get(d, []):
                it = c.create_rectangle(px(a, d0), cy - th / 2, max(px(a, d0) + 1.5, px(b, d0)), cy + th / 2,
                                        fill=self.col(lab), outline="")
                self.hover(it, tip, f"{d:%a %d %b}   {(lab) if lab else 'no subject'}   "
                                    f"{a:%H:%M}–{b:%H:%M}   {dur((b - a).total_seconds())}")
                self.click_edit(it, a + (b - a) / 2)
            for a, b, lab in self.app.store.manual_spans(d):
                if self.tag_filter and lab != self.tag_filter:
                    continue
                it = c.create_rectangle(px(a, d0), cy - th / 2 - 2, max(px(a, d0) + 3, px(b, d0)), cy + th / 2 + 2,
                                        fill=mix(self.col(lab), "#FFFFFF", 0.4), outline=FG)
                self.hover(it, tip, f"{d:%a %d %b}   {(lab) if lab else 'no subject'}   "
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
