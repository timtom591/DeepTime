"""Stats sections list, layout helpers and the 'sections' dialog."""
import tkinter as tk
from ..config import BG, DIM, FG
from ..pages import Page
from ..widgets import Switch








SECTIONS = [("alltime", "All time", "_alltime"), ("overview", "Overview", "_overview"), ("today", "Today", "_today"), ("plan", "Plan", "_plan"),
            ("goals", "Goals", "_goals"), ("deadlines", "Deadlines", "_deadlines"), ("review", "Review", "_weekly"),
            ("records", "Records", "_records"), ("recent", "Sessions", "_recent"), ("calendar", "Calendar", "_calendar"),
            ("focus_time", "Focus time", "_focus_time"), ("when", "When", "_when"),
            ("patterns", "Patterns", "_patterns"), ("tags", "Tags", "_tags"), ("tagweeks", "By tag", "_tagweeks"),
            ("badges", "Badges", "_badges"), ("subjects", "By subject", "_subjects"), ("tagquality", "Focus quality by subject", "_tag_quality"),
            ("notes", "Notes", "_notes"), ("reasons", "Why you pause", "_reasons"),
            ("papers", "Past papers", "_papers"),
            ("nextup", "Revise next", "_nextup"), ("topics", "Topics", "_topics"), ("todo", "Papers to do", "_todo"),
            ("finish", "Finishing what you start", "_finish")]


SECTION_LABEL = {k: lab for k, lab, _ in SECTIONS}


SECTION_FN = {k: fn for k, _, fn in SECTIONS}


def parse_layout(text):
    """'today,-goals,...' -> [(key, shown)], in order; unknown keys dropped, new sections appended."""
    out, seen = [], set()
    for part in (text or "").split(","):
        part = part.strip()
        key, shown = (part[1:], False) if part.startswith("-") else (part, True)
        if key in SECTION_FN and key not in seen:
            out.append((key, shown))
            seen.add(key)
    default = [k for k, _, _ in SECTIONS]
    for k in default:                                  # a new section goes where it sits by default
        if k in seen:
            continue
        pos = 0
        for prev in reversed(default[:default.index(k)]):
            j = next((i for i, (kk, _) in enumerate(out) if kk == prev), None)
            if j is not None:
                pos = j + 1
                break
        out.insert(pos, (k, True))
        seen.add(k)
    return out


def format_layout(order):
    return ",".join(("" if shown else "-") + k for k, shown in order)


class SectionsDialog(Page):
    """Show or hide the stats sections, page by page; changes apply at once."""

    def __init__(self, stats):
        super().__init__(stats, stats.app, "Show or hide sections")
        self.s = stats
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="x")
        self.footer([("show everything", self.reset, DIM, "left")])
        self.render()

    def render(self):
        for w in self.body.winfo_children():
            w.destroy()
        shown, k = dict(self.s.layout()), self.app.k
        for page, keys in self.s.PAGES:
            tk.Label(self.body, text=page.upper(), bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(
                fill="x", pady=(int(12 * k), int(2 * k)))
            for key in keys:
                row = tk.Frame(self.body, bg=BG)
                row.pack(fill="x", pady=int(2 * k))
                tk.Label(row, text=SECTION_LABEL[key], bg=BG, fg=FG, font=self.f_ui, anchor="w").pack(side="left")
                Switch(row, shown.get(key, True), lambda v, key=key: self.toggle(key, v), k, bg=BG).pack(side="right")

    def toggle(self, key, on):
        self.s.set_layout([(n, on if n == key else v) for n, v in self.s.layout()])

    def reset(self):
        self.s.set_layout(parse_layout(""))
        self.render()
