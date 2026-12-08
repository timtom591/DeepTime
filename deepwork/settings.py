"""Settings window: every option in one place, applied as soon as you click."""
import os
import tkinter as tk

from .config import BG, FG, DIM, GREEN, RED, ACCENT2, DATA_DIR, APP_VERSION
from .editor import _Dialog
from .widgets import Choice, link


class SettingsDialog(_Dialog):
    def __init__(self, master, app):
        super().__init__(master, app, "Settings")

        def section(title):
            tk.Label(self, text=title, bg=BG, fg=FG, font=(app.ui, 11), anchor="w").pack(fill="x", pady=(14, 4))

        def row(label, key, options):
            f = tk.Frame(self, bg=BG)
            f.pack(fill="x", pady=2)
            tk.Label(f, text=label, bg=BG, fg=DIM, font=self.f_ui, width=30, anchor="w").pack(side="left")
            Choice(f, self.f_small, options, app.setting(key), lambda v, key=key: self._set(key, v)).pack(side="left")

        section("Timer")
        row("Default countdown", "countdown_min", [(25, "25m"), (45, "45m"), (50, "50m"), (60, "60m"), (90, "90m")])
        row("When a countdown ends", "flash", [(True, "flash"), (False, "just count on")])
        row("Stay on top while paused", "top_when_paused", [(True, "yes"), (False, "no")])
        row("Rating and note prompt stays", "post_session_s", [(30, "30s"), (45, "45s"), (90, "90s"), (0, "until closed")])
        section("Progress bar")
        row("Average of your last", "avg_last_n", [(6, "6 sessions"), (10, "10"), (20, "20")])
        row("Weighting", "avg_weighting", [("decreasing", "decreasing (newest counts most)"), ("equal", "equal")])
        row("Ignore sessions shorter than", "avg_min_min", [(0, "keep all"), (5, "5m"), (10, "10m"), (15, "15m")])
        section("Pause / play key  ·  works in any app")
        row("Key", "hotkey", [("insert", "Insert"), ("pause", "Pause"), ("scroll", "Scroll Lock"), ("f8", "F8"), ("off", "off")])
        self.hk_status = tk.Label(self, text="", bg=BG, fg=DIM, font=self.f_small, anchor="w")
        self.hk_status.pack(fill="x", pady=(2, 0))
        section("Mini mode")
        row("Switch to mini when a session starts", "mini_auto", [(True, "yes"), (False, "no")])
        row("Opacity", "mini_alpha", [(1.0, "100%"), (0.92, "92%"), (0.8, "80%"), (0.65, "65%")])
        section("Today's plan")
        row("Show on the timer window", "show_plan", [(True, "yes"), (False, "no")])
        section("Week heatmap")
        row("Hide night hours unless used", "night_hours", [("22-5", "22:00–05:00"), ("23-6", "23:00–06:00"), ("0-0", "never")])
        section("Data")
        f = tk.Frame(self, bg=BG)
        f.pack(fill="x", pady=2)
        link(f, "open data folder", lambda: os.startfile(DATA_DIR), self.f_ui, ACCENT2).pack(side="left", padx=(0, 18))
        link(f, "open backups", lambda: os.startfile(DATA_DIR / "backups"), self.f_ui, ACCENT2).pack(side="left")
        tk.Label(self, text=f"Deep Work v{APP_VERSION}", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x", pady=(18, 0))
        self.footer([("done", self.destroy, ACCENT2, "left")])
        self.bind("<Return>", lambda e: self.destroy())
        self.after(500, self._hotkey_status)

    def _set(self, key, value):
        self.app.set_setting(key, value)
        self.app.apply_settings()
        if key == "hotkey":
            self.hk_status.config(text="starting…", fg=DIM)
            self.after(500, self._hotkey_status)

    def _hotkey_status(self):
        hk = self.app.hotkey
        if self.app.setting("hotkey") == "off":
            text, colour = "off", DIM
        elif hk is None or hk.ok is None:
            text, colour = "starting…", DIM
        elif hk.ok:
            text, colour = "✓ active: press it in any app to start, pause or resume", GREEN
        else:
            text, colour = "another app is already using this key; pick a different one", RED
        self.hk_status.config(text=text, fg=colour)
