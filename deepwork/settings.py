"""Settings window: every option in one place, applied as soon as you click."""
import json
import os
import tkinter as tk
from datetime import datetime
from tkinter import filedialog

from .config import (BG, PANEL, FG, DIM, GRID, GREEN, RED, ACCENT2, DATA_DIR, APP_VERSION, THEME_CHOICES, THEME_FILE,
                     THEME)
from .util import mix
from .focus import SOUNDS, parse_app_list, visible_apps, parse_schedule, next_due
from .editor import _Dialog
from .widgets import Choice, link, HintEntry, Card, Switch, Segmented


class SettingsDialog(_Dialog):
    def __init__(self, master, app):
        super().__init__(master, app, "Settings")
        cols = tk.Frame(self, bg=BG)
        cols.pack(fill="x")
        left, right = tk.Frame(cols, bg=BG), tk.Frame(cols, bg=BG)
        left.pack(side="left", anchor="n")
        right.pack(side="left", anchor="n", padx=(int(28 * app.k), 0))
        self._base = self._col = left
        self._cards, k = [], app.k

        def section(title):
            """A grey group heading above a rounded card; rows and links go inside the card."""
            tk.Label(self._base, text=title.upper(), bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(
                fill="x", padx=(int(14 * k), 0), pady=(int(6 * k), int(2 * k)))
            card = Card(self._base, k)
            card.pack(fill="x")
            self._cards.append(card)
            self._col, self._rows = card.inner, 0

        def row(label, key, options, width=30):
            """Label on the left, control on the right: a switch for on/off, a segmented control otherwise."""
            if self._rows:
                sep = tk.Frame(self._col, bg=mix(FG, PANEL, 0.88), height=1)
                sep._row = True
                sep.pack(fill="x", padx=(int(14 * k), 0))
            self._rows += 1
            f = tk.Frame(self._col, bg=PANEL)
            f._row = True
            f.pack(fill="x", padx=int(14 * k), pady=int(3 * k))
            tk.Label(f, text=label, bg=PANEL, fg=FG, font=self.f_ui, width=width, anchor="w").pack(side="left")
            if {v for v, _ in options} == {True, False} and all(isinstance(v, bool) for v, _ in options):
                Switch(f, app.setting(key), lambda v, key=key: self._set(key, v), k).pack(side="right")
            else:
                seg = Segmented(f, options, app.setting(key), None, self.f_small, k, bg=PANEL)
                seg.on_change = lambda v, key=key, seg=seg: (seg.set(v), self._set(key, v))
                seg.pack(side="right", padx=(int(12 * k), 0))

        section("Timer")
        row("Default countdown", "countdown_min", [(25, "25m"), (45, "45m"), (50, "50m"), (60, "60m"), (90, "90m")])
        row("Flash when a countdown ends", "flash", [(True, "flash"), (False, "just count on")])
        row("Stay on top while paused", "top_when_paused", [(True, "yes"), (False, "no")])
        row("Break length (break button / B)", "break_min", [(5, "5m"), (10, "10m"), (15, "15m"), (30, "30m"), (0, "no limit")])
        row("Sound when a break is over", "break_sound", [(False, "flash"), (True, "flash + sound")])
        row("Strict countdowns (no pausing)", "strict", [(True, "on"), (False, "off")])
        row("Suggest a break after", "nudge_min", [(60, "1h"), (90, "90m"), (120, "2h"), (0, "never")])
        row("Rating and note prompt stays", "post_session_s", [(30, "30s"), (45, "45s"), (90, "90s"), (0, "until closed")])
        section("Progress bar")
        row("Average of your last", "avg_last_n", [(6, "6 sessions"), (10, "10"), (20, "20")])
        row("Weighting", "avg_weighting", [("decreasing", "decreasing (newest counts most)"), ("equal", "equal")])
        row("Ignore sessions shorter than", "avg_min_min", [(0, "keep all"), (5, "5m"), (10, "10m"), (15, "15m")])
        row("Progress style", "progress_style", [("day", "24h day ring"), ("ring", "session ring"), ("bar", "bar")])
        row("Use each tag's own average", "avg_per_tag", [(True, "yes, once it has 5 sessions"), (False, "no")])
        section("Pause / play key  ·  works in any app")
        row("Key", "hotkey", [("insert", "Insert"), ("pause", "Pause"), ("scroll", "Scroll Lock"), ("f8", "F8"), ("off", "off")])
        self.hk_status = tk.Label(self._col, text="", bg=BG, fg=DIM, font=self.f_small, anchor="w")
        self.hk_status.pack(fill="x", pady=(2, 0))
        section("Appearance")
        row("Theme", "theme", THEME_CHOICES, 30)
        f = tk.Frame(self._col, bg=BG)
        f.pack(fill="x", pady=2)
        self.theme_row = f
        self.theme_note = tk.Label(f, text="", bg=BG, fg=DIM, font=self.f_small)
        self.theme_note.pack(side="left")
        self.restart_link = link(f, "restart now", app.restart, self.f_small, ACCENT2)
        section("Data")
        f = tk.Frame(self._col, bg=BG)
        f.pack(fill="x", pady=2)
        link(f, "open data folder", lambda: os.startfile(DATA_DIR), self.f_ui, ACCENT2).pack(side="left", padx=(0, 18))
        link(f, "open backups", lambda: os.startfile(DATA_DIR / "backups"), self.f_ui, ACCENT2).pack(side="left")


        # ---------------------------------------------------------------- right column: focus tools
        self._base = self._col = right
        section("Focus sounds  ·  play while you focus")
        row("Sound", "sound", SOUNDS, 16)
        row("Volume", "sound_vol", [("low", "low"), ("medium", "medium"), ("high", "high")], 16)

        section("Blocking  ·  minimises chosen apps while you focus")
        row("Block apps", "block_on", [(True, "on"), (False, "off")], 16)
        f = tk.Frame(self._col, bg=BG)
        f.pack(fill="x", pady=2)
        self.block_link = link(f, "", lambda: BlockDialog(self, app, self._refresh_tools), self.f_ui, ACCENT2)
        self.block_link.pack(side="left")

        section("Calendar  ·  lectures and events on your timelines")
        self.cal_status = tk.Label(self._col, text="", bg=BG, fg=DIM, font=self.f_small, anchor="w")
        self.cal_status.pack(fill="x")
        f = tk.Frame(self._col, bg=BG)
        f.pack(fill="x", pady=(4, 2))
        self.ics = HintEntry(f, self.f_small, "calendar link (.ics or webcal://)", width=34)
        self.ics.set_value(app.setting("ics_url"))
        self.ics.pack(side="left", ipady=2)
        link(f, "save & refresh", self._save_ics, self.f_small, ACCENT2).pack(side="left", padx=10)
        f = tk.Frame(self._col, bg=BG)
        f.pack(fill="x", pady=2)
        link(f, "import an .ics file", self._import_file, self.f_small, ACCENT2).pack(side="left", padx=(0, 16))
        link(f, "clear", self._clear_calendar, self.f_small).pack(side="left")

        section("Schedule  ·  reminders and planned sessions")
        f = tk.Frame(self._col, bg=BG)
        f.pack(fill="x", pady=2)
        self.sched_link = link(f, "", lambda: ScheduleDialog(self, app, self._refresh_tools), self.f_ui, ACCENT2)
        self.sched_link.pack(side="left")
        self.sched_status = tk.Label(self._col, text="", bg=BG, fg=DIM, font=self.f_small, anchor="w")
        self.sched_status.pack(fill="x")

        section("Focus cycles  ·  countdown, break, repeat")
        row("Focus cycles", "cycles", [(True, "on"), (False, "off")], 16)
        row("Long break every", "cycle_every", [(3, "3rd"), (4, "4th"), (0, "never")], 16)
        row("Long break", "long_break_min", [(10, "10m"), (15, "15m"), (20, "20m"), (30, "30m")], 16)

        section("Display")
        row("Mini mode when a session starts", "mini_auto", [(True, "yes"), (False, "no")])
        row("Opacity", "mini_alpha", [(1.0, "100%"), (0.92, "92%"), (0.8, "80%"), (0.65, "65%")])
        row("Today's plan on the timer", "show_plan", [(True, "yes"), (False, "no")])
        row("Week view: hide night hours", "night_hours", [("22-5", "22:00–05:00"), ("23-6", "23:00–06:00"), ("0-0", "never")])
        self._refresh_tools()
        for card in self._cards:
            self._card_colours(card.inner)
            for child in card.inner.winfo_children():          # links and status lines: same inset as rows
                if not getattr(child, "_row", False) and child.winfo_manager() == "pack":
                    child.pack_configure(padx=int(14 * k), pady=(int(3 * k), int(7 * k)))
        tk.Label(self, text=f"Deep Work v{APP_VERSION}", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x", pady=(18, 0))
        self.footer([("done", self.destroy, ACCENT2, "left")])
        self.bind("<Return>", lambda e: self.destroy())
        self.after(500, self._hotkey_status)

    def _card_colours(self, w):
        for child in w.winfo_children():
            if isinstance(child, HintEntry):
                child.config(bg=mix(FG, PANEL, 0.90), highlightbackground=mix(FG, PANEL, 0.90))
            else:
                try:
                    if child.cget("bg") == BG:
                        child.config(bg=PANEL)
                except tk.TclError:
                    pass
            self._card_colours(child)

    def _refresh_tools(self):
        n = len(parse_app_list(self.app.setting("block_apps")))
        self.block_link.config(text=f"edit blocked apps ({n})")
        n_ev = self.app.store.calendar_count()
        url = self.app.setting("ics_url")
        self.cal_status.config(text=(f"{n_ev} events imported" if n_ev else "no calendar yet") +
                               ("  ·  refreshed from your link twice a day" if url else ""))
        items = parse_schedule(self.app.setting("schedule"))
        self.sched_link.config(text=f"edit schedule ({len(items)})")
        nxt = next_due(items, datetime.now())
        self.sched_status.config(text=f"next: {nxt[0]:%a %H:%M}" + (f"  ·  #{nxt[1]['tag']}" if nxt[1]["tag"] else "")
                                 + (f"  ·  {nxt[1]['minutes']}m" if nxt[1]["minutes"] else "  ·  reminder")
                                 if nxt else "")
        changed = self.app.setting("theme") != THEME
        self.theme_note.config(text="applies after a restart" if changed else "")
        if changed:
            self.restart_link.pack(side="left", padx=10)
        else:
            self.restart_link.pack_forget()
        # lines with nothing to say take no space (they are the last thing in their card)
        k = self.app.k
        for row, show in ((self.theme_row, changed), (self.sched_status, bool(self.sched_status.cget("text")))):
            if show and not row.winfo_manager():
                row.pack(fill="x", padx=int(14 * k), pady=(int(3 * k), int(7 * k)))
            elif not show and row.winfo_manager():
                row.pack_forget()

    def _cal_done(self, ok, msg):
        if self.winfo_exists():
            self._refresh_tools()
            self.cal_status.config(text=msg, fg=GREEN if ok else RED)

    def _save_ics(self):
        url = self.ics.value().strip()
        self.app.set_setting("ics_url", url)
        if url:
            self.cal_status.config(text="fetching…", fg=DIM)
            self.app.import_calendar(url, self._cal_done)
        else:
            self._refresh_tools()

    def _import_file(self):
        path = filedialog.askopenfilename(parent=self, title="Import a calendar",
                                          filetypes=[("Calendar", "*.ics"), ("All files", "*.*")])
        if path:
            self.cal_status.config(text="importing…", fg=DIM)
            self.app.import_calendar(path, self._cal_done)

    def _clear_calendar(self):
        self.app.store.replace_calendar([])
        self.app.set_setting("ics_url", "")
        self.ics.set_value("")
        self.app.refresh_calendar_line()
        self._refresh_tools()

    def _set(self, key, value):
        if key == "theme":
            try:
                THEME_FILE.write_text(str(value), encoding="utf-8")
            except OSError:
                pass
        self.app.set_setting(key, value)
        if key == "theme":
            self._refresh_tools()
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


class BlockDialog(_Dialog):
    """Pick the apps that are minimised while you focus."""

    def __init__(self, master, app, on_done):
        super().__init__(master, app, "Blocked apps")
        self.on_done = on_done
        self.names = parse_app_list(app.setting("block_apps"))
        self.caption("Minimised whenever they open a window while you focus. Nothing is recorded.")
        self.list = tk.Frame(self, bg=BG)
        self.list.pack(fill="x")
        self.caption("Add an app that is open now", pady=(14, 2))
        self.picks = tk.Frame(self, bg=BG)
        self.picks.pack(fill="x")
        self.caption("Or type its program name, e.g. discord.exe", pady=(14, 2))
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x")
        self.entry = HintEntry(row, self.f_small, "program name", width=24)
        self.entry.pack(side="left", ipady=2)
        self.entry.bind("<Return>", lambda e: self._add(self.entry.value()))
        link(row, "add", lambda: self._add(self.entry.value()), self.f_ui, ACCENT2).pack(side="left", padx=10)
        self.footer([("done", self.destroy, ACCENT2, "left")])
        self.render()

    def render(self):
        for w in self.list.winfo_children() + self.picks.winfo_children():
            w.destroy()
        if not self.names:
            tk.Label(self.list, text="nothing blocked yet", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x")
        for n in self.names:
            r = tk.Frame(self.list, bg=BG)
            r.pack(fill="x", pady=1)
            tk.Label(r, text=n, bg=BG, fg=FG, font=self.f_ui, width=26, anchor="w").pack(side="left")
            link(r, "remove", lambda n=n: self._remove(n), self.f_small).pack(side="left")
        try:
            open_now = [n for n in visible_apps() if n not in self.names]
        except Exception:
            open_now = []
        row = None
        for i, n in enumerate(open_now[:15]):
            if i % 3 == 0:
                row = tk.Frame(self.picks, bg=BG)
                row.pack(fill="x")
            link(row, "+ " + n[:-4], lambda n=n: self._add(n), self.f_small, ACCENT2).pack(side="left", padx=(0, 14))
        if not open_now:
            tk.Label(self.picks, text="no other apps open", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x")

    def _save(self):
        self.app.set_setting("block_apps", ",".join(self.names))
        self.on_done()
        self.render()

    def _add(self, text):
        for n in parse_app_list(text):
            if n not in self.names:
                self.names.append(n)
        self.entry.set_value("")
        self._save()

    def _remove(self, n):
        self.names.remove(n)
        self._save()


class ScheduleDialog(_Dialog):
    """Scheduled sessions (tag + countdown ready at a set time) and plain reminders."""

    def __init__(self, master, app, on_done):
        super().__init__(master, app, "Schedule")
        self.on_done = on_done
        self.items = parse_schedule(app.setting("schedule"))
        self.caption("At the time, the timer comes forward with the tag and countdown ready. It never starts on its own.")
        self.rows = tk.Frame(self, bg=BG)
        self.rows.pack(fill="x", pady=(4, 0))
        link(self, "+ add a time", self._add, self.f_ui, ACCENT2).pack(anchor="w", pady=(10, 0))
        self.footer([("done", self.destroy, ACCENT2, "left")])
        self.render()

    def render(self):
        for w in self.rows.winfo_children():
            w.destroy()
        if not self.items:
            tk.Label(self.rows, text="nothing scheduled yet", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x")
        tags = self.app.store.tags()
        for i, it in enumerate(self.items):
            r = tk.Frame(self.rows, bg=BG)
            r.pack(fill="x", pady=4)
            for wd in range(7):
                link(r, "MTWTFSS"[wd], lambda i=i, wd=wd: self._toggle_day(i, wd), self.f_ui,
                     ACCENT2 if wd in it["days"] else GRID).pack(side="left", padx=1)
            e = HintEntry(r, self.f_small, "09:30", width=6)
            e.set_value(it["time"])
            e.pack(side="left", padx=(12, 8), ipady=1)
            e.bind("<Return>", lambda ev, i=i, e=e: self._set_time(i, e))
            e.bind("<FocusOut>", lambda ev, i=i, e=e: self._set_time(i, e))
            Choice(r, self.f_small, [(None, "no tag")] + [(t, "#" + t) for t in tags[:6]], it["tag"],
                   lambda v, i=i: self._set(i, "tag", v)).pack(side="left", padx=(0, 8))
            Choice(r, self.f_small, [(0, "reminder"), (25, "25m"), (50, "50m"), (90, "90m")], it["minutes"],
                   lambda v, i=i: self._set(i, "minutes", v)).pack(side="left")
            link(r, "remove", lambda i=i: self._remove(i), self.f_small).pack(side="left", padx=(10, 0))

    def _save(self):
        self.app.set_setting("schedule", json.dumps(self.items))
        self.on_done()

    def _add(self):
        self.items.append(dict(days=[0, 1, 2, 3, 4], time="09:30", tag=None, minutes=50))
        self._save()
        self.render()

    def _remove(self, i):
        del self.items[i]
        self._save()
        self.render()

    def _toggle_day(self, i, wd):
        days = set(self.items[i]["days"]) ^ {wd}
        self.items[i]["days"] = sorted(days)
        self._save()
        self.render()

    def _set(self, i, key, value):
        self.items[i][key] = value
        self._save()

    def _set_time(self, i, entry):
        txt = entry.value().strip().replace(".", ":")
        try:
            hh, mm = (int(v) for v in txt.split(":"))
            assert 0 <= hh < 24 and 0 <= mm < 60
        except (ValueError, AssertionError):
            self.error("Times look like 09:30")
            return
        self.error("")
        self.items[i]["time"] = f"{hh:02d}:{mm:02d}"
        self._save()
