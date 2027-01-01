"""Revision: what to revise next, papers still to do and subjects that are slipping (pure functions, tested), the
pages where topics, papers and presets are edited, and the topic dropdown on the timer."""
import json
import re
import tkinter as tk
from collections import namedtuple
from datetime import date

from .config import ACCENT, ACCENT2, AMBER, BG, BORDER, DIM, FG, GREEN, PANEL, RED
from .pages import Page
from .util import dur, mix
from .widgets import TagMenu, link

Topic = namedtuple("Topic", "id tag name rating rated secs last")
COLOUR = {1: RED, 2: AMBER, 3: GREEN}
RATING_NAME = {1: "red", 2: "amber", 3: "green"}
WEIGHT = {1: 3.0, None: 2.5, 2: 2.0, 3: 1.0}          # how much each rating pulls a topic up the list


def rag(rating):
    """Dot colour for a rating; grey until it has one."""
    return COLOUR.get(rating) or mix(FG, BG, 0.62)


def load_topics(store, tag=None):
    return [Topic(*t) for t in store.topics(tag)]


def last_seen(t):
    """The last day you studied or rated a topic."""
    return max((d for d in (t.rated, t.last) if d), default=None)


def revise_next(topics, today, n=5, due=None):
    """What to revise first: the weakest topics you left alone the longest. Never touched counts as three weeks.
    due: {subject: deadline}. From four weeks out a near deadline pulls its topics up (twice as much two weeks before,
    three times on the day); once it has passed, they drop out."""
    due = due or {}

    def pull(t):
        seen = last_seen(t)
        days = min(60, max(0, (today - seen).days)) if seen else 21
        near = max(0, 28 - (due[t.tag] - today).days) / 14 if t.tag in due else 0
        return WEIGHT[t.rating] * (1 + days / 7) * (1 + near)
    topics = [t for t in topics if t.tag not in due or due[t.tag] >= today]
    return sorted(topics, key=lambda t: (-pull(t), t.name.lower()))[:n]


def ago(day, today):
    if day is None:
        return "not yet"
    n = (today - day).days
    return "today" if n <= 0 else "yesterday" if n == 1 else f"{n} days ago"


def neglected(last, watch, today, days=7):
    """(subject, days since you studied it): the one in `watch` left the longest, if that is at least `days`."""
    waits = [((today - d).days, t) for t, d in last.items() if t in watch and (today - d).days >= days]
    return (max(waits)[1], max(waits)[0]) if waits else None


def match_papers(todo, noted):
    """Which papers are done, from your session notes: {paper id: (session id, mark or None)}. "2023" matches the note
    "2023 paper" in the same subject; the latest marked session wins."""
    out = {}
    for pid, tag, name, _ in todo:
        word = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.I)
        for sid, label, note, mark in noted:
            if label == tag and word.search(note) and (mark is not None or out.get(pid, (0, None))[1] is None):
                out[pid] = (sid, mark)
    return out


# ---------------------------------------------------------------- presets
def presets(app):
    try:
        return [p for p in json.loads(app.setting("presets") or "[]") if isinstance(p, dict)]
    except ValueError:
        return []


def describe(p):
    """MA221  ·  2h 00m  ·  4 questions"""
    parts = [p.get("tag") or "No subject", "timer" if p.get("mode") != "countdown" else dur(p.get("mins", 50) * 60)]
    if p.get("mode") == "countdown" and p.get("q", 0) >= 2:
        parts.append(f"{p['q']} questions")
    return "  \u00b7  ".join(parts)


def current_setup(app):
    countdown = app.mode == "countdown"
    return {"tag": app.cur_tag, "mode": app.mode, "mins": int(app.planned // 60) if countdown else 0,
            "q": app.setting("questions") if countdown else 0}


class PresetsPage(Page):
    """One-click starts for the timer: save the setup you have now, or remove ones you don't use."""

    def __init__(self, master, app, on_change=None):
        super().__init__(master, app, "Presets")
        self.on_change = on_change or (lambda: None)
        self.caption("Each preset becomes one click on the timer. Set the timer up how you like it (subject, countdown, "
                     "questions), then save it here. The first three are shown.")
        self.rows = tk.Frame(self, bg=BG)
        self.rows.pack(fill="x", pady=(8, 0))
        self.footer([("save the current setup", self._add, ACCENT2, "left")])
        self.render()

    def render(self):
        for w in self.rows.winfo_children():
            w.destroy()
        items = presets(self.app)
        for i, p in enumerate(items):
            r = tk.Frame(self.rows, bg=BG)
            r.pack(fill="x", pady=3)
            tk.Label(r, text=describe(p), bg=BG, fg=FG, font=self.f_ui, anchor="w").pack(side="left")
            link(r, "Remove", lambda i=i: self._save(items[:i] + items[i + 1:]), self.f_small).pack(side="right")
            if i:
                link(r, "Move up", lambda i=i: self._save(items[:i - 1] + [items[i], items[i - 1]] + items[i + 1:]),
                     self.f_small, ACCENT2).pack(side="right", padx=(0, 14))
        if not items:
            tk.Label(self.rows, text="No presets yet", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x")
        self.error("")
        self.err.config(text="On the timer now:  " + describe(current_setup(self.app)), fg=DIM)

    def _save(self, items):
        self.app.set_setting("presets", json.dumps(items))
        self.render()
        self.on_change()

    def _add(self):
        items, now = presets(self.app), current_setup(self.app)
        if now not in items:
            self._save(items + [now])


# ---------------------------------------------------------------- topics and papers
class ListsPage(Page):
    """A subject's topics and past papers, one per line. Ratings and ticks stay with the lines you keep."""

    def __init__(self, master, app, on_saved=None, tag=None):
        super().__init__(master, app, "Topics and papers")
        self.store, self.on_saved, self.tag, self.typed = app.store, on_saved, None, {}
        tags = app.store.tags()
        if not tags:
            self.caption("Add a subject on the timer first.")
            self.footer([])
            return
        self.caption("One per line, so you can paste a whole syllabus. Papers tick themselves off when a session's note "
                     "mentions them: \u201c2023\u201d matches \u201c2023 paper\u201d.")
        pick = tk.Frame(self, bg=BG)
        pick.pack(fill="x", pady=(10, 4))
        colours = app.store.tag_colors()
        self.picks = {}
        for i, t in enumerate(tags):
            self.picks[t] = link(pick, t[:18], lambda t=t: self.show(t), self.f_ui)
            self.picks[t].grid(row=i // 5, column=i % 5, sticky="w", padx=(0, 20), pady=2)
            self.picks[t].tint = colours.get(t) or FG
        boxes = tk.Frame(self, bg=BG)
        boxes.pack(fill="x", pady=(6, 0))
        self.boxes = []
        for col, (title, width) in enumerate((("TOPICS", 36), ("PAST PAPERS", 16))):
            f = tk.Frame(boxes, bg=BG)
            f.grid(row=0, column=col, sticky="nw", padx=(0, 18))
            tk.Label(f, text=title, bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x", pady=(0, 3))
            box = tk.Text(f, width=width, height=13, bg=PANEL, fg=FG, insertbackground=FG, bd=0, font=self.f_ui, wrap="none",
                          padx=8, pady=6, highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT, undo=True)
            box.pack()
            self.boxes.append(box)
        self.footer([("save", self.save, ACCENT2, "left"), ("cancel", self.destroy, DIM, "left")])
        self.show(tag if tag in tags else app.cur_tag if app.cur_tag in tags else tags[0])

    def _keep(self):
        if self.tag is not None:
            self.typed[self.tag] = [b.get("1.0", "end-1c") for b in self.boxes]

    def show(self, tag):
        self._keep()
        self.tag = tag
        if tag not in self.typed:
            self.typed[tag] = ["\n".join(t[2] for t in self.store.topics(tag)), "\n".join(p[2] for p in self.store.todo_papers(tag))]
        for b, text in zip(self.boxes, self.typed[tag]):
            b.delete("1.0", "end")
            b.insert("1.0", text)
            b.edit_reset()
        for t, w in self.picks.items():
            w.base = w.tint if t == tag else DIM
            w.config(fg=w.base)
        self.boxes[0].focus_set()

    def save(self):
        self._keep()
        for tag, (topics, papers) in self.typed.items():
            self.store.set_lines("topics", tag, topics.split("\n"))
            self.store.set_lines("todo_papers", tag, papers.split("\n"))
        cb = self.on_saved
        self.destroy()
        if cb:
            cb()


class TopicMenu(tk.Frame):
    """The timer's topic dropdown: this subject's topics, what to revise next first. Lives inside the window and closes
    like the tag dropdown."""
    ROWS = 9

    def __init__(self, anchor, app, on_pick, tag=None, current=None):
        top = anchor.winfo_toplevel()
        super().__init__(top, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        self.app, self.on_pick, self.anchor, self.off, self.placed = app, on_pick, anchor, 0, False
        self.current = current if tag else app.cur_topic       # opened for a past session, or for the timer
        self.left = bool(tag)                                  # under its link on a page, centred on the timer
        old = TagMenu._open(top)
        if old is not None:
            old.destroy()
        top._open_tag_dropdown = self
        if not getattr(top, "_tag_dropdown_bound", False):
            top.bind("<Button-1>", TagMenu._outside_click, add="+")
            top.bind("<Escape>", TagMenu._escape, add="+")
            top._tag_dropdown_bound = True
        self.items = revise_next(load_topics(app.store, tag or app.cur_tag), date.today(), 999)
        self.render()
        self.bind("<Configure>", lambda e: self._fit())
        self._fit()
        self.lift()
        self.after(50, lambda: setattr(self, "placed", True))

    def render(self):
        for w in self.winfo_children():
            w.destroy()
        a, k = self.app, self.app.k
        tk.Label(self, text="weakest and longest ago first", bg=PANEL, fg=DIM, font=a.f_small, anchor="w").pack(fill="x", padx=10, pady=(6, 2))
        for t in self.items[self.off:self.off + self.ROWS]:
            r = tk.Frame(self, bg=PANEL, cursor="hand2")
            r.pack(fill="x", padx=8, pady=1)
            dot = tk.Label(r, text="\u25cf", bg=PANEL, fg=rag(t.rating), font=a.f_small)
            dot.pack(side="left", padx=(2, 8))
            name = tk.Label(r, text=t.name[:34], bg=PANEL, fg=ACCENT2 if t.id == self.current else FG, font=a.f_ui, anchor="w", width=26)
            name.pack(side="left", pady=int(2 * k))
            for w in (r, dot, name):
                w.bind("<Button-1>", lambda e, t=t: self._pick(t.id))
                w.bind("<MouseWheel>", self._wheel)
        more = len(self.items) - self.ROWS
        row = tk.Frame(self, bg=PANEL)
        row.pack(fill="x", padx=10, pady=(4, 8))
        link(row, "No topic", lambda: self._pick(None), a.f_small, DIM, PANEL).pack(side="left")
        if more > 0:
            tk.Label(row, text=f"scroll for {more} more" if self.off < more else "that's all of them", bg=PANEL, fg=DIM, font=a.f_small).pack(side="right")

    def _fit(self):
        """Under the topic, and always inside the window."""
        top, a = self.winfo_toplevel(), self.anchor
        w, h = max(self.winfo_reqwidth(), self.winfo_width()), max(self.winfo_reqheight(), self.winfo_height())
        x = a.winfo_rootx() - top.winfo_rootx() + (0 if self.left else a.winfo_width() // 2 - w // 2)
        y = a.winfo_rooty() - top.winfo_rooty() + a.winfo_height() + 4
        self.place(x=max(4, min(x, top.winfo_width() - w - 4)), y=max(4, min(y, top.winfo_height() - h - 4)),
                   bordermode="ignore")                       # the window's own margin doesn't count

    def _wheel(self, e):
        off = max(0, min(len(self.items) - self.ROWS, self.off + (3 if e.delta < 0 else -3)))
        if off != self.off:
            self.off = off
            self.render()

    def _pick(self, tid):
        self.destroy()
        self.on_pick(tid)
