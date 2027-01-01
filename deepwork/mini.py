"""Mini mode: a small always-on-top timer. Click = start / pause / resume, drag = move,
right-click = back to the full window."""
import math
import tkinter as tk

from .winapi import style_window
from .config import DIM, BORDER, GREEN, PANEL, FG, AMBER, RED
from .util import bar_color, mix, fmt


class Mini(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        style_window(self)
        self.app, k = app, app.k
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", app.setting("mini_alpha"))
        self.protocol("WM_DELETE_WINDOW", app._close)       # closing the mini closes the app properly
        self.w, self.h = int(178 * k), int(46 * k)
        self.c = tk.Canvas(self, width=self.w, height=self.h, bg=PANEL, highlightthickness=1,
                           highlightbackground=BORDER, cursor="hand2")
        self.c.pack()
        self.geometry("+%d+%d" % self._start_pos())
        self.c.bind("<ButtonPress-1>", self._press)
        self.c.bind("<B1-Motion>", self._drag)
        self.c.bind("<ButtonRelease-1>", self._release)
        self.c.bind("<Button-3>", lambda e: app.exit_mini())
        self.c.bind("<Double-Button-1>", self._double)       # double-click: back to the full window
        self._click_job, self._ignore_release = None, False
        self._dragging, self._origin = False, (0, 0, 0, 0)
        self.draw()

    def _start_pos(self):
        saved = self.app.setting("mini_pos")
        if saved:
            try:
                x, y = (int(v) for v in saved.split(","))
                if 0 <= x < self.winfo_screenwidth() - 40 and 0 <= y < self.winfo_screenheight() - 40:
                    return x, y
            except ValueError:
                pass
        k = self.app.k
        return self.winfo_screenwidth() - self.w - int(24 * k), self.winfo_screenheight() - self.h - int(72 * k)

    def _press(self, e):
        self._origin, self._dragging = (e.x_root, e.y_root, self.winfo_x(), self.winfo_y()), False

    def _drag(self, e):
        x0, y0, wx, wy = self._origin
        dx, dy = e.x_root - x0, e.y_root - y0
        if self._dragging or abs(dx) + abs(dy) > 4:
            self._dragging = True
            self.geometry(f"+{wx + dx}+{wy + dy}")

    def _release(self, e):
        if self._dragging:
            self.app.set_setting("mini_pos", f"{self.winfo_x()},{self.winfo_y()}")
        elif self._ignore_release:                          # the second click of a double-click
            self._ignore_release = False
        else:                                               # wait a moment: is a second click coming?
            self._click_job = self.after(250, self._single)

    def _single(self):
        self._click_job = None
        self.app._toggle()                                  # start, pause or resume
        if self.winfo_exists():
            self.draw()

    def _double(self, e):
        if self._click_job:
            self.after_cancel(self._click_job)
            self._click_job = None
        self._ignore_release = True
        self.app.exit_mini()

    def draw(self):
        """Dot, time and progress, in a pill only as wide as its contents (it grows for '1:05:12')."""
        from tkinter import font as tkfont
        a, c, k = self.app, self.c, self.app.k
        if a.running:
            text, colour = a.clock.cget("text"), a.clock.cget("fg")
        else:
            text, colour = "Start", DIM
        f_time = (a.ui, 16, "bold")
        paused = a.running and a.paused
        side, side_col = "", DIM                       # while paused: the pause or break timer, as on the main window
        if paused:
            if a.on_break and a.break_s:
                left = a.break_s - a.cur_pause
                side, side_col = ((f"Break {fmt(math.ceil(left))}", AMBER) if left > 0
                                  else (f"Break +{fmt(int(-left))}", RED))
            else:
                side, side_col = (f"Break {fmt(a.cur_pause)}" if a.on_break else f"Paused {fmt(a.cur_pause)}"), AMBER
        elif a.question_now():                          # exam practice: which question you should be on
            side = "Q{} of {}".format(*a.question_now())
        width = 32 * k + tkfont.Font(font=f_time).measure(text) + 14 * k
        if side:
            width += tkfont.Font(font=a.f_small).measure(side) + 12 * k
        w = int(max(92 * k, width))
        if w != self.w:
            self.w = w
            c.config(width=w)
        c.delete("all")
        mid = self.h / 2 - 3 * k
        c.create_oval(12 * k, mid - 5 * k, 22 * k, mid + 5 * k, fill=a.tag_colour or DIM, outline="")
        c.create_text(32 * k, mid, text=text, fill=colour, font=f_time, anchor="w")
        if side:
            c.create_text(self.w - 12 * k, mid, text=side, fill=side_col, font=a.f_small, anchor="e")
        if a.running:
            countdown = a.mode == "countdown" and a.planned          # same measure as the ring
            span = a.planned - a.cycle_start if countdown else a.avg
            f = ((a.elapsed - a.cycle_start) if countdown else a.elapsed) / span if span else 0
            x0, x1, y = 12 * k, self.w - 12 * k, self.h - 8 * k
            c.create_line(x0, y, x1, y, width=3 * k, capstyle="round", fill=mix(FG, PANEL, 0.82))
            c.create_line(x0, y, x0 + (x1 - x0) * min(f, 1.0) + 0.01, y, width=3 * k, capstyle="round", fill=bar_color(f))

    def flash(self, n=0):
        """Countdown finished: blink the border."""
        if not self.winfo_exists():
            return
        if n >= 10:
            self.c.config(highlightbackground=BORDER)
            return
        self.c.config(highlightbackground=GREEN if n % 2 == 0 else BORDER)
        self.after(350, self.flash, n + 1)
