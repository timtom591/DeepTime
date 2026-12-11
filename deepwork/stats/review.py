"""Review (week / month), Personal records and Recent sessions with search."""
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta
from ..config import ACCENT2, DIM, FG, GREEN
from ..editor import SearchDialog, TrashDialog
from ..util import dur, stars, week_start


class ReviewMixin:
    """Review (week / month), Personal records and Recent sessions with search. Mixed into Stats (see base.py)."""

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
