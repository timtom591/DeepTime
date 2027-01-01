"""Stats > Revision: what to revise next, your topics in red, amber and green, and papers still to do."""
from ..config import BG, DIM, FG, GREEN, PANEL
from ..editor import SessionDetails
from ..revise import COLOUR, ListsPage, ago, last_seen, load_topics, match_papers, rag, revise_next
from ..util import dur, fmt_mark, mix
from ..widgets import round_rect


class RevisionMixin:
    """The Revision page. Mixed into Stats (see base.py)."""

    def _edit_lists(self, tag=None):
        ListsPage(self, self.app, on_saved=self._changed, tag=tag or self.tag_filter)

    def _nextup(self, y):
        """Revise next: the weakest topics you left alone the longest. Click one to set the timer up for it."""
        X, W, c = self.X, self.W, self.c
        topics = load_topics(self.app.store, self.tag_filter)
        label = "Edit topics & papers" if topics else "Add topics & papers"
        self.section(y, "Revise next", "weakest, longest ago and nearest deadline first  \u00b7  click one to set up the timer" if topics else
                     "List each subject's topics, rate them as you go, and this tells you what to do next")
        self.pill_button(X + W - self.measure(label) - 24, y + 2, label, self._edit_lists)
        yy = y + 54
        due = {t: d[1] for t, d in self.app.store.deadlines().items()}
        for t in revise_next(topics, self.today, 6, due):
            c.create_oval(X, yy - 6, X + 12, yy + 6, fill=rag(t.rating), outline="")
            name = self.text(X + 22, yy, self.fit(t.name, W - 330), FG, self.f_ui)
            self.clickable(name, lambda t=t: self._study(t))
            self.text(X + W - 185, yy, self.fit("#" + t.tag, 90) + (f"  \u00b7  {(due[t.tag] - self.today).days}d" if t.tag in due else ""),
                      self.col(t.tag), anchor="e")
            self.text(X + W - 75, yy, ago(last_seen(t), self.today), DIM, anchor="e")
            self.text(X + W, yy, dur(t.secs) if t.secs >= 60 else "\u2013", DIM, anchor="e")
            yy += 30
        return yy

    def _study(self, t):
        """Bring the timer forward, ready for this topic."""
        app = self.app
        if app.running:
            app.notice("Stop this session first, then pick a topic", 6)
        else:
            app._choose_tag(t.tag)
            app._set_topic(t.id)
            app.notice(f"Ready: {t.name}", 8)
        app.deiconify()
        app.lift()

    def _topics(self, y):
        """Every topic by subject. Click a dot to change its rating."""
        X, W, c = self.X, self.W, self.c
        topics = load_topics(self.app.store, self.tag_filter)
        if not topics:
            return y
        self.section(y, "Topics", "click a dot: red, amber, green")
        yy, two = y + 56, W >= 600
        half = (W - 30) / 2 if two else W
        for tag in dict.fromkeys(t.tag for t in topics):
            mine = [t for t in topics if t.tag == tag]
            count = {r: sum(t.rating == r for t in mine) for r in (1, 2, 3, None)}
            self.text(X, yy, self.fit("#" + tag, 180), self.col(tag), self.f_ui)
            x0, x1, x = X + 200, X + W, X + 200
            round_rect(c, x0, yy - 4, x1, yy + 4, 4, fill=mix(FG, PANEL, 0.88), outline="")
            for r in (3, 2, 1):                             # green first, so progress grows from the left
                w = (x1 - x0) * count[r] / len(mine)
                if w:
                    c.create_rectangle(x, yy - 4, x + w, yy + 4, fill=COLOUR[r], outline="")
                    x += w
            yy += 22
            self.text(X, yy, "  \u00b7  ".join(f"{count[r]} {n}" for r, n in ((3, "green"), (2, "amber"), (1, "red"), (None, "not rated"))
                                            if count[r]), DIM)
            yy += 26
            rows = -(-len(mine) // 2) if two else len(mine)
            for i, t in enumerate(mine):
                cx, cy = X + (half + 30) * (i // rows), yy + 27 * (i % rows)
                c.create_oval(cx, cy - 6, cx + 12, cy + 6, fill=rag(t.rating), outline="")
                hit = c.create_rectangle(cx - 6, cy - 12, cx + 18, cy + 12, fill="", outline="")
                self.clickable(hit, lambda t=t: self._rate(t))
                self.text(cx + 22, cy, self.fit(t.name, half - 90), FG, self.f_ui)
                if t.secs >= 60:
                    self.text(cx + half, cy, dur(t.secs), DIM, anchor="e")
            yy += 27 * rows + 18
        return yy

    def _rate(self, t):
        self.app.store.rate_topic(t.id, {None: 1, 1: 2, 2: 3, 3: 1}[t.rating])
        at = self.c.canvasy(0)
        self.draw()
        self.c.yview_moveto(at / float(str(self.c.cget("scrollregion")).split()[3]))

    def _todo(self, y):
        """Papers to do, per subject: done ones carry their mark. Click one to tick it off (or open its session)."""
        X, W, c, st = self.X, self.W, self.c, self.app.store
        todo = st.todo_papers(self.tag_filter)
        if not todo:
            return y
        done = match_papers(todo, st.noted())
        n = sum(1 for p in todo if p[3] or p[0] in done)
        self.section(y, "Papers to do", f"{n} of {len(todo)} done  \u00b7  click one to tick it off")
        yy = y + 58
        for tag in dict.fromkeys(p[1] for p in todo):
            self.text(X, yy, self.fit("#" + tag, 180), self.col(tag), self.f_ui)
            yy += 30
            x = X
            for pid, _, name, ticked in (p for p in todo if p[1] == tag):
                sid, mark = done.get(pid, (None, None))
                is_done = bool(ticked or sid)
                label = self.fit(name, 200) + (f"  {fmt_mark(mark)}" if mark is not None else "  \u2713" if is_done else "")
                w = self.measure(label) + 24
                if x > X and x + w > X + W:
                    x, yy = X, yy + 32
                r = round_rect(c, x, yy - 12, x + w, yy + 12, 12, fill=mix(GREEN, BG, 0.72) if is_done else mix(FG, PANEL, 0.88), outline="")
                t = self.text(x + w / 2, yy, label, GREEN if is_done else FG, self.f_ui, anchor="center")
                go = (lambda s=sid: SessionDetails(self, self.app, s)) if sid else (lambda p=pid, on=not ticked: self._tick(p, on))
                for it in (r, t):
                    self.clickable(it, go)
                x += w + 8
            yy += 40
        return yy - 6

    def _tick(self, pid, on):
        self.app.store.tick_paper(pid, on)
        self.draw()

    def _finish(self, y):
        """Did you finish what you set out to do? By session length, from your answers after each session."""
        X, W, c = self.X, self.W, self.c
        rows = self.app.store.finished_rows(self.cutoff, self.tag_filter)
        if not rows:
            return y
        yes = sum(f for _, f in rows)
        self.section(y, "Finishing what you start", f"{yes} of {len(rows)} sessions did what you set out to do ({yes / len(rows):.0%})")
        yy = y + 56
        for name, lo, hi in (("Under 45 minutes", 0, 45), ("45 to 90 minutes", 45, 90), ("Over 90 minutes", 90, 9999)):
            part = [f for s, f in rows if lo <= (s or 0) / 60 < hi]
            if not part:
                continue
            share = sum(part) / len(part)
            self.text(X, yy, name, FG, self.f_ui)
            x0, x1 = X + 170, X + W - 150
            round_rect(c, x0, yy - 4, x1, yy + 4, 4, fill=mix(FG, PANEL, 0.9), outline="")
            if share:
                round_rect(c, x0, yy - 4, x0 + max(8, (x1 - x0) * share), yy + 4, 4, fill=GREEN, outline="")
            self.text(X + W - 80, yy, f"{share:.0%}", FG, self.f_ui, anchor="e")
            self.text(X + W, yy, f"{sum(part)} of {len(part)}", DIM, anchor="e")
            yy += 30
        return yy
