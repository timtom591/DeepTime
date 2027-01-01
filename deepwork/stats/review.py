"""Review (week / month), Personal records and Recent sessions with search."""
import statistics
from datetime import date, datetime, timedelta
from ..config import DIM, FG, GREEN, PANEL, GRID, RED
from ..editor import TrashDialog
from ..insights import goal_on, personal_records, streaks, finished_days, studied_denominator, session_segments, segment_counts
from ..widgets import round_rect, HintEntry
from ..util import dur, stars, week_start, mix, fmt_mark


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
                return {0: "This week", -1: "Last week"}.get(k) or f"w/c {s0:%d %b}"
            return {0: "This month", -1: "Last month"}.get(k) or f"{s0:%B}"

        (a0, a1), (b0, b1) = bounds(off), bounds(off - 1)
        a_end = min(a1, today)
        na, nb = (a_end - a0).days + 1, (b1 - b0).days + 1
        partial = a1 > today

        # title line: Review  ‹ period ›  (back to now)              week  month
        self.text(X, y, "Review", FG, self.f_head)
        label = span(a0, a1) + ("  (so far)" if partial else "")
        self.nav(X + 84, y, label, self._review_step, True, off < 0, self._review_now if off < 0 else None)
        self.seg(X + W, y, [("week", "Week"), ("month", "Month")], kind, self._review_kind)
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
        c1, c2, c3 = max(200, W * 0.42), max(330, W * 0.62), max(460, W * 0.82)   # across the whole card
        for cx, lab in ((c1, col_name(a0, off)), (c2, col_name(b0, off - 1)), (c3, "Change")):
            self.text(X + cx, ry, lab, DIM)
        ry += 24
        for name, key, f, kd in (("Focus time", "time", dur, "rate"), ("Sessions", "n", str, "rate"),
                                 ("Average session", "avg", dur, "pct"),
                                 ("Average focus", "focus", lambda v: f"{v:.1f}", "abs")):
            va, vb = a[key], b[key]
            self.text(X, ry, name, FG, self.f_ui)
            self.text(X + c1, ry, "–" if va is None else f(va), FG, self.f_ui)
            self.text(X + c2, ry, "–" if vb is None else f(vb), DIM, self.f_ui)
            self.delta(X + c3, ry, va, vb, kd == "abs")   # change between the two numbers shown
            ry += 24
        if self.tag_filter is None:
            cur = {t: sum(self.tag_day.get((t, d), 0) for d in a["days"]) for t in self.tag_list}
            prev = {t: sum(self.tag_day.get((t, d), 0) for d in b["days"]) for t in self.tag_list}
            shown = sorted((t for t in self.tag_list if cur[t] or prev[t]), key=lambda t: -(cur[t] + prev[t]))[:6]
            if shown:
                ry += 8
                for t in shown:
                    self.text(X, ry, self.fit("#" + t, 190), self.col(t), self.f_ui)
                    self.text(X + c1, ry, dur(cur[t]), FG, self.f_ui)
                    self.text(X + c2, ry, dur(prev[t]), DIM, self.f_ui)
                    self.delta(X + c3, ry, cur[t], prev[t])
                    ry += 24
        studied = [d for d in a["days"] if self.by_day.get(d, 0) >= 60]
        # an unfinished today neither counts as a missed day nor drags the average down
        possible = studied_denominator(a["days"], self.by_day, today)
        done = finished_days(a["days"], today)
        avg = sum(self.by_day.get(d, 0) for d in done) / len(done) if done else 0
        summary = [f"Days studied {len(studied)}/{possible}",
                   f"Daily average {dur(avg)}" + ("  (finished days)" if partial else "")]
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
            rec = store.search_sessions(self.search, 100, self.tag_filter)
            self.section(y, "Recent sessions", f"{len(rec)}{'+' * (len(rec) == 100)} with “{self.fit(self.search, 200)}” "
                                               "in the note, tag or topic")
        else:
            self.section(y, "Recent sessions", "Click the time to edit or delete a session, or the tag to change it")
            rec = store.recent(self.n_recent, self.tag_filter)
        n_trash = len(store.trashed())
        buttons = []
        if n_trash:
            buttons.append((f"Trash ({n_trash})", lambda: TrashDialog(self, self.app, self._changed)))
        if not self.search:
            nxt = {5: 25, 25: 100, 100: 5}.get(self.n_recent, 5)
            buttons.append(("Show fewer" if nxt == 5 else "Show more", self._toggle_recent))
        bx = X + W
        for label, fn in reversed(buttons):                     # right-aligned pill buttons on the title row
            bx -= self.measure(label) + 24
            self.pill_button(bx, y + 2, label, fn)
            bx -= 8
        self._search_field(bx, y + 2)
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
            self.text(X + 185, ry, dur(secs), FG, self.f_ui)
            it = self.text(X + 262, ry, self.fit("#" + label, 120) if label else "+ add tag",
                           self.col(label) if label else DIM, self.f_ui)
            self.clickable(it, lambda i=sid, l=label: self._retag_menu(i, l))
            if manual:
                extra = "added by hand"
            else:                                         # pauses and breaks, as on Today's sessions
                n_p, _, n_b, _, _ = segment_counts(session_segments(self.app.store.session_events(sid)))
                n_p = n_p or pauses                       # edited sessions keep only the stored count
                extra = "  \u00b7  ".join(x for x in (f"{n_p} pause{'s' * (n_p != 1)}" if n_p else "",
                                                      f"{n_b} break{'s' * (n_b != 1)}" if n_b else "") if x) or "no pauses"
            self.text(X + 392, ry, extra, DIM, self.f_ui)
            self.text(X + W, ry, stars(rating) if rating else "unrated", GREEN if rating else DIM,
                      self.f_ui, anchor="e")
            if note:
                self.text(X + 16, ry + 19, "“" + (note if len(note) <= 95 else note[:94] + "…") + "”", DIM, self.f_note)
                ry += 19
            ry += 27
        return ry + 34

    def _streak_runs(self, target):
        """(current, longest, last day of the longest) streak of days with at least target seconds."""
        return streaks(self.by_day, self.today, target, self._rest_days())

    def _subjects(self, y):
        """All time by subject: every tag's total since you started, with sessions and share. Click a row to
        filter Stats to that subject."""
        X, W, c = self.X, self.W, self.c
        totals, counts, first, last = {}, {}, {}, {}
        for x in self.all_ss:
            t = x[2]
            totals[t] = totals.get(t, 0) + x[1]
            counts[t] = counts.get(t, 0) + 1
            d = x[0].date()
            first[t], last[t] = min(first.get(t, d), d), max(last.get(t, d), d)
        grand = sum(totals.values())
        if not grand:
            return y
        since = min(first.values())
        tip = self.section(y, "All time by subject",
                          f"since {since:%d %b %Y}  \u00b7  {dur(grand)} in {sum(counts.values())} sessions  \u00b7  "
                          "click a subject to see only it")
        rows = sorted(totals, key=lambda t: (t is None, -totals[t]))
        top = max(totals.values())
        yy = y + 56
        bx0, bx1 = X + 190, X + W - 250
        for t in rows:
            colour = self.col(t)
            c.create_oval(X, yy - 5, X + 10, yy + 5, fill=colour, outline="")
            name = self.text(X + 18, yy, self.fit(("#" + t) if t else "untagged", 160), FG if t else DIM, self.f_ui)
            round_rect(c, bx0, yy - 4, bx1, yy + 4, 4, fill=mix(FG, PANEL, 0.9), outline="")
            round_rect(c, bx0, yy - 4, bx0 + max(8, (bx1 - bx0) * totals[t] / top), yy + 4, 4, fill=colour, outline="")
            self.text(X + W - 150, yy, dur(totals[t]), FG, self.f_ui, anchor="e")
            self.text(X + W - 62, yy, f"{counts[t]} session{'s' * (counts[t] != 1)}", DIM, anchor="e")
            self.text(X + W, yy, f"{totals[t] / grand * 100:.0f}%", DIM, anchor="e")
            hit = c.create_rectangle(X - 4, yy - 13, X + W + 4, yy + 13, fill="", outline="")
            self.hover(hit, tip, f"{('#' + t) if t else 'untagged'}:  {dur(totals[t])}  \u00b7  average session "
                                 f"{dur(totals[t] / counts[t])}  \u00b7  first {first[t]:%d %b}, last {last[t]:%d %b}")
            if t:
                for it in (hit, name):
                    self.c.tag_bind(it, "<Button-1>", lambda e, t=t: self._set_tag(t))
                self.c.tag_bind(hit, "<Enter>", lambda e: self.c.config(cursor="hand2"), add="+")
                self.c.tag_bind(hit, "<Leave>", lambda e: self.c.config(cursor=""), add="+")
            yy += 30
        return yy + 18

    def _papers(self, y):
        """Past papers: every session with a mark. A trend per subject, how each subject is doing, and the latest
        papers with how long they took."""
        from ..editor import SessionDetails
        X, W, c = self.X, self.W, self.c
        rows = self.app.store.papers(self.tag_filter)
        if not rows:
            return y
        tip = self.section(y, "Past papers", f"{len(rows)} marked  \u00b7  click one to open it")
        gx, gy, gw, gh, n = X + 44, y + 54, W - 50, 110, len(rows)
        lo = max(0, min(50, int((min(r[5] for r in rows) - 10) // 10) * 10))       # start just below your lowest mark
        px, py = (lambda i: gx + gw * (i + 0.5) / n), (lambda v: gy + gh * (100 - v) / (100 - lo))
        for v, colour in [(v, GRID) for v in sorted({lo, 50, 100})] + [(70, mix(GREEN, PANEL, 0.45))]:
            c.create_line(gx, py(v), gx + gw, py(v), fill=colour, dash=(4, 4) if v == 70 else ())
            self.text(gx - 8, py(v), f"{v}%", GREEN if v == 70 else DIM, anchor="e")
        lines = {}
        for i, r in enumerate(rows):
            lines.setdefault(r[3], []).append((px(i), py(r[5])))
        for t, pts in lines.items():
            if len(pts) > 1:
                c.create_line(*[v for p in pts for v in p], fill=self.col(t), width=1.6 * self.k)
        days, last = [], None
        for i, (sid, start, secs, t, note, pct) in enumerate(rows):
            dot = c.create_oval(px(i) - 5, py(pct) - 5, px(i) + 5, py(pct) + 5, fill=self.col(t), outline=PANEL, width=2)
            self.hover(dot, tip, f"{start:%a %d %b}   {('#' + t) if t else 'untagged'}   {fmt_mark(pct)}   in {dur(secs)}"
                                 + (f"   \u201c{note}\u201d" if note else ""))
            self.clickable(dot, lambda s=sid: SessionDetails(self, self.app, s))
            if start.date() != last:
                days.append((px(i), f"{start:%d %b}"))
                last = start.date()
        self.axis_labels(days, gy + gh + 14)
        # how each subject is doing
        yy = gy + gh + 46
        cols = [(X + W - 330, "Latest"), (X + W - 220, "Average"), (X + W - 110, "Best"), (X + W, "Papers")]
        for x, name in cols:
            self.text(x, yy, name, DIM, anchor="e")
        for t in sorted(lines, key=lambda t: (t is None, -len(lines[t]))):
            marks = [r[5] for r in rows if r[3] == t]
            yy += 28
            c.create_oval(X, yy - 5, X + 10, yy + 5, fill=self.col(t), outline="")
            self.text(X + 18, yy, self.fit(("#" + t) if t else "untagged", W - 430), FG if t else DIM, self.f_ui)
            up = len(marks) > 1 and marks[-1] - marks[-2]
            for (x, _), txt, colour in zip(cols, (("\u25b2 " if up > 0 else "\u25bc " if up < 0 else "") + fmt_mark(marks[-1]),
                                                  fmt_mark(round(sum(marks) / len(marks), 1)), fmt_mark(max(marks)), str(len(marks))),
                                           (GREEN if up > 0 else RED if up < 0 else FG, FG, FG, DIM)):
                self.text(x, yy, txt, colour, self.f_ui, anchor="e")
        yy += 40
        for sid, start, secs, t, note, pct in rows[::-1][:6]:
            self.text(X, yy, f"{start:%a %d %b}", DIM)
            c.create_oval(X + 84, yy - 5, X + 94, yy + 5, fill=self.col(t), outline="")
            it = self.text(X + 104, yy, self.fit(note or "no note", W - 250), FG if note else DIM, self.f_ui)
            self.clickable(it, lambda s=sid: SessionDetails(self, self.app, s))
            self.text(X + W - 70, yy, dur(secs), DIM, anchor="e")
            self.text(X + W, yy, fmt_mark(pct), GREEN if pct >= 70 else FG, self.f_ui, anchor="e")
            yy += 26
        return yy + 10

    def _tag_quality(self, y):
        """Focus quality by subject: how focused each tag's sessions are, how often you pause, how long they run."""
        X, W, c = self.X, self.W, self.c
        q = {t: v for t, v in self.app.store.tag_quality().items() if v[0] > 0}
        if self.tag_filter:
            q = {t: v for t, v in q.items() if t == self.tag_filter}
        if not q:
            return y
        tip = self.section(y, "Focus quality by subject", "all time  \u00b7  timed sessions only")
        cols = [(X + W - 400, "Focus efficiency"), (X + W - 200, "Pauses per hour"), (X + W, "Average session")]
        hy = y + 52
        for x, name in cols:                                  # right-aligned to the card, like the card above
            self.text(x, hy, name, DIM, anchor="e")
        yy = hy + 30
        rows = sorted(q.items(), key=lambda kv: (kv[0] is None, -(kv[1][0] / max(1, kv[1][0] + kv[1][1]))))
        for t, (f, p, n, cnt) in rows:
            eff = f / (f + p) * 100 if f + p else 0
            pph = n / (f / 3600) if f else 0
            c.create_oval(X, yy - 5, X + 10, yy + 5, fill=self.col(t), outline="")
            self.text(X + 18, yy, self.fit(("#" + t) if t else "untagged", 170), FG if t else DIM, self.f_ui)
            self.text(cols[0][0], yy, f"{eff:.0f}%", GREEN if eff >= 75 else FG, self.f_ui, anchor="e")
            self.text(cols[1][0], yy, f"{pph:.1f}", FG, self.f_ui, anchor="e")
            self.text(cols[2][0], yy, dur(f / cnt) if cnt else "\u2013", FG, self.f_ui, anchor="e")
            hit = c.create_rectangle(X - 4, yy - 13, X + W + 4, yy + 13, fill="", outline="")
            self.hover(hit, tip, f"{('#' + t) if t else 'untagged'}:  {dur(f)} focused, {dur(p)} paused, "
                                 f"{n} pauses in {cnt} sessions")
            yy += 30
        return yy + 14

    def _notes(self, y):
        """Notes: what you wrote after each session, newest first, grouped by day. Click one to open it."""
        X, W, c = self.X, self.W, self.c
        rows = [x for x in reversed(self.app.store.sessions()) if x[6] and str(x[6]).strip()
                and (not self.tag_filter or x[2] == self.tag_filter)][:40]
        if not rows:
            return y
        self.section(y, "Notes", "what you wrote after each session  \u00b7  click one to open it")
        yy, last_day = y + 52, None
        from ..editor import SessionDetails
        for start, secs, tag, _rating, sid, _p, note in rows:
            if start.date() != last_day:
                last_day = start.date()
                when = ("Today" if last_day == self.today else
                        "Yesterday" if last_day == self.today - timedelta(days=1) else f"{last_day:%A %d %B}")
                self.text(X, yy, when, DIM, self.f_small)
                yy += 24
            self.text(X, yy, f"{start:%H:%M}", DIM, self.f_ui)
            c.create_oval(X + 62, yy - 5, X + 72, yy + 5, fill=self.col(tag), outline="")
            it = self.text(X + 82, yy, self.fit("\u201c" + str(note).strip() + "\u201d", W - 200), FG, self.f_ui)
            self.text(X + W, yy, dur(secs), DIM, anchor="e")
            self.clickable(it, lambda s=sid: SessionDetails(self, self.app, s))
            yy += 26
        return yy + 14

    def _records(self, y):
        """Personal bests, all time (follow the tag filter)."""
        X, W = self.X, self.W
        self.section(y, "Personal records", "All time" + (f"  ·  #{self.tag_filter}" if self.tag_filter else ""))
        ss, bd = self.ss, {d: v for d, v in self.by_day.items() if v > 0}
        if not ss or not bd:
            self.text(X, y + 48, "No sessions yet.", DIM, self.f_ui)
            return y + 90
        r = personal_records(ss, bd)
        L, C = r["longest"], r["longest_clean"]
        recs = [("Longest session", dur(L[1]), f"{L[0]:%d %b %Y}")]
        if C:
            recs.append(("No-pause stretch", dur(C[1]), f"{C[0]:%d %b %Y}"))
        (d, v), (w, wv), (m, mv), (dc, n) = r["best_day"], r["best_week"], r["best_month"], r["most_sessions"]
        recs += [("Best day", dur(v), f"{d:%a %d %b %Y}"), ("Best week", dur(wv), f"w/c {w:%d %b %Y}"),
                 ("Best month", dur(mv), f"{m:%B %Y}"), ("Most sessions in a day", str(n), f"{dc:%a %d %b %Y}")]
        target = self.goals.get((self.tag_filter or "", "day")) or 3600
        hist = self.app.store.goal_history(self.tag_filter or "", "day")
        _, best, end = self._streak_runs((lambda d: goal_on(hist, d) or 3600) if hist else target)
        recs.append(("Longest streak", f"{best} day{'s' * (best != 1)}",
                     f"to {end:%d %b %Y}" if end else "–"))
        E = r["earliest"]
        recs.append(("Earliest start", f"{E[0]:%H:%M}", f"{E[0]:%d %b %Y}"))
        per_row = 4 if W >= 620 else 2                        # compact tiles: label, value, when
        gap, th = 10, 74
        tw = (W - gap * (per_row - 1)) / per_row
        for i, (lab, val, when) in enumerate(recs):
            r, k = divmod(i, per_row)
            x0, y0 = X + k * (tw + gap), y + 46 + r * (th + gap)
            round_rect(self.c, x0, y0, x0 + tw, y0 + th, 12, fill=mix(FG, PANEL, 0.93), outline="")
            self.text(x0 + 12, y0 + 16, self.fit(lab, tw - 24, self.f_small), DIM)
            self.text(x0 + 12, y0 + 40, val, FG, self.f_head)
            self.text(x0 + 12, y0 + 61, self.fit(when, tw - 24, self.f_small), DIM)
        rows = (len(recs) + per_row - 1) // per_row
        return y + 46 + rows * (th + gap) + 10

    def _search_field(self, right, y):
        """The search field on the Recent sessions row, its right edge at `right`: filters as you type. One entry,
        kept across redraws, so typing is never interrupted."""
        c, fill = self.c, mix(FG, PANEL, 0.9)
        if getattr(self, "_find", None) is None:
            self._find, self._find_job = HintEntry(c, self.f_small, "Search notes, tags, topics", width=23, bg=fill), None
            f = self._find
            f.config(highlightthickness=0)
            f.bindtags(tuple(t for t in f.bindtags() if t != str(self)))   # typing keys must not step the calendar
            f.bind("<KeyRelease>", self._search_typed)
            f.bind("<Return>", lambda e: self._search_now())
            f.bind("<Escape>", lambda e: self._clear_search())
            f.bind("<MouseWheel>", lambda e: self.event_generate("<MouseWheel>", delta=e.delta))
            f.set_value(self.search)
        w = self._find.winfo_reqwidth() / self.k + 38
        round_rect(c, right - w, y - 13, right, y + 13, 13, fill=fill, outline="")
        c.create_window(right - w + 14, y, window=self._find, anchor="w")
        if self.search:
            x = self.text(right - 14, y, "\u2715", DIM, anchor="center")
            self.clickable(x, self._clear_search)

    def _search_typed(self, _e=None):
        if self._find_job:
            self.after_cancel(self._find_job)
        self._find_job = self.after(220, self._search_now)            # once you pause, not on every letter

    def _search_now(self):
        if self._find_job:
            self.after_cancel(self._find_job)
        self._find_job = None
        if self._find.value() != self.search:
            self._set_search(self._find.value())

    def _clear_search(self):
        self._find.delete(0, "end")
        self._set_search("")
        self._find.focus_set()

    def _focus_search(self):
        """Ctrl+F from anywhere in Stats."""
        self._jump_to("recent")
        if getattr(self, "_find", None) is not None:
            self._find.focus_set()
            self._find.select_range(0, "end")

    def _set_search(self, text):
        """Show only sessions whose note or tag has this text ("" for all), without moving the page."""
        self.search = text
        f = getattr(self, "_find", None)
        if f is not None and f.value() != text:
            f.set_value(text)
        at = self.c.canvasy(0)
        self.draw()
        height = float(str(self.c.cget("scrollregion")).split()[3])
        self.c.yview_moveto(max(0.0, at / height))

    def _toggle_recent(self):
        self.n_recent = {5: 25, 25: 100, 100: 5}.get(self.n_recent, 5)
        self.draw()
