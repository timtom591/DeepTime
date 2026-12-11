"""Stats sections list, layout helpers and the 'sections' dialog."""
import tkinter as tk
from ..config import ACCENT2, BG, DIM, FG, GREEN
from ..widgets import link


LENGTH_EDGES = [0, 15, 30, 45, 60, 90, 120, 10_000]


LENGTH_NAMES = ["<15m", "15–30m", "30–45m", "45–60m", "60–90m", "90–120m", "2h+"]


def length_bucket(minutes):
    return next(k for k in range(7) if LENGTH_EDGES[k] <= minutes < LENGTH_EDGES[k + 1])


SECTIONS = [("alltime", "All time", "_alltime"), ("overview", "Overview", "_overview"), ("today", "Today", "_today"), ("plan", "Plan", "_plan"),
            ("goals", "Goals", "_goals"), ("deadlines", "Deadlines", "_deadlines"), ("review", "Review", "_weekly"),
            ("records", "Records", "_records"), ("recent", "Sessions", "_recent"), ("calendar", "Calendar", "_calendar"),
            ("focus_time", "Focus time", "_focus_time"), ("when", "When", "_when"),
            ("patterns", "Patterns", "_patterns"), ("tags", "Tags", "_tags"), ("tagweeks", "By tag", "_tagweeks"),
            ("badges", "Badges", "_badges")]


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


class SectionsDialog(tk.Toplevel):
    """Show, hide and reorder the stats sections; changes apply at once."""

    def __init__(self, stats):
        super().__init__(stats)
        self.s = stats
        self.title("Stats sections")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(stats)
        k = stats.k
        self.body = tk.Frame(self, bg=BG, padx=int(20 * k), pady=int(16 * k))
        self.body.pack()
        self.render()
        self.bind("<Escape>", lambda e: self.destroy())

    def render(self):
        for w in self.body.winfo_children():
            w.destroy()
        s, b = self.s, self.body
        tk.Label(b, text="Show, hide and reorder sections", bg=BG, fg=DIM, font=s.f_small).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))
        order = s.layout()
        for i, (key, shown) in enumerate(order):
            link(b, "shown" if shown else "hidden", lambda i=i: self.toggle(i), s.f_small,
                 GREEN if shown else DIM).grid(row=i + 1, column=0, sticky="w", padx=(0, 14), pady=1)
            tk.Label(b, text=SECTION_LABEL[key], bg=BG, fg=FG if shown else DIM, font=s.f_ui).grid(
                row=i + 1, column=1, sticky="w", padx=(0, 18))
            if i > 0:
                link(b, "↑", lambda i=i: self.move(i, -1), s.f_ui).grid(row=i + 1, column=2, padx=4)
            if i < len(order) - 1:
                link(b, "↓", lambda i=i: self.move(i, 1), s.f_ui).grid(row=i + 1, column=3, padx=4)
        link(b, "reset to default", self.reset, s.f_small, ACCENT2).grid(
            row=len(order) + 1, column=0, columnspan=2, sticky="w", pady=(12, 0))

    def toggle(self, i):
        order = self.s.layout()
        order[i] = (order[i][0], not order[i][1])
        self.s.set_layout(order)
        self.render()

    def move(self, i, d):
        order = self.s.layout()
        order[i], order[i + d] = order[i + d], order[i]
        self.s.set_layout(order)
        self.render()

    def reset(self):
        self.s.set_layout(parse_layout(""))
        self.render()
