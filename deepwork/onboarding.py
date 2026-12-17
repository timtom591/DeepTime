"""First-run welcome sheet (Apple 'Welcome to ...' style): three feature highlights and a quick setup
(daily goal and the first subject), then Continue. Shown only to new users."""
import tkinter as tk

from .config import BG, FG, DIM, ACCENT, GREEN, AMBER
from .util import clean_tag, mix
from .widgets import HintEntry, PillButton, Segmented
from .winapi import style_window

FEATURES = [
    ("clock", ACCENT, "Honest focus time", "Pauses never count. You see the focus you really did."),
    ("bars", GREEN, "See what works", "When you focus best, your ideal session length, your rhythm."),
    ("target", AMBER, "Stay on track", "Daily and weekly goals, exam deadlines and a plan for today."),
]


def draw_icon(c, kind, colour, s):
    """Simple line icons in a tinted circle, s = size in pixels."""
    c.create_oval(1, 1, s - 1, s - 1, fill=mix(colour, BG, 0.75), outline="")
    m, w = s / 2, max(2, s / 18)
    if kind == "clock":
        r = s * 0.26
        c.create_oval(m - r, m - r, m + r, m + r, outline=colour, width=w)
        c.create_line(m, m, m, m - r * 0.65, fill=colour, width=w, capstyle="round")
        c.create_line(m, m, m + r * 0.5, m + r * 0.2, fill=colour, width=w, capstyle="round")
    elif kind == "bars":
        for i, h in enumerate((0.35, 0.6, 0.45)):
            x = m - s * 0.18 + i * s * 0.18
            c.create_line(x, m + s * 0.22, x, m + s * 0.22 - s * h * 0.8, fill=colour, width=w * 1.8, capstyle="round")
    else:
        for r in (0.27, 0.15):
            c.create_oval(m - s * r, m - s * r, m + s * r, m + s * r, outline=colour, width=w)
        c.create_oval(m - w, m - w, m + w, m + w, fill=colour, outline="")


class Welcome(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        style_window(self)
        self.app, k = app, app.k
        self.title("Welcome")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(app)
        pad = int(36 * k)
        body = tk.Frame(self, bg=BG)
        body.pack(padx=pad, pady=(int(30 * k), int(24 * k)))
        tk.Label(body, text="Welcome to", bg=BG, fg=FG, font=(app.ui, 24, "bold")).pack()
        tk.Label(body, text="Deep Work", bg=BG, fg=ACCENT, font=(app.ui, 24, "bold")).pack(pady=(0, int(22 * k)))
        for glyph, colour, title, text in FEATURES:
            row = tk.Frame(body, bg=BG)
            row.pack(fill="x", pady=int(8 * k))
            icon = tk.Canvas(row, width=int(44 * k), height=int(44 * k), bg=BG, highlightthickness=0)
            draw_icon(icon, glyph, colour, int(44 * k))
            icon.pack(side="left", padx=(0, int(16 * k)))
            txt = tk.Frame(row, bg=BG)
            txt.pack(side="left", fill="x")
            tk.Label(txt, text=title, bg=BG, fg=FG, font=(app.ui, 12, "bold"), anchor="w").pack(fill="x")
            tk.Label(txt, text=text, bg=BG, fg=DIM, font=app.f_small, anchor="w", justify="left",
                     wraplength=int(270 * k)).pack(fill="x")
        tk.Frame(body, bg=BG, height=int(18 * k)).pack()
        tk.Label(body, text="DAILY GOAL", bg=BG, fg=DIM, font=app.f_small, anchor="w").pack(fill="x")
        self.goal = Segmented(body, [(2, "2h"), (3, "3h"), (4, "4h"), (5, "5h"), (6, "6h")], 4, None, app.f_ui, k)
        self.goal.on_change = self.goal.set
        self.goal.pack(anchor="w", pady=(int(4 * k), int(14 * k)))
        tk.Label(body, text="WHAT ARE YOU STUDYING?", bg=BG, fg=DIM, font=app.f_small, anchor="w").pack(fill="x")
        self.subject = HintEntry(body, app.f_ui, "e.g. Calculus or Macroeconomics", width=34)
        self.subject.pack(fill="x", ipady=int(5 * k), pady=(int(4 * k), int(20 * k)))
        self.subject.bind("<Return>", lambda e: self.done())
        PillButton(body, "Continue", self.done, (app.ui, 12, "bold"), "primary", k).pack()
        self.protocol("WM_DELETE_WINDOW", self.done)
        self.bind("<Escape>", lambda e: self.done())
        self.after(50, self._centre)

    def _centre(self):
        self.update_idletasks()
        a = self.app
        x = a.winfo_rootx() + (a.winfo_width() - self.winfo_width()) // 2
        y = a.winfo_rooty() + 20
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def done(self):
        st = self.app.store
        st.set_goal("", "day", int(self.goal.value) * 3600)
        tag = clean_tag(self.subject.value())
        if tag:
            if tag not in st.tags():
                st.add_tag(tag)
            self.app._choose_tag(tag)
        st.set("welcomed", "1")
        self.destroy()
        self.app.refresh()


def maybe_welcome(app):
    """New users (no sessions yet) see the welcome once; anyone with history is marked as welcomed."""
    st = app.store
    if st.get("welcomed"):
        return
    if st.sessions():
        st.set("welcomed", "1")
        return
    Welcome(app)
