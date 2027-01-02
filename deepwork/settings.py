"""Settings window: every option in one place, applied as soon as you click."""
import json
import os
import tkinter as tk
from datetime import datetime
from tkinter import filedialog

from .config import (FROZEN, BG, PANEL, FG, DIM, GRID, GREEN, RED, ACCENT, ACCENT2, DATA_DIR, APP_VERSION, THEME_CHOICES, THEME_FILE,
                     THEME)
from .util import mix, dur
from .focus import SOUNDS, parse_app_list, visible_apps, parse_schedule, next_due
from .winapi import autostart
from .pages import Page, Window
from .revise import PresetsPage
from .widgets import Choice, link, HintEntry, Card, Switch, Segmented


class SettingsDialog(Window):
    """Settings: categories in a sidebar on the left, the chosen category's options on the right.
    Everything applies as soon as you click."""

    PAGES = ["Timer", "Breaks", "Focus tools", "Progress", "Calendar", "App"]

    SIZE = (580, 512)                    # fits every category (unscaled px; tools/fit_check.py checks it)

    def __init__(self, master, app):
        super().__init__(master, app, "Settings")
        self.withdraw()                                      # build and measure out of sight: no flicking through
        k = app.k
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(body, bg=BG)
        self.sidebar.pack(side="left", anchor="n", padx=(0, int(24 * k)))
        self.content = tk.Frame(body, bg=BG)               # a fixed size: switching categories never moves anything
        self.content.pack(side="left", anchor="n")
        self.content.pack_propagate(False)
        self.inner = tk.Frame(self.content, bg=BG)
        self.inner.pack(fill="x")
        self._items = {}
        for name in self.PAGES:
            item = tk.Canvas(self.sidebar, width=int(178 * k), height=int(32 * k), bg=BG, highlightthickness=0,
                             cursor="hand2")
            item.pack(pady=1)
            item.bind("<Button-1>", lambda e, n=name: self.show(n))
            item.bind("<Enter>", lambda e, n=name: self._draw_item(n, hover=True))
            item.bind("<Leave>", lambda e, n=name: self._draw_item(n))
            self._items[name] = item
        tk.Label(self.sidebar, text=f"DeepTime {APP_VERSION}", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(
            fill="x", padx=int(12 * k), pady=(int(18 * k), 0))
        self.footer([("done", self.destroy, ACCENT2, "left")])
        self.bind("<Return>", lambda e: self.destroy())
        self.page, self._size = None, (int(self.SIZE[0] * k), int(self.SIZE[1] * k))
        self.content.config(width=self._size[0], height=self._size[1])
        self.show(getattr(app, "_settings_page", None) or "Timer")
        self.deiconify()                                     # appear once, already on your last category
        self.after(500, self._hotkey_status)

    # ------------------------------------------------------------------ sidebar
    def _draw_item(self, name, hover=False):
        from .widgets import round_rect
        c, k = self._items[name], self.app.k
        c.delete("all")
        w, h = int(c.cget("width")), int(c.cget("height"))
        on = name == self.page
        if on or hover:
            round_rect(c, 2, 2, w - 2, h - 2, 8 * k, fill=ACCENT if on else mix(FG, BG, 0.88), outline="")
        c.create_text(int(14 * k), h / 2, text=name, anchor="w", font=self.f_ui, fill="#FFFFFF" if on else FG)

    def show(self, name, measure=False):
        """Show one category's options."""
        self.page = name
        if not measure:
            self.app._settings_page = name
        for n in self._items:
            self._draw_item(n)
        for w in self.inner.winfo_children():
            w.destroy()
        for attr in ("block_link", "cal_status", "ics", "sched_link", "sched_status", "theme_note", "restart_link",
                     "theme_row", "hk_status"):
            setattr(self, attr, None)
        self._base = self._col = self.inner
        self._cards, self._rows = [], 0
        getattr(self, "_page_" + name.split()[0].lower())()
        self._refresh_tools()
        k = self.app.k
        for card in self._cards:
            self._card_colours(card.inner)
            for child in card.inner.winfo_children():          # links and status lines: same inset as rows
                if not getattr(child, "_row", False) and child.winfo_manager() == "pack":
                    child.pack_configure(padx=int(14 * k), pady=(int(3 * k), int(7 * k)))
        self.inner.update_idletasks()                        # cards normally size themselves when shown;
        for card in self._cards:                             # fit them to their contents now so the size is right
            card._fit()
        self.inner.update_idletasks()
        w, h = max(self._size[0], self.inner.winfo_reqwidth()), max(self._size[1], self.inner.winfo_reqheight())
        if (w, h) != self._size:
            self._size = (w, h)
            self.content.config(width=w, height=h)
        if name == "App" and not measure:
            self._hotkey_status()

    # ------------------------------------------------------------------ building blocks
    def section(self, title):
        """A grey heading above a rounded card; rows and links go inside the card."""
        k = self.app.k
        tk.Label(self._base, text=title.upper(), bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(
            fill="x", padx=(int(14 * k), 0), pady=(int(10 if self._cards else 0) * k, int(3 * k)))
        card = Card(self._base, k)
        card.pack(fill="x")
        self._cards.append(card)
        self._col, self._rows = card.inner, 0

    def row(self, label, key, options):
        """Label on the left, control on the right: a switch for on/off, a segmented control otherwise."""
        app, k = self.app, self.app.k
        if self._rows:
            sep = tk.Frame(self._col, bg=mix(FG, PANEL, 0.88), height=1)
            sep._row = True
            sep.pack(fill="x", padx=(int(14 * k), 0))
        self._rows += 1
        f = tk.Frame(self._col, bg=PANEL)
        f._row = True
        f.pack(fill="x", padx=int(14 * k), pady=int(4 * k))
        tk.Label(f, text=label, bg=PANEL, fg=FG, font=self.f_ui, anchor="w").pack(side="left")
        if {v for v, _ in options} == {True, False} and all(isinstance(v, bool) for v, _ in options):
            Switch(f, app.setting(key), lambda v, key=key: self._set(key, v), k).pack(side="right")
        else:
            options = [(v, lab[:1].upper() + lab[1:] if isinstance(lab, str) else lab) for v, lab in options]   # sentence case
            seg = Segmented(f, options, app.setting(key), None, self.f_small, k, bg=PANEL)
            seg.on_change = lambda v, key=key, seg=seg: (seg.set(v), self._set(key, v))
            seg.pack(side="right", padx=(int(16 * k), 0))

    def days_row(self, label, key):
        """Seven day letters (M T W T F S S) you can switch on and off."""
        app, k = self.app, self.app.k
        if self._rows:
            sep = tk.Frame(self._col, bg=mix(FG, PANEL, 0.88), height=1)
            sep._row = True
            sep.pack(fill="x", padx=(int(14 * k), 0))
        self._rows += 1
        f = tk.Frame(self._col, bg=PANEL)
        f._row = True
        f.pack(fill="x", padx=int(14 * k), pady=int(4 * k))
        tk.Label(f, text=label, bg=PANEL, fg=FG, font=self.f_ui, anchor="w").pack(side="left")
        box = tk.Frame(f, bg=PANEL)
        box.pack(side="right")
        chosen = {int(ch) for ch in str(app.setting(key) or "") if ch.isdigit()}
        labels = []

        def toggle(wd):
            chosen.symmetric_difference_update({wd})
            self._set(key, "".join(str(d) for d in sorted(chosen)))
            paint()

        def paint():
            for wd, lab in enumerate(labels):
                on = wd in chosen
                lab.config(bg=ACCENT if on else mix(FG, PANEL, 0.86), fg="#FFFFFF" if on else DIM)
        for wd, letter in enumerate("MTWTFSS"):
            lab = tk.Label(box, text=letter, font=self.f_small, width=2, cursor="hand2", padx=2, pady=2)
            lab.pack(side="left", padx=2)
            lab.bind("<Button-1>", lambda e, wd=wd: toggle(wd))
            labels.append(lab)
        paint()

    def line(self):
        f = tk.Frame(self._col, bg=BG)
        f.pack(fill="x", pady=2)
        return f

    # ------------------------------------------------------------------ the categories
    def _page_timer(self):
        self.section("Countdown")
        self.row("Default countdown", "countdown_min", [(25, "25m"), (45, "45m"), (50, "50m"), (60, "60m"), (90, "90m")])
        self.row("Flash when a countdown ends", "flash", [(True, "flash"), (False, "just count on")])
        self.row("Strict countdowns (no pausing)", "strict", [(True, "on"), (False, "off")])
        self.section("Presets  \u00b7  one click starts the timer")
        link(self.line(), "Edit presets", lambda: PresetsPage(self, self.app, self.app.refresh), self.f_ui, ACCENT2).pack(side="left")
        self.section("Focus cycles  \u00b7  countdown, break, repeat")
        self.row("Focus cycles", "cycles", [(True, "on"), (False, "off")])
        self.row("Long break every", "cycle_every", [(3, "3rd"), (4, "4th"), (0, "never")])
        self.row("Long break", "long_break_min", [(10, "10m"), (15, "15m"), (20, "20m"), (30, "30m")])
        self.section("After a session")
        self.row("Rating and note prompt stays", "post_session_s", [(30, "30s"), (45, "45s"), (90, "90s"), (0, "until closed")])

    def _page_breaks(self):
        self.section("Pausing")
        self.row("Ask why you paused", "pause_reasons", [(True, "on"), (False, "off")])
        self.row("Stay on top while paused", "top_when_paused", [(True, "on"), (False, "off")])
        self.section("Breaks")
        self.row("Break length", "break_min",
                 [(5, "5m"), (10, "10m"), (15, "15m"), (30, "30m"), (0, "no limit")])
        self.row("Sound when a break is over", "break_sound", [(True, "on"), (False, "off")])
        self.row("Suggest a break after", "nudge_min", [(60, "1h"), (90, "90m"), (120, "2h"), (0, "never")])

    def _page_focus(self):
        self.section("Focus sounds  \u00b7  play while you focus")
        self.row("Sound", "sound", SOUNDS)
        self.row("Volume", "sound_vol", [("low", "low"), ("medium", "medium"), ("high", "high")])
        self.section("Blocking  \u00b7  minimises chosen apps while you focus")
        self.row("Block apps", "block_on", [(True, "on"), (False, "off")])
        self.block_link = link(self.line(), "", lambda: BlockDialog(self, self.app, self._refresh_tools), self.f_ui, ACCENT2)
        self.block_link.pack(side="left")
        self.section("While a session runs")
        self.row("Switch to mini mode when it starts", "mini_auto", [(True, "on"), (False, "off")])
        self.row("Keep the screen awake", "keep_awake", [(True, "on"), (False, "off")])

    def _page_progress(self):
        self.section("Goals")
        link(self.line(), "Edit goals and deadlines", self._goals, self.f_ui, ACCENT2).pack(side="left")
        self.days_row("Rest days (they don't break a streak)", "rest_days")
        self.section("On the timer")
        self.row("Around the clock", "progress_style", [("day", "24h day ring"), ("ring", "session ring"), ("bar", "bar")])
        self.row("What each subject still needs today", "show_plan", [(True, "on"), (False, "off")])
        self.row("Mention a subject you haven't studied for", "nag_days", [(5, "5 days"), (7, "a week"), (14, "2 weeks"), (0, "never")])
        self.row("Evening summary from", "summary_hour", [(20, "20:00"), (21, "21:00"), (22, "22:00"), (23, "23:00"), (0, "off")])
        self.section("Your usual session  \u00b7  what the ring compares with")
        self.row("Average of your last", "avg_last_n", [(6, "6 sessions"), (10, "10"), (20, "20")])
        self.row("Weighting", "avg_weighting", [("decreasing", "newest counts most"), ("equal", "equal")])
        self.row("Ignore sessions shorter than", "avg_min_min", [(0, "keep all"), (5, "5m"), (10, "10m"), (15, "15m")])
        self.row("Use each subject's own average", "avg_per_tag", [(True, "on"), (False, "off")])

    def _goals(self):
        from .editor import GoalsDialog
        GoalsDialog(self, self.app.store, self.app, on_saved=self.app.refresh)

    def _page_calendar(self):
        self.section("Calendar  \u00b7  lectures and events on your timelines")
        self.cal_status = tk.Label(self._col, text="", bg=BG, fg=DIM, font=self.f_small, anchor="w")
        self.cal_status.pack(fill="x")
        f = self.line()
        self.ics = HintEntry(f, self.f_small, "calendar link (.ics or webcal://)", width=40)
        self.ics.set_value(self.app.setting("ics_url"))
        self.ics.pack(side="left", ipady=3)
        link(f, "Save & refresh", self._save_ics, self.f_small, ACCENT2).pack(side="left", padx=12)
        f = self.line()
        link(f, "Import an .ics file", self._import_file, self.f_small, ACCENT2).pack(side="left", padx=(0, 16))
        link(f, "Clear", self._clear_calendar, self.f_small).pack(side="left")
        self.row("Hide night hours in the week view", "night_hours", [("22-5", "22:00\u201305:00"), ("23-6", "23:00\u201306:00"), ("0-0", "never")])
        self.section("Schedule  \u00b7  reminders and planned sessions")
        self.sched_link = link(self.line(), "", lambda: ScheduleDialog(self, self.app, self._refresh_tools), self.f_ui, ACCENT2)
        self.sched_link.pack(side="left")
        self.sched_status = tk.Label(self._col, text="", bg=BG, fg=DIM, font=self.f_small, anchor="w")
        self.sched_status.pack(fill="x")

    def _page_app(self):
        self.section("Pause / play key  \u00b7  works in any app")
        self.row("Key", "hotkey", [("insert", "Insert"), ("pause", "Pause"), ("scroll", "Scroll Lock"), ("f8", "F8"), ("off", "off")])
        self.hk_status = tk.Label(self._col, text="", bg=BG, fg=DIM, font=self.f_small, anchor="w")
        self.hk_status.pack(fill="x")
        link(self.line(), "Show all keyboard shortcuts", lambda: ShortcutsDialog(self, self.app), self.f_ui,
             ACCENT2).pack(side="left")
        self.section("Look")
        self.row("Theme", "theme", THEME_CHOICES)
        self.theme_row = f = self.line()
        self.theme_note = tk.Label(f, text="", bg=BG, fg=DIM, font=self.f_small)
        self.theme_note.pack(side="left")
        self.restart_link = link(f, "Restart now", self.app.restart, self.f_small, ACCENT2)
        self.row("Mini mode opacity", "mini_alpha", [(1.0, "100%"), (0.92, "92%"), (0.8, "80%"), (0.65, "65%")])
        if FROZEN:                                          # only the built app can start itself
            f = self.line()
            tk.Label(f, text="Start with Windows", bg=PANEL, fg=FG, font=self.f_ui).pack(side="left")
            Switch(f, autostart(), autostart, self.app.k).pack(side="right")
        self.section("Your data  \u00b7  everything stays on this PC, backed up once a day")
        f = self.line()
        link(f, "Open data folder", lambda: os.startfile(DATA_DIR), self.f_ui, ACCENT2).pack(side="left", padx=(0, 18))
        link(f, "Open backups", lambda: os.startfile(DATA_DIR / "backups"), self.f_ui, ACCENT2).pack(side="left", padx=(0, 18))
        link(f, "Restore a backup\u2026", lambda: RestoreDialog(self, self.app), self.f_ui, ACCENT2).pack(side="left")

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

    def _show_if(self, w, show):
        """Status lines with nothing to say take no space."""
        k = self.app.k
        if show and not w.winfo_manager():
            w.pack(fill="x", padx=int(14 * k), pady=(int(3 * k), int(7 * k)))
        elif not show and w.winfo_manager():
            w.pack_forget()

    def _alive(self, name):
        w = getattr(self, name, None)
        return w is not None and w.winfo_exists()

    def _refresh_tools(self):
        """Update the live lines of whichever category is showing."""
        if self._alive("block_link"):
            n = len(parse_app_list(self.app.setting("block_apps")))
            self.block_link.config(text=f"Edit blocked apps ({n})")
        if self._alive("cal_status"):
            n_ev = self.app.store.calendar_count()
            url = self.app.setting("ics_url")
            self.cal_status.config(text=(f"{n_ev} events imported" if n_ev else "No calendar yet") +
                                   ("  \u00b7  refreshed from your link twice a day" if url else ""))
        if self._alive("sched_link"):
            items = parse_schedule(self.app.setting("schedule"))
            self.sched_link.config(text=f"Edit schedule ({len(items)})")
            nxt = next_due(items, datetime.now())
            self.sched_status.config(text=f"Next: {nxt[0]:%a %H:%M}" + (f"  \u00b7  #{nxt[1]['tag']}" if nxt[1]["tag"] else "")
                                     + (f"  \u00b7  {nxt[1]['minutes']}m" if nxt[1]["minutes"] else "  \u00b7  reminder")
                                     if nxt else "")
            self._show_if(self.sched_status, bool(self.sched_status.cget("text")))
        if self._alive("theme_note"):
            changed = self.app.setting("theme") != THEME
            self.theme_note.config(text="Applies after a restart" if changed else "")
            if changed:
                self.restart_link.pack(side="left", padx=10)
            else:
                self.restart_link.pack_forget()
            if not changed and self.theme_row.winfo_manager():
                self.theme_row.pack_forget()
            elif changed and not self.theme_row.winfo_manager():
                self.theme_row.pack(fill="x", padx=int(14 * self.app.k), pady=(int(3 * self.app.k), int(7 * self.app.k)))

    def _cal_done(self, ok, msg):
        if self.winfo_exists():
            self._refresh_tools()
            if self._alive("cal_status"):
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
        if not self._alive("hk_status"):
            return
        hk = self.app.hotkey
        if self.app.setting("hotkey") == "off":
            text, colour = "", DIM                         # the picker already says off
        elif hk is None or hk.ok is None:
            text, colour = "starting…", DIM
        elif hk.ok:
            text, colour = "✓ active: press it in any app to start, pause or resume", GREEN
        else:
            text, colour = "another app is already using this key; pick a different one", RED
        self.hk_status.config(text=text, fg=colour)
        self._show_if(self.hk_status, bool(text))


class BlockDialog(Page):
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
        self.entry = HintEntry(row, self.f_small, "Program name", width=24)
        self.entry.pack(side="left", ipady=2)
        self.entry.bind("<Return>", lambda e: self._add(self.entry.value()))
        link(row, "Add", lambda: self._add(self.entry.value()), self.f_ui, ACCENT2).pack(side="left", padx=10)
        self.footer([("done", self.destroy, ACCENT2, "left")])
        self.render()

    def render(self):
        for w in self.list.winfo_children() + self.picks.winfo_children():
            w.destroy()
        if not self.names:
            tk.Label(self.list, text="Nothing blocked yet", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x")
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


class ScheduleDialog(Page):
    """Scheduled sessions (tag + countdown ready at a set time) and plain reminders."""

    def __init__(self, master, app, on_done):
        super().__init__(master, app, "Schedule")
        self.on_done = on_done
        self.items = parse_schedule(app.setting("schedule"))
        self.caption("At the time, the timer comes forward with the subject and countdown ready. It never starts on its own.")
        self.rows = tk.Frame(self, bg=BG)
        self.rows.pack(fill="x", pady=(4, 0))
        link(self, "+ Add a time", self._add, self.f_ui, ACCENT2).pack(anchor="w", pady=(10, 0))
        self.footer([("done", self.destroy, ACCENT2, "left")])
        self.render()

    def render(self):
        for w in self.rows.winfo_children():
            w.destroy()
        if not self.items:
            tk.Label(self.rows, text="Nothing scheduled yet", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x")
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
            Choice(r, self.f_small, [(None, "No tag")] + [(t, t) for t in tags[:6]], it["tag"],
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



class RestoreDialog(Page):
    """Pick one of the daily backups to go back to. Your current data is kept beside it, never deleted."""

    def __init__(self, master, app):
        super().__init__(master, app, "Restore a backup")
        backups = app.store.healthy_backups()[:14]
        self.caption("Go back to how your data was on one of these days. Your current data is kept as a "
                     "copy in the data folder, and the app restarts.")
        rows = tk.Frame(self, bg=BG)
        rows.pack(fill="x", pady=(6, 0))
        if not backups:
            tk.Label(rows, text="no healthy backups found", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x")
        for b in backups:
            r = tk.Frame(rows, bg=BG)
            r.pack(fill="x", pady=2)
            when = datetime.fromtimestamp(b.stat().st_mtime)
            tk.Label(r, text=f"{when:%A %d %B, %H:%M}", bg=BG, fg=FG, font=self.f_ui, width=28, anchor="w").pack(side="left")
            go = link(r, "Restore", None, self.f_small, ACCENT2)
            go.bind("<Button-1>", lambda e, b=b, g=go: self._restore(b, g))
            go.pack(side="left")
        self._armed = None
        self.footer([])

    def _restore(self, backup, button):
        """Two clicks: the first asks on the spot, the second restores."""
        if self.app.running:
            self.error("Stop the running session first, then restore.")
            return
        if self._armed is not button:
            if self._armed is not None and self._armed.winfo_exists():
                self._armed.config(text="Restore", fg=ACCENT2)
            self._armed = button
            button.base = RED
            button.config(text="Restore this one and restart?", fg=RED)
            return
        self.app.store.restore(backup, label="replaced")
        self.app.restart()


class ShortcutsDialog(Page):
    """Every keyboard shortcut and mini-mode gesture on one sheet (press ? on the timer)."""
    KEYS = [("Space", "Start, pause or resume"), ("B", "Take a break"), ("M", "Mini mode"),
            ("\u2190  \u2192", "Earlier days on the dial"), ("1 \u2013 5", "Rate the session you just finished"),
            ("Ctrl+Z", "Undo stopping a session"), ("F11", "Full screen (or the window\u2019s maximise button)"),
            ("Esc", "Leave full screen, or go back"), ("?", "This list")]
    STATS = [("Ctrl+F", "Search your sessions"), ("Ctrl+Z", "Undo the last change to a session"),
             ("\u2190  \u2192", "Step the calendar"),
             ("\u2191  \u2193", "Scroll (also Page Up, Page Down, Home, End)")]
    MINI = [("Click", "Start, pause or resume"), ("Double-click", "Back to the full window"),
            ("Right-click", "Back to the full window"), ("Drag", "Move it")]

    def __init__(self, master, app):
        super().__init__(master, app, "Keyboard shortcuts")
        hk = app.setting("hotkey")
        keys = list(self.KEYS)
        if hk and hk != "off":
            keys.insert(1, ({"insert": "Insert", "pause": "Pause", "scroll": "Scroll Lock", "f8": "F8"}.get(hk, hk),
                            "Pause or resume from any app"))
        for title, rows in (("On the timer", keys), ("Mini mode", self.MINI), ("In Stats", self.STATS)):
            tk.Label(self, text=title.upper(), bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x", pady=(10, 3))
            for k, what in rows:
                r = tk.Frame(self, bg=BG)
                r.pack(fill="x", pady=1)
                tk.Label(r, text=k, bg=mix(FG, BG, 0.86), fg=FG, font=self.f_small, padx=8, pady=1).pack(side="left")
                tk.Label(r, text=what, bg=BG, fg=FG, font=self.f_small, anchor="w").pack(side="left", padx=(10, 0))
        self.footer([("done", self.destroy, ACCENT2, "left")])
        self.bind("<Escape>", lambda e: self.destroy())



class IdlePrompt(Window):
    """You came back after a while with no keyboard or mouse: was that time focus?"""

    def __init__(self, master, app, away, on_remove):
        super().__init__(master, app, "Still focusing?")
        self.caption(f"There was no keyboard or mouse for {dur(away)} during this session. If you were reading or "
                     "working on paper, keep it. If you were away, make it a pause so your focus stays honest.")
        self.footer([("Make it a pause", lambda: (self.destroy(), on_remove()), ACCENT2, "left"),
                     ("Keep it as focus", self.destroy, DIM, "left")])
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(120000, lambda: self.winfo_exists() and self.destroy())   # unanswered: keep it, quietly
