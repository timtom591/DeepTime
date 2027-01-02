"""Main timer window."""
import atexit
import math
import json
import os
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime, date, timedelta
from pathlib import Path

from .config import (PAUSE_REASONS, ACCENT, APP_VERSION, GAP_THRESHOLD_S, MIN_SESSION_S, DEFAULT_AVG_S,
                     SETTINGS, ICON_PATH, BG, FG, DIM, GREEN, ACCENT2, AMBER, RED, FROZEN, THEME)
try:
    import winsound
except ImportError:
    winsound = None
from .focus import (SoundPlayer, AppBlocker, parse_app_list, parse_schedule, due_items, parse_ics, fetch_ics,
                    badge_metrics, earned_badges)
from .store import Store
from .dial import Ring
from .revise import RATING_NAME, TopicMenu, describe, load_topics, neglected, presets, rag
from .insights import session_segments, segment_counts
from .util import fmt, dur, now_iso, bar_color, pick_font, week_start, deadline_status, mix, is_paper, parse_mark, fmt_mark, for_symbols
from .widgets import link, select, TagMenu, StarRating, Segmented, RoundButton, PillLabel, RoundEntry
from .winapi import style_window, enable_maximize, already_running, enable_dpi_awareness, flash_taskbar, GlobalHotkey, HOTKEYS, pin_topmost, own_window_active, keep_awake, idle_seconds, monitor_heights
from .plan import todays_plan
from .mini import Mini



class DialText:
    """The clock drawn straight onto the dial canvas (no box behind it), with the bits of the
    Label interface the app uses: config(text=, fg=, font=), cget, bind."""

    def __init__(self, canvas, font, fill):
        self.c, self.base, self.small = canvas, font, False
        self.item = canvas.create_text(0, 0, text="", font=font, fill=fill, tags="clock")

    def config(self, **kw):
        opts = {"fill" if k == "fg" else k: v for k, v in kw.items() if k in ("text", "fg", "font")}
        if "font" in opts:
            self.base = opts["font"]
        if "text" in opts or "font" in opts:            # past an hour (or overtime), slightly smaller digits
            text = opts.get("text", self.c.itemcget(self.item, "text"))
            self.small = len(text) > 5
            opts["font"] = (self.base[0], int(self.base[1] * 0.8)) + tuple(self.base[2:]) if self.small else self.base
        self.c.itemconfig(self.item, **opts)

    configure = config

    def cget(self, key):
        return self.c.itemcget(self.item, "fill" if key == "fg" else key)

    def bind(self, seq, fn):
        try:
            self.c.tag_bind(self.item, seq, fn)
        except Exception:                                   # e.g. <MouseWheel>: the dial canvas handles it
            pass


class App(tk.Tk):
    def __init__(self, db_path=None):
        super().__init__()
        style_window(self)
        self.store = Store(db_path, backup=False)
        self.report_callback_exception = self._log_error   # errors are logged, not lost
        if not getattr(self.store, 'healthy', True):        # damaged file: offer a backup first
            self._offer_restore()
        self.title("DeepTime")
        try:
            self.iconbitmap(default=str(ICON_PATH))
        except tk.TclError:
            pass
        self.k = self.winfo_fpixels("1i") / 96          # DPI scale factor
        self.configure(bg=BG, padx=int(44 * self.k), pady=int(22 * self.k))
        self.resizable(False, False)
        self.thin = pick_font(self, "Segoe UI Variable Display Light", "Segoe UI Light", "Segoe UI")
        self.ui = pick_font(self, "Segoe UI Variable Text", "Segoe UI")
        self.f_clock, self.f_ui, self.f_small = (self.thin, 56), (self.ui, 10), (self.ui, 9)

        self.mode = "timer"
        self.planned = self.setting("countdown_min") * 60
        self.running = self.paused = False
        self.elapsed = 0.0
        self.last_sid = None
        self.post_job = None
        self.post_visible = False
        self.stats_win = None
        self.tag_pop = None
        self.mini = None
        self.hotkey, self.hotkey_key = None, None
        self.tag_colour = None
        self._undo, self._undo_job = None, None
        self.avg_for = None
        self.sound, self.blocker = SoundPlayer(), AppBlocker()
        self._notice_job, self._cal_result, self._cal_busy = None, None, False
        self._sched_prev = datetime.now()
        self._block_job = self._minute_job = None
        self._first_job = self.after(700, self._first_run_and_monday)
        self._recover()
        from . import dial
        if dial.PROBLEM:                                   # the smooth ring fell back: say so in errors.log
            self._log_error(RuntimeError, RuntimeError(dial.PROBLEM), None)
        self.store.undo_pause_sleep_repair()              # sleep isn't pause: put back what v3.37 moved
        self.after(1500, self._check_hotkey)                 # tell the user if another app owns the key
        # the maximise button (and double-clicking the title bar) goes full screen
        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<Left>", lambda e: self._dial_key(e, -1), add="+")    # ‹ › through earlier days on the dial
        self.bind("<Right>", lambda e: self._dial_key(e, 1), add="+")
        for ms in (400, 1600):
            self.after(ms, lambda: enable_maximize(self))
        if self.setting("theme") != THEME:                   # e.g. after the theme file was changed directly
            self.set_setting("theme", THEME)
        self.after_idle(self._layout_dial)
        self._backup_day = date.today()

        # mode switch + stats
        self.full, self.bar_scale = False, 1.0
        self.top_pad = tk.Frame(self, bg=BG, height=1)        # pushes everything down in full screen
        self.top_pad.pack()
        row = tk.Frame(self, bg=BG)
        row.pack()
        self.seg = Segmented(row, [("timer", "Timer"), ("countdown", "Countdown")], "timer", self._set_mode,
                             self.f_small, self.k)
        self.seg.pack(side="left", padx=(0, 14))
        link(row, "Stats", self._open_stats, self.f_small).pack(side="left", padx=8)
        link(row, "Mini", self.enter_mini, self.f_small).pack(side="left", padx=8)
        link(row, "Settings", self._open_settings, self.f_small).pack(side="left", padx=8)
        # full screen comes from the window's maximise button (or F11); this link only shows in full screen,
        # where there is no title bar, as a visible way back
        self.full_link = link(row, "Exit full screen", self.toggle_fullscreen, self.f_small)

        # clock + progress pill
        self.f_clock = (self.thin, self._clock_size())
        self.dial = tk.Canvas(self, bg=BG, highlightthickness=0)    # the clock, inside a progress ring
        self.dial.pack(pady=(8, 0))
        self.clock = DialText(self.dial, self.f_clock, FG)       # drawn on the dial: nothing covers the ring
        self.clock_item = self.clock.item
        self.clock.bind("<MouseWheel>", lambda e: self._adjust(1 if e.delta > 0 else -1))
        self.dial.bind("<MouseWheel>", lambda e: self._adjust(1 if e.delta > 0 else -1))
        self.ring_box = (0, 0, 0, 0)
        self.bar = tk.Canvas(self, bg=BG, highlightthickness=0, width=int(240 * self.k), height=int(26 * self.k))
        self.pause_lbl = tk.Label(self, bg=BG, fg=AMBER, font=self.f_small)   # "break 4:12 left" while paused
        self.cur_pause = 0.0
        self.break_s, self._break_alerted, self.on_break, self._pending_break = None, False, False, None
        self.cycle_n, self.cycle_start, self.cycle_len, self._cycle_pending = 0, 0.0, 0.0, False
        self._nudged, self._stop_armed, self.overtime = False, 0.0, False
        self.break_row = tk.Frame(self, bg=BG)                  # 5m 10m 15m 30m no limit, while paused
        self.break_links = {}
        for m in (5, 10, 15, 30, 0):
            b = link(self.break_row, f"{m}m" if m else "no limit", lambda m=m: self._set_break(m), self.f_small)
            b.pack(side="left", padx=6)
            self.break_links[m] = b

        # countdown length
        self.len_row = tk.Frame(self, bg=BG)
        link(self.len_row, "−", lambda: self._adjust(-1), self.f_small).pack(side="left", padx=7)
        self.presets = {}
        for mins in (25, 50, 90):
            p = link(self.len_row, str(mins), lambda mins=mins: self._set_len(mins), self.f_small)
            p.pack(side="left", padx=7)
            self.presets[mins] = p
        link(self.len_row, "+", lambda: self._adjust(1), self.f_small).pack(side="left", padx=7)
        self.q_row = tk.Frame(self, bg=BG)                    # exam practice: the same countdown, split into questions
        link(self.q_row, "\u2212", lambda: self._set_questions(-1), self.f_small).pack(side="left", padx=7)
        self.q_lbl = tk.Label(self.q_row, bg=BG, fg=DIM, font=self.f_small)
        self.q_lbl.pack(side="left", padx=2)
        link(self.q_row, "+", lambda: self._set_questions(1), self.f_small).pack(side="left", padx=7)

        # tag
        saved = self.store.get("current_tag") or None
        self.cur_tag = saved if saved in self.store.tags() else None
        self.tag_lbl = PillLabel(self, self.f_ui, self.k)
        self.tag_lbl.pack(pady=(10, 0))
        self.tag_lbl.bind("<Button-1>", lambda e: self._tag_menu())
        self.tag_lbl.bind("<Enter>", lambda e: self.tag_lbl.config(highlightbackground="#3A3A3A"))
        self.tag_lbl.bind("<Leave>", lambda e: self.tag_lbl.config(highlightbackground="#262626"))
        self.topic_lbl = link(self, "", self._topic_menu, self.f_small)   # the topic you're on (subjects with topics)
        self.cur_topic = int(self.store.get("current_topic") or 0) or None
        self._best_stretch = 0.0                          # the longest unbroken stretch in today's earlier sessions
        self.nag_lbl = link(self, "", self._nag_pick, self.f_small)       # a subject you haven't studied lately
        self.preset_row = tk.Frame(self, bg=BG)                           # one-click starts
        self._preset_key = None
        self.dl_lbl = tk.Label(self, bg=BG, fg=DIM, font=self.f_small)   # deadline progress for the tag
        self.today_row = tk.Frame(self, bg=BG)                              # today's plan
        self._show_tag()

        # session note, writable before you start (Enter starts the session) and while it runs
        self.plan = RoundEntry(self, self.f_small, "What are you working on?", 34, self.k)
        self.plan.pack(pady=(10, 0), ipady=3)
        self.plan.bind("<Return>", lambda e: self._plan_return())
        self.plan.bind("<Escape>", lambda e: (self.focus_set(), "break")[1])

        # controls
        ctl = tk.Frame(self, bg=BG)
        ctl.pack(pady=(12, 0))
        self.ctl = ctl
        self.start_btn = RoundButton(ctl, "start", self._toggle, self.f_small, self.k)
        self.start_btn.pack(side="left", padx=10)
        self.stop_btn = RoundButton(ctl, "stop", lambda: self._stop("manual"), self.f_small, self.k)
        self.undo_btn = RoundButton(ctl, "undo", self._undo_stop, self.f_small, self.k)
        self.break_btn = RoundButton(ctl, "break", self._start_break, self.f_small, self.k)   # a timed break (B)
        self.notice_lbl = tk.Label(self, bg=BG, fg=ACCENT2, font=self.f_small, wraplength=int(330 * self.k))
        self.cal_lbl = tk.Label(self, bg=BG, fg=DIM, font=self.f_small)   # now / next from your calendar

        # totals, or the post-session rating + note
        self.bottom = tk.Label(self, bg=BG, fg=DIM, font=self.f_small)
        self.bottom.pack(pady=(14, 0))
        self.post = tk.Frame(self, bg=BG)
        self.post_sum = tk.Label(self.post, bg=BG, fg=FG, font=self.f_small,
                                 wraplength=int(340 * self.k))                # how the session went
        self.post_sum.pack(pady=(0, 8))
        rr = tk.Frame(self.post, bg=BG)
        rr.pack()
        tk.Label(rr, text="Focus", bg=BG, fg=DIM, font=self.f_small).pack(side="left", padx=(0, 10))
        self.stars = StarRating(rr, self.k, on_change=self._rate, size=17)
        self.stars.pack(side="left")
        self.note = RoundEntry(self.post, self.f_small, "What did you get done?", 34, self.k)
        self.note.pack(pady=(8, 0), ipady=3)
        self.note.bind("<FocusIn>", self._note_focus_in, add="+")
        self.note.bind("<FocusOut>", self._note_focus_out, add="+")
        self.note.bind("<Return>", lambda e: self._save_note())
        self.note.bind("<Escape>", lambda e: (self._end_post(), "break")[1])
        # the note saves itself as you type (and when you click away or close the app): no Enter needed
        self.note.bind("<KeyRelease>", lambda e: self._schedule_note_save(), add="+")
        self.note.bind("<FocusOut>", lambda e: self._autosave_note(), add="+")
        self.conf_row = tk.Frame(self.post, bg=BG)            # how you feel about the topic now: red, amber, green
        self.conf_lbl = tk.Label(self.conf_row, bg=BG, fg=DIM, font=self.f_small)
        self.conf_lbl.pack(side="left", padx=(0, 8))
        self.conf = {}
        for n, name in RATING_NAME.items():
            self.conf[n] = link(self.conf_row, "\u25cf " + name, lambda n=n: self._confident(n), self.f_small)
            self.conf[n].pack(side="left", padx=5)
        self.fin_row = tk.Frame(self.post, bg=BG)             # did you do what you set out to?
        tk.Label(self.fin_row, text="Finished it?", bg=BG, fg=DIM, font=self.f_small).pack(side="left", padx=(0, 8))
        self.fin = {}
        for v, name in ((1, "yes"), (0, "not yet")):
            self.fin[v] = link(self.fin_row, name, lambda v=v: self._finished(v), self.f_small)
            self.fin[v].pack(side="left", padx=5)
        self._had_plan = False
        self.mark_row = tk.Frame(self.post, bg=BG)            # only when the note sounds like a paper, mock or exam
        tk.Label(self.mark_row, text="Mark", bg=BG, fg=DIM, font=self.f_small).pack(side="left", padx=(0, 10))
        self.mark = RoundEntry(self.mark_row, self.f_small, "e.g. 34/50 or 68%", 18, self.k)
        self.mark.pack(side="left", ipady=3)
        self.mark.bind("<FocusIn>", self._note_focus_in, add="+")
        self.mark.bind("<FocusOut>", self._note_focus_out, add="+")
        self.mark.bind("<FocusOut>", lambda e: self._save_mark(), add="+")
        self.mark.bind("<KeyRelease>", lambda e: self._schedule_mark_save(), add="+")
        self.mark.bind("<Return>", lambda e: self._save_note())
        self.mark.bind("<Escape>", lambda e: (self._end_post(), "break")[1])
        self.note.bind("<KeyRelease>", lambda e: self._show_mark(), add="+")
        self._mark_job, self.saved_mark = None, None
        self.post_saved = tk.Label(self.post, text="", bg=BG, fg=DIM, font=self.f_small)
        self.post_saved.pack(pady=(4, 0))
        self._note_job = None
        self.saved_note = None

        # keys and window events
        self.bind("<space>", lambda e: self._key(self._toggle))
        self.bind("m", lambda e: self._key(self.enter_mini))
        self.bind("<Control-z>", lambda e: self._key(self._undo_stop))
        self.bind("<Escape>", lambda e: self._key(self._escape))      # leaves full screen first
        self.bind("<F11>", lambda e: self.toggle_fullscreen())
        self.bind("<question>", lambda e: self._key(self._shortcuts))      # ? : every shortcut on one sheet
        self.bind("b", lambda e: self._key(self._start_break))
        for d in "12345":
            self.bind(d, lambda e, d=d: self._key(lambda: self._rate(int(d))))
        self.bind("<Button-1>", self._click_away, add="+")
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.protocol("WM_SAVE_YOURSELF", self._on_shutdown)   # Windows log-off / restart / shutdown
        self._apply_hotkey()
        self._new_badges()                        # remember badges you already have
        self._block_job = self.after(4000, self._block_tick)
        self._minute_job = self.after(1500, self._minute_tick)
        atexit.register(self._finish_quietly)
        self.refresh()

    # ------------------------------------------------------------ helpers
    def _key(self, fn):
        """Run a keyboard shortcut unless the user is typing or a menu is open."""
        try:
            f = self.focus_get()
        except Exception:
            f = None
        if isinstance(f, tk.Entry) or (self.tag_pop is not None and self.tag_pop.winfo_exists()):
            return
        fn()

    def _click_away(self, e):
        """Clicking anywhere else in the window takes the cursor out of a text box."""
        try:
            f = self.focus_get()
            if isinstance(f, tk.Entry) and e.widget is not f:
                self.focus_set()
        except Exception:
            pass

    def _open_stats(self):
        if self.stats_win is not None and self.stats_win.winfo_exists():
            self.stats_win.reload()
            self.stats_win.lift()
        else:
            from .stats import Stats
        self.stats_win = Stats(self)

    def _refresh_stats(self):
        if self.stats_win is not None and self.stats_win.winfo_exists():
            self.stats_win.reload()

    # ------------------------------------------------------------ tags
    def _show_tag(self):
        colour = self.store.tag_colors().get(self.cur_tag) or FG
        self.tag_lbl.config(text=f"●  {self.cur_tag}" if self.cur_tag else "+  Add subject",
                            fg=colour if self.cur_tag else DIM)
        self.tag_colour = colour if self.cur_tag else None
        self._show_topic()
        self._show_deadline()
        self._show_today_plan()
        self._show_nag()

    def _under_tag(self, *lines):
        """The lowest of these lines that is showing, or the tag itself: what the next line goes under."""
        return next((w for w in lines if w.winfo_manager()), self.tag_lbl)

    # ---- topics
    def _show_topic(self):
        """Under the tag: the topic you're on, for subjects that have topics."""
        topics = {t.id: t for t in load_topics(self.store, self.cur_tag)} if self.cur_tag else {}
        t = topics.get(self.cur_topic)
        if t is None:
            self.cur_topic = None
        if not topics:
            self.topic_lbl.pack_forget()
            return
        self.topic_lbl.base = rag(t.rating) if t else DIM
        self.topic_lbl.config(text=f"\u25cf  {t.name[:44]}" if t else "+  topic", fg=self.topic_lbl.base)
        self.topic_lbl.pack(after=self.tag_lbl, pady=(4, 0))

    def _topic_menu(self):
        open_now = TagMenu._open(self)
        if isinstance(open_now, TopicMenu):
            open_now.destroy()
            return
        TopicMenu(self.topic_lbl, self, self._set_topic)

    def _set_topic(self, tid):
        self.cur_topic = tid
        self.store.set("current_topic", str(tid or ""))
        if self.post_visible and self.last_sid:            # the session just finished was about this
            self.store.update(self.last_sid, topic_id=tid)
            self._show_extras()
            self._refresh_stats()
        self._show_topic()

    # ---- after a session: the topic's rating, and whether you finished
    def _show_extras(self):
        t = next((t for t in load_topics(self.store, self.cur_tag) if t.id == self.cur_topic), None) if self.cur_topic else None
        if t is None:
            self.conf_row.pack_forget()
        else:
            self.conf_lbl.config(text=f"{t.name[:26]} now:")
            for n, w in self.conf.items():
                w.base = rag(n) if n == t.rating else mix(rag(n), BG, 0.5)
                w.config(fg=w.base)
            self.conf_row.pack(after=self.stars.master, pady=(8, 0))
        if self._had_plan:
            self.fin_row.pack(after=self.conf_row if t else self.stars.master, pady=(8, 0))
        else:
            self.fin_row.pack_forget()

    def _confident(self, n):
        self.store.rate_topic(self.cur_topic, n)
        self._show_extras()
        self._show_topic()
        self._refresh_stats()
        self._arm_post_timer()

    def _finished(self, v):
        if self.post_visible and self.last_sid:
            self.store.update(self.last_sid, finished=v)
            for n, w in self.fin.items():
                select(w, n == v)
            self._refresh_stats()
            self._arm_post_timer()

    # ---- presets: one click sets everything and starts
    def _show_presets(self):
        items = presets(self)[:3] if not self.running and not self.post_visible else []
        if not items:
            self.preset_row.pack_forget()
            return
        key = json.dumps(items)
        if key != self._preset_key:                        # rebuild only when they changed
            self._preset_key = key
            for w in self.preset_row.winfo_children():
                w.destroy()
            colours = self.store.tag_colors()
            for p in items:
                link(self.preset_row, describe(p).replace("  \u00b7  ", " \u00b7 "), lambda p=p: self._start_preset(p), self.f_small,
                     colours.get(p.get("tag")) or ACCENT2).pack(side="left", padx=8)
        self.preset_row.pack(before=self.ctl, pady=(10, 0))

    def _start_preset(self, p):
        if self.running:
            return
        if p.get("tag"):
            self._choose_tag(p["tag"])
        self.mode = "countdown" if p.get("mode") == "countdown" else "timer"
        if self.mode == "countdown":
            self.planned = max(5, min(240, int(p.get("mins") or 50))) * 60
            self.set_setting("questions", int(p.get("q") or 0))
        self.refresh()
        self._toggle()

    # ---- a subject you haven't studied lately
    def _show_nag(self):
        after = getattr(self, "post_visible", False)
        if after or self.compact:                            # the card needs the room, or the screen is small
            for w in (self.dl_lbl, self.nag_lbl) + ((self.today_row, self.len_row, self.q_row) if after else ()):
                w.pack_forget()
            if self.compact and hasattr(self, "bottom"):
                self.bottom.pack_forget()
            if after and self.compact and self.dial.winfo_manager():      # the card takes the dial's place for now
                self._dial_pack = {o: v for o, v in self.dial.pack_info().items() if o != "in"}
                self.dial.pack_forget()
            return
        days, self._nag = self.setting("nag_days"), None
        if days and not self.running:
            watch = {t for (t, period) in self.store.goals() if t and period == "week"}
            watch |= {t for t, d in self.store.deadlines().items() if d[1] >= date.today()}
            watch |= {t.tag for t in load_topics(self.store)}
            self._nag = neglected(self.store.last_studied(), watch & set(self.store.tags()), date.today(), days)
        if self._nag is None or self._nag[0] == self.cur_tag:
            self.nag_lbl.pack_forget()
            return
        self.nag_lbl.config(text=f"{self._nag[0]}: {self._nag[1]} days since you last studied it")
        self.nag_lbl.pack(after=self._under_tag(self.today_row, self.dl_lbl, self.topic_lbl), pady=(6, 0))

    def _nag_pick(self):
        if self._nag:
            self._choose_tag(self._nag[0])

    def _today_report(self):
        from .report import TodayReport
        TodayReport(self)

    def _warm_up(self):
        """A moment after start: load what Stats and Settings need in the background, so they open at once. Then the
        daily backup, which doesn't have to hold up the window."""
        def load():
            import importlib
            for name in ("stats", "settings", "report"):
                importlib.import_module("deepwork." + name)
        threading.Thread(target=load, daemon=True).start()
        self.after(3000, self.store.daily_backup)

    def _evening(self):
        """Once a day, in the evening: today's total and how it compares, as one quiet line."""
        hour, now = self.setting("summary_hour"), datetime.now()
        today = now.date()
        if not hour or self.running or now.hour < hour or self.store.get("summary_day") == today.isoformat():
            return
        by = {}
        for x in self.store.sessions():
            by[x[0].date()] = by.get(x[0].date(), 0) + x[1]
        total = by.get(today, 0)
        if total < 60:
            return
        self.store.set("summary_day", today.isoformat())
        past = [v for d, v in sorted(by.items()) if v >= 60 and d < today][-7:]
        diff = total - sum(past) / len(past) if past else 0
        self.notice(f"Today {dur(total)}" + (f"  \u00b7  {dur(abs(diff))} {'above' if diff > 0 else 'below'} your usual day"
                                             if abs(diff) >= 60 else "") + "  \u00b7  see the report", 3600, self._today_report)

    def _show_deadline(self):
        """Under the tag: what is left of its deadline target, if it has one."""
        all_dl = self.store.deadlines()
        tag, dl = self.cur_tag, all_dl.get(self.cur_tag) if self.cur_tag else None
        if not dl:                                          # no deadline for this tag: show the nearest one coming up
            upcoming = [(d[1], t, d) for t, d in all_dl.items() if d[1] >= date.today()
                        and self.store.total(d[2].isoformat(), t) < d[0]]
            if upcoming:
                _, tag, dl = min(upcoming)
        if not dl:
            self.dl_lbl.pack_forget()
            return
        target, due, since = dl
        done = self.store.total(since.isoformat(), tag)
        st = deadline_status(done, target, date.today(), due)
        who = "" if tag == self.cur_tag else f"{tag} "
        if st["state"] == "done":
            text = f"{who}Deadline target met  \u00b7  {dur(done)} of {dur(target)}"
        elif st["state"] == "overdue":
            text = f"{who}Due date passed  \u00b7  {dur(done)} of {dur(target)}"
        else:
            days = st["days_left"]
            text = ((f"{who}due in {days} day{'s' * (days != 1)}  \u00b7  " if who else "")
                    + f"{dur(st['left'])} to go  \u00b7  " + ("" if who else f"{days} days left  \u00b7  ")
                    + f"{dur(st['per_day'])} a day")
            text = text[:1].upper() + text[1:]
        self.dl_lbl.config(text=text)
        self.dl_lbl.pack(after=self._under_tag(self.topic_lbl), pady=(4, 0))

    def _tag_menu(self):
        if self.tag_pop is not None and self.tag_pop.winfo_exists():
            self.tag_pop.destroy()
            self.tag_pop = None
            return
        self.tag_pop = TagMenu(self, self.store, self.f_ui, self.f_small, self.cur_tag, self._choose_tag,
                               anchor=self.tag_lbl, editable=True, on_changed=self._tag_changed)

    def _choose_tag(self, name):
        self.tag_pop = None
        self.cur_tag = name
        self.store.set("current_tag", name or "")
        if self.post_visible and self.last_sid:      # retag the session just finished
            self.store.update(self.last_sid, label=name)
            self._refresh_stats()
        self._show_tag()
        if self.post_visible and self.last_sid:      # a topic belongs to one subject
            self.store.update(self.last_sid, topic_id=self.cur_topic)
            self._show_extras()

    def _tag_changed(self, old, new):
        if self.cur_tag == old:
            self.cur_tag = new
            self.store.set("current_tag", new or "")
            self._show_tag()
        self._refresh_stats()

    # ------------------------------------------------------------ display
    def _usual_text(self, f):
        """Under the ring while you work: how far into your usual session, and from five minutes on, how long since you
        last paused. (Short: the line is only as wide as the ring.)"""
        run = self.stretch
        if run >= 900 and run > max(self.longest, self._best_stretch):
            return f"{dur(run)} unbroken  \u00b7  your best today"
        if run >= 300:
            return f"{f * 100:.0f}% of {dur(self.avg)}  \u00b7  {dur(run)} unbroken"
        return f"{f * 100:.0f}% of your usual {dur(self.avg)}"

    def _totals_text(self):
        t, g = date.today(), self.store.goals()
        live = self.elapsed if self.running else 0           # the session in progress counts too

        def short(secs):                                   # 5h, 1h30, 45m
            h, m = divmod(int(round(secs / 60)), 60)
            return f"{h}h" if h and not m else f"{h}h {m:02d}m" if h else f"{m}m"

        def part(name, secs, goal):
            s = f"{name}  {dur(secs)}"
            if goal:
                s += f" of {short(goal)}" + ("  ✓" if secs >= goal else "")
            return s
        week = part("This week", self.store.total(week_start(t).isoformat()) + live, g.get(("", "week")))
        if not self.running and self.setting("progress_style") == "day" and ("", "day") in g:
            return week                                      # today is under the dial already
        return "     ".join([part("Today", self.store.total(t.isoformat()) + live, g.get(("", "day"))), week])

    def refresh(self):
        self.seg.set(self.mode)
        for mins, p in self.presets.items():
            select(p, self.planned == mins * 60)
        if self.mode == "countdown" and not self.running and not getattr(self, "post_visible", False):
            self.len_row.pack(after=self.dial)
            n = self.setting("questions")
            self.q_lbl.config(text=f"{n} questions  \u00b7  {dur(self.planned / n)} each" if n >= 2 else "split into questions",
                              fg=FG if n >= 2 else DIM)
            (self.q_row.pack_forget if self.setting("cycles") else lambda: self.q_row.pack(after=self.len_row, pady=(4, 0)))()
        else:
            self.len_row.pack_forget()
            self.q_row.pack_forget()
        if not self.running:
            self._hide_progress()
            self.clock.config(fg=FG, text=fmt(self.planned) if self.mode == "countdown" else "00:00")
            self.start_btn.config(text="start")
            self.stop_btn.pack_forget()
        if not self.post_visible:
            text = self._totals_text()
            self.bottom.config(text=text, font=for_symbols(self.f_small, text))
        self._show_deadline()
        self._show_today_plan()
        self._show_nag()
        self._show_presets()
        if self.mini is not None and self.mini.winfo_exists():
            self.mini.draw()

    def _set_mode(self, m):
        if not self.running:
            self.mode = m
            self.refresh()

    def _set_len(self, mins):
        if not self.running:
            self.planned = mins * 60
            self.refresh()

    def _set_questions(self, step):
        """Exam practice: off, then 2 to 12 questions."""
        n = self.setting("questions")
        n = (2 if n < 2 else min(12, n + 1)) if step > 0 else (0 if n <= 2 else n - 1)
        self.set_setting("questions", n)
        self.refresh()

    def question_now(self):
        """(question, of how many, seconds left on it) while a countdown split into questions runs, else None."""
        n = self.setting("questions")
        if n < 2 or not (self.running and self.mode == "countdown" and self.planned) or self.overtime or self.setting("cycles"):
            return None
        each = self.planned / n
        q = min(n - 1, int(self.elapsed / each))
        return q + 1, n, max(0.0, (q + 1) * each - self.elapsed)

    def _next_question(self):
        """Time for the next question: say so once."""
        now = self.question_now()
        if now is None or self.paused:
            return
        q, n, _ = now
        if q > getattr(self, "_question", 1):
            self.notice(f"Question {q} of {n}  \u00b7  {dur(self.planned / n)} for this one", 12)
            if self.setting("flash"):
                flash_taskbar(self)
        self._question = q

    def _adjust(self, step):
        if not self.running and self.mode == "countdown":
            self.planned = min(max(5 * 60, self.planned + step * 300), 4 * 3600)
            self.refresh()

    # ------------------------------------------------------------ session lifecycle (in memory until stop)
    def _toggle(self):
        self.focus_set()
        if not self.running:
            self._clear_undo()
            self._end_post()
            now = datetime.now()
            self.running, self.paused = True, False
            self.start_dt = self.last = now
            self.dial_day = None
            self._idle = None                             # idle detection starts fresh with each session                          # a new session: the dial comes back to today
            self.last_mono = time.monotonic()
            self.elapsed = self.paused_s = self.gap_s = 0.0
            self.stretch = self.longest = 0.0
            self.pauses = 0
            self.pause_log, self._reason, self._reason_ts = [], None, None    # why you paused (optional)
            self._question = 1
            self._best_stretch = self.store.best_stretch(date.today())
            self.overtime = False                       # countdown passed zero
            self.cycle_n, self.cycle_start, self.cycle_len = 0, 0.0, self.planned   # focus cycles
            self._cycle_pending, self._nudged, self._stop_armed = False, False, 0.0
            self.ev = [(now_iso(now), "start", 0.0, None)]
            self._compute_avg()
            self._show_progress()
            self._draw_bar()
            self.start_btn.config(text="pause")
            self.stop_btn.pack(side="left", padx=10)
            self.refresh()
            if self.setting("mini_auto") and self.mini is None:
                self.enter_mini()
            self._focus_changed()
            self._tick()
        else:
            if not self.paused and self._locked():
                self.notice("strict mode: no pauses until this countdown ends")
                self._pending_break = None
                return
            if self.paused and self._cycle_pending:      # resuming after a cycle's break
                self._next_cycle()
            self.paused = not self.paused
            self._nudged = False
            if self.paused:
                self.pauses += 1
                self._reason, self._reason_ts = None, now_iso()
                self.longest, self.stretch = max(self.longest, self.stretch), 0.0
            # a pause event's value is the planned break in seconds (0 = break with no limit); None = plain pause
            self.ev.append((now_iso(), "pause" if self.paused else "resume", round(self.elapsed, 3),
                            self._pending_break if self.paused else None))
            self.clock.config(fg=DIM if self.paused else self._clock_fg())
            self.start_btn.config(text="resume" if self.paused else "pause")
            self._apply_topmost()
            if not self.paused and self._break_alerted and self._notice_job:   # resumed: the break notice has done its job
                self.after_cancel(self._notice_job)
                self._hide_notice()
            if not self.paused:                        # resumed: the pause's awake time counts (never sleep)
                self._log_reason()
                self.paused_s += self.cur_pause
            self.cur_pause = 0.0
            self.on_break = self.paused and self._pending_break is not None
            self.break_s = (self._pending_break or None) if self.on_break else None
            self._pending_break = None
            self._break_alerted = False
            self._show_pause()
            self._draw_ring()
            self._focus_changed()

    def _check_idle(self, now):
        """While you focus: notice when you have been away (no keyboard or mouse) for a while, and when you
        come back ask whether that time was really focus."""
        lim = (self.setting("idle_min") or 0) * 60
        if not lim or not self.running or self.paused or self.on_break:
            self._idle = None
            return
        idle = idle_seconds()
        st = getattr(self, "_idle", None)
        if st is None and idle >= lim:                       # away since (now - idle), but never before the start
            t0 = max(now - timedelta(seconds=idle), self.start_dt)
            self._idle = {"t0": t0, "e0": max(0.0, self.elapsed - (now - t0).total_seconds())}
        elif st is not None and idle < 5:                    # back: how long, and was it focus?
            self._idle = None
            st["t1"], st["e1"] = now - timedelta(seconds=idle), self.elapsed - idle
            away = st["e1"] - st["e0"]
            if away >= lim * 0.9:
                from .settings import IdlePrompt
                IdlePrompt(self, self, away, lambda: self._remove_idle(st))

    def _remove_idle(self, st):
        """Turn the time you were away into a pause: focus goes down, pause goes up, the timeline shows it."""
        if not self.running or not self.ev:
            return
        away = max(0.0, st["e1"] - st["e0"])
        if away <= 0:
            return
        self.elapsed = max(0.0, self.elapsed - away)
        self.paused_s += away
        self.pauses += 1
        t1 = now_iso(st["t1"])
        moved = []
        for ts, kind, el, val in self.ev:                    # anything after you came back shifts back too
            moved.append((ts, kind, round(el - away, 3) if ts > t1 and el is not None else el, val))
        moved += [(now_iso(st["t0"]), "pause", round(st["e0"], 3), None), (t1, "resume", round(st["e0"], 3), None)]
        self.ev = sorted(moved, key=lambda e: e[0])
        if self.mode == "countdown" and self.planned and self.elapsed < self.planned:
            self.overtime = False
        self.notice(f"{dur(away)} away moved from focus to pause", 6)
        self._draw_ring()

    def _milestones(self):
        """A quiet celebration the first time you pass a total or have a long day (each shows once)."""
        seen = self.store.get("milestones")
        total = self.store.total("1970-01-01")
        best_day = max((secs for _, secs in self.store.c.execute(
            "SELECT substr(start_ts, 1, 10), SUM(duration_s) FROM sessions WHERE status = 'done' "
            "GROUP BY substr(start_ts, 1, 10)")), default=0) or 0
        reached = [f"h{h}" for h in (10, 25, 50, 100, 250, 500, 1000) if total >= h * 3600]
        reached += [f"d{h}" for h in (4, 6, 8) if best_day >= h * 3600]
        if seen is None:                                     # first run: what you had already reached isn't news
            self.store.set("milestones", ",".join(reached))
            return
        new = [m for m in reached if m not in set(seen.split(","))]
        if not new:
            return
        self.store.set("milestones", ",".join(sorted(set(seen.split(",")) | set(new) - {""})))
        m = max(new, key=lambda k: (k[0] == "h", int(k[1:])))
        text = (f"\U0001F389  {m[1:]} hours of focus in total" if m[0] == "h"
                else f"\U0001F389  Your first {m[1:]}-hour day")
        self.after(1500, lambda: self.notice(text, 8))

    def _sync_awake(self):
        """Keep the screen awake only while you focus, if Settings says so."""
        want = bool(self.running and not self.paused and self.setting("keep_awake"))
        if want != getattr(self, "_awake", False):
            keep_awake(want)
            self._awake = want

    def _tick(self):
        self._sync_awake()
        if not self.running:
            return
        now = datetime.now()
        mono = time.monotonic()
        # time passes by the monotonic clock: changing the PC clock (or clocks going forward/back) never
        # adds or removes focus. A long jump is the PC having slept.
        dt = mono - getattr(self, "last_mono", mono)
        self.last, self.last_mono = now, mono
        if dt < 0:
            dt = 0.0
        self._check_idle(now)
        if dt > GAP_THRESHOLD_S:                       # the PC slept: never counts as focus or as pause
            self.gap_s += dt
            self.ev.append((now_iso(now), "gap", round(self.elapsed, 3), round(dt, 1)))
        elif self.paused:
            self.cur_pause += dt
            if self.break_s and not self._break_alerted and self.cur_pause >= self.break_s:
                self._break_over()
            if self.setting("top_when_paused") and int(self.cur_pause) % 2 == 0:   # every 2 s: stay on top
                target = self.mini if self.mini is not None and self.mini.winfo_exists() else self
                if own_window_active(target):          # you're using stats or settings: don't cover them
                    target.attributes("-topmost", False)
                else:
                    target.attributes("-topmost", True)
                    pin_topmost(target)
        else:
            self.elapsed += dt
            self.stretch += dt
        self._draw_bar()
        self._next_question()
        if self.mode == "countdown":
            left = self.planned - self.elapsed
            if left > 0:
                self.clock.config(text=fmt(left + 0.999))
            elif self.setting("cycles") and not self.overtime:
                if not self.paused:                     # focus cycles: the break starts by itself
                    self._cycle_done()
                self.clock.config(text="00:00")
            else:                                   # keep going: count overtime until you stop
                if not self.overtime:
                    self.overtime = True
                    self._countdown_alert()
                self.clock.config(text="+" + fmt(-left))
        elif (self.setting("nudge_min") and not self.paused and not self._nudged
              and self.stretch >= self.setting("nudge_min") * 60):
            self._nudged = True                         # timer mode: a gentle suggestion, once per stretch
            self.notice(f"{dur(self.stretch)} without a break  ·  a 5-minute break? (B)", 30)
            self.clock.config(text=fmt(self.elapsed))
        else:
            self.clock.config(text=fmt(self.elapsed))
        self._show_pause()
        if self.cur_tag != getattr(self, "_avg_tag", self.cur_tag):   # tag switched mid-session
            self._compute_avg()
        minute = int(self.elapsed // 60)
        if minute != getattr(self, "_live_min", None):     # once a minute: live plan line and totals
            self._live_min = minute
            if self.running:
                self._checkpoint(datetime.now())
            self._show_today_plan()
            if not self.post_visible:
                text = self._totals_text()
                self.bottom.config(text=text, font=for_symbols(self.f_small, text))
        if self.mini is not None and self.mini.winfo_exists():
            self.mini.draw()
        self.after(1000 - datetime.now().microsecond // 1000, self._tick)   # wake once per second

    def _clock_fg(self):
        return GREEN if self.mode == "countdown" and getattr(self, "overtime", False) else FG

    def _countdown_alert(self):
        """Countdown reached zero: silently bring the window forward and flash the clock and taskbar button.
        The session carries on counting overtime until you stop it."""
        if self.mini is not None and self.mini.winfo_exists():
            if self.setting("flash"):
                self.mini.flash()
            return
        if not self.setting("flash"):
            return
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(1500, self._apply_topmost)
        flash_taskbar(self)

        def blink(n=0):
            if not self.running or self.paused:
                return
            if n >= 10:
                self.clock.config(fg=self._clock_fg())
                return
            self.clock.config(fg=GREEN if n % 2 == 0 else FG)
            self.after(350, blink, n + 1)
        blink()

    def _draw_bar(self):
        """Pill progress bar: share of your average session, red -> amber -> green -> blue."""
        if self.ring_style():
            return self._draw_ring()
        c, k = self.bar, self.k
        c.delete("all")
        w, h = 240 * k * self.bar_scale, 6 * k * (1.5 if self.full else 1)
        xa, xb, y = h / 2 + 1, w - h / 2 - 1, h / 2 + 1
        f = self.elapsed / self.avg
        c.create_line(xa, y, xb, y, width=h, capstyle="round", fill="#1E1E1E")
        if f > 0:
            c.create_line(xa, y, xa + (xb - xa) * min(f, 1.0) + 0.01, y, width=h, capstyle="round", fill=bar_color(f))
        c.create_text(w / 2, h + 11 * k, text=self._usual_text(f),
                      fill=DIM, font=self.f_small)

    def _finish(self, reason):
        """Save the running session. Pure data work, safe to call while the window is closing."""
        if not self.running:
            return None
        self.running = False
        if self.paused:
            self._log_reason()
        now = datetime.now()
        try:
            note = self.plan.value() or None
        except tk.TclError:                            # window already gone
            note = None
        self.ev.append((now_iso(now), "stop", round(self.elapsed, 3), None))
        rec = self._record(now, reason, note)
        self.last_sid = self.store.save_session(rec, self.ev, [])
        self.store.save_pause_reasons(self.last_sid, getattr(self, "pause_log", []))
        self.ev = None
        self._idle = None
        self.store.set("checkpoint", "")                 # saved properly: nothing to recover
        return rec["status"]

    def _record(self, now, reason, note=None):
        """The session as it would be saved if it ended now."""
        return dict(
            start_ts=now_iso(self.start_dt), end_ts=now_iso(now),
            duration_s=int(self.elapsed), paused_s=int(self.paused_total()), gap_s=int(self.gap_s),
            mode=self.mode, planned_s=self.planned if self.mode == "countdown" else None,
            completed=int(self.overtime or getattr(self, "cycle_n", 0) > 0 or (self.mode == "timer" and reason == "manual")),
            status="done" if self.elapsed >= MIN_SESSION_S else "short", stop_reason=reason, pause_count=self.pauses,
            longest_stretch_s=int(max(self.longest, self.stretch)), label=self.cur_tag,
            note=note, topic_id=self.cur_topic,
            tz_offset=now.astimezone().strftime("%z"), host=socket.gethostname(),
            app_version=APP_VERSION)

    def paused_total(self):
        """Pause time so far, including a pause that is still running."""
        return self.paused_s + (self.cur_pause if self.running and self.paused else 0.0)

    def live_segments(self):
        """The running session as timeline pieces (see insights.session_segments)."""
        if not self.running or not self.ev:
            return []
        return session_segments([(e[0], e[1], e[3]) for e in self.ev], until=datetime.now())

    def _checkpoint(self, now):
        """Once a minute while running: what to save if the app dies (power cut, crash, forced restart)."""
        try:
            note = self.plan.value() or None
        except tk.TclError:
            note = None
        data = {"rec": self._record(now, "recovered", note),
                "ev": list(self.ev or []) + [(now_iso(now), "stop", round(self.elapsed, 3), None)]}
        self.store.set("checkpoint", json.dumps(data))

    def _recover(self):
        """A checkpoint left behind means the app didn't close properly: save that session."""
        raw = self.store.get("checkpoint")
        if not raw:
            return
        self.store.set("checkpoint", "")
        try:
            data = json.loads(raw)
            rec = data["rec"]
            if rec["duration_s"] < MIN_SESSION_S:
                return
            rec["status"], rec["stop_reason"] = "recovered", "recovered"
            self.store.save_session(rec, [tuple(e) for e in data["ev"]], [])
            self.after(1500, lambda: self.notice(
                f"Recovered a {dur(rec['duration_s'])} session from last time (the app closed unexpectedly)", 15))
        except Exception:
            pass

    def _stop(self, reason):
        self.after(10, self._milestones)                      # celebrate a new total or a long day
        if reason == "manual" and self._locked():
            if time.time() - self._stop_armed > 4:
                self._stop_armed = time.time()
                self.notice("strict mode: click stop again within 4 seconds to end early", 4)
                return
        snap = self._snapshot() if self.running else None
        status = self._finish(reason)
        if status is None:
            return
        self._apply_topmost()
        self._show_pause()
        self._focus_changed()
        self.refresh()
        self._refresh_stats()
        self._post_summary = self._summary_text(snap) if snap else ""
        new = self._new_badges()
        if new:
            self._post_summary += ("   ·   " if self._post_summary else "") + "★ new badge: " + ", ".join(b[2] for b in new)
        if status == "done" and reason in ("manual", "countdown_done"):
            self._start_post()
        if snap is not None and reason == "manual":
            self._offer_undo(snap)

    def _finish_quietly(self):
        try:
            self._finish("exit")
        except Exception:
            pass

    def _on_shutdown(self):
        try:
            self._finish("shutdown")
        except Exception:
            pass

    def _shortcuts(self):
        from .settings import ShortcutsDialog
        ShortcutsDialog(self, self)

    def _close(self):
        keep_awake(False)                               # never leave Windows held awake
        if self.post_visible:                              # a note typed just before closing is kept
            self._autosave_note()
        if self.tag_pop is not None and self.tag_pop.winfo_exists():
            self.tag_pop.destroy()
        self._finish("window_closed")
        if self.hotkey is not None:
            self.hotkey.stop()
        if self.mini is not None and self.mini.winfo_exists():
            self.mini.destroy()
        self.sound.stop()
        for job in (self._block_job, self._minute_job, self._notice_job, self._first_job,
                    *self.__dict__.get("_style_jobs", [])):          # nothing fires after closing
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self.destroy()

    # ------------------------------------------------------------ session note: before, during and after
    def _plan_return(self):
        """Enter in the 'working on' box: start the session if idle, otherwise just leave the box."""
        self.focus_set()
        if not self.running:
            self._toggle()
        return "break"

    def _start_post(self):
        self.post_visible = True
        if self.notice_lbl.cget("text").startswith("Question "):     # the paper is over
            self._hide_notice()
        self.bottom.pack_forget()
        self.stars.set(None)
        self.post_sum.config(text=getattr(self, "_post_summary", ""))
        self.saved_note = self.store.get_session(self.last_sid)["note"] if self.last_sid else None
        self.note.set_value(self.saved_note or "")       # carries over what you wrote beforehand
        self.mark.set_value("")
        self.saved_mark = None
        self._show_mark()
        self._had_plan = bool(self.saved_note)           # you said what you'd do, so: did you?
        for w in self.fin.values():
            select(w, False)
        self._show_extras()
        self.preset_row.pack_forget()
        self._show_nag()                                 # the deadline, plan and reminder lines step aside
        self.plan.set_value("")
        self.plan.pack_forget()
        self.post.pack(pady=(12, 0))
        self._arm_post_timer()

    def _arm_post_timer(self):
        if self.post_job:
            self.after_cancel(self.post_job)
        secs = self.setting("post_session_s")
        self.post_job = self.after(secs * 1000, self._end_post) if secs else None

    def _end_post(self):
        if self.post_job:
            self.after_cancel(self.post_job)
            self.post_job = None
        if not self.post_visible:
            return
        text = self.note.value() or None
        if self.last_sid and text != self.saved_note:   # never lose an edit to the note
            self.store.update(self.last_sid, note=text)
            self._refresh_stats()
        self._save_mark()
        self.post_visible = False
        self.post.pack_forget()
        self.bottom.pack(pady=(14, 0))
        self.plan.pack(before=self.ctl, pady=(10, 0), ipady=3)
        if not self.dial.winfo_manager():                # small screens: the dial comes back
            self.dial.pack(before=self.tag_lbl, **self._dial_pack)
        self.focus_set()
        self.refresh()

    def _schedule_note_save(self):
        if self._note_job:
            self.after_cancel(self._note_job)
        self._note_job = self.after(500, self._autosave_note)
        if self.post_job and self.setting("post_session_s"):   # typing keeps the prompt open
            self._arm_post_timer()

    def _autosave_note(self):
        """Save the note if it changed, and say so quietly."""
        self._note_job = None
        if not (self.post_visible and self.last_sid):
            return
        text = self.note.value() or None
        if text != self.saved_note:
            self.store.update(self.last_sid, note=text)
            self.saved_note = text
            self.post_saved.config(text="Saved ✓")
            self.after(1800, lambda: self.post_saved.winfo_exists() and self.post_saved.config(text=""))

    def _show_mark(self):
        """The mark field comes and goes with a note that sounds like a paper."""
        if is_paper(self.note.value()) or self.mark.value():
            self.mark_row.pack(after=self.note.shell, pady=(8, 0))
        else:
            self.mark_row.pack_forget()

    def _schedule_mark_save(self):
        if self._mark_job:
            self.after_cancel(self._mark_job)
        self._mark_job = self.after(600, self._save_mark)

    def _save_mark(self):
        if self._mark_job:
            self.after_cancel(self._mark_job)
            self._mark_job = None
        if not (self.post_visible and self.last_sid):
            return
        try:
            pct = parse_mark(self.mark.value())
        except ValueError:
            self.post_saved.config(text="Type the mark as 34/50 or 68%")
            return
        if pct != self.saved_mark:
            self.store.update(self.last_sid, score=pct)
            self.saved_mark = pct
            self.post_saved.config(text="Saved ✓" + (f"  {fmt_mark(pct)}" if pct is not None else ""))
            self._refresh_stats()

    def _rate(self, n):
        if self.post_visible and self.last_sid:
            self.store.update(self.last_sid, focus_rating=n)
            self.stars.set(n)
            self._refresh_stats()
            if self.focus_get() not in (self.note, self.mark):
                self._arm_post_timer()

    def _note_focus_in(self, _):
        if self.post_job:                       # don't vanish while typing
            self.after_cancel(self.post_job)
            self.post_job = None

    def _note_focus_out(self, _):
        if self.post_visible:
            self._arm_post_timer()

    def _save_note(self):
        self._end_post()
        return "break"


    # ------------------------------------------------------------ settings, pause/play key, mini mode, plan
    def setting(self, key):
        default = SETTINGS[key]
        raw = self.store.get("opt_" + key)
        if raw is None:
            return default
        try:
            return raw == "1" if isinstance(default, bool) else type(default)(raw)
        except ValueError:
            return default

    def set_setting(self, key, value):
        self.store.set("opt_" + key, ("1" if value else "0") if isinstance(value, bool) else str(value))

    def apply_settings(self):
        self._layout_dial()
        if self.running:
            if self.ring_style():
                self.bar.pack_forget()
            self._show_progress()
        self._apply_topmost()
        self._focus_changed()
        if not self.running:
            self.planned = self.setting("countdown_min") * 60
        self._apply_hotkey()
        if self.mini is not None and self.mini.winfo_exists():
            self.mini.attributes("-alpha", self.setting("mini_alpha"))
        self.refresh()
        self._refresh_stats()

    def _open_settings(self):
        if getattr(self, "settings_win", None) is not None and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return
        from .settings import SettingsDialog
        self.settings_win = SettingsDialog(self, self)

    def _apply_hotkey(self):
        key = self.setting("hotkey")
        if key == self.hotkey_key:
            return
        if self.hotkey is not None:
            self.hotkey.stop()
            self.hotkey = None
        self.hotkey_key = key
        if HOTKEYS.get(key):
            self.hotkey = GlobalHotkey(self, HOTKEYS[key], self._hotkey_pressed)

    def _check_hotkey(self):
        if self.hotkey is not None and self.hotkey.ok is False:
            name = {"insert": "Insert", "pause": "Pause", "scroll": "Scroll Lock", "f8": "F8"}.get(self.hotkey_key, "pause")
            self.notice(f"The {name} key is already used by another app  ·  choose another key in Settings", 15)

    def _hotkey_pressed(self):
        if self.tag_pop is not None and self.tag_pop.winfo_exists():
            return
        self._toggle()                               # start, pause or resume
        if self.mini is not None and self.mini.winfo_exists():
            self.mini.draw()

    def enter_mini(self):
        if self.full:
            self.toggle_fullscreen()
        if self.mini is None or not self.mini.winfo_exists():
            self.mini = Mini(self)
        self.withdraw()

    def exit_mini(self):
        if self.mini is not None and self.mini.winfo_exists():
            self.mini.destroy()
        self.mini = None
        self.deiconify()
        self.lift()
        self.refresh()

    def _show_today_plan(self):
        """What each subject still asks of today: 'Left today  MA221 55m  EC2A1 30m'. Click one to switch to it. (Today's
        total is under the dial, so it isn't repeated here.)"""
        for w in self.today_row.winfo_children():
            w.destroy()
        live = (self.cur_tag, self.elapsed) if self.running else None
        items = [it for it in todays_plan(self.store, live=live) if it["tag"]] if self.setting("show_plan") else []
        if not items:
            self.today_row.pack_forget()
            return
        tk.Label(self.today_row, text="Left today", bg=BG, fg=DIM, font=self.f_small).pack(side="left", padx=(0, 4))
        colours = self.store.tag_colors()
        for it in items[:4]:
            left, name = it["left"], it["tag"][:14]
            text = f"{name} \u2713" if left <= 0 else f"{name} {dur(left)}"
            colour = colours.get(it["tag"]) or FG
            if left <= 0:                                      # done: a dimmed shade, to match the dial
                colour = mix(colour, BG, 0.45)
            cmd = lambda t=it["tag"], left=left: self._plan_pick(t, left)
            link(self.today_row, text, cmd, for_symbols(self.f_small, text), colour).pack(side="left", padx=5)
        self.today_row.pack(after=self._under_tag(self.dl_lbl, self.topic_lbl), pady=(6, 0))

    # ------------------------------------------------------------ live session, plan countdown, undo stop
    def live_intervals(self):
        """Focused spans of the session in progress (not saved yet), like Store.intervals()."""
        if not self.running:
            return []
        out, open_ts = [], None
        for ts, kind, _el, value in self.ev:
            t = datetime.fromisoformat(ts)
            if kind in ("start", "resume"):
                open_ts = t
            elif kind == "gap" and open_ts:
                end = t - timedelta(seconds=value or 0)
                if end > open_ts:
                    out.append((open_ts, end, self.cur_tag))
                open_ts = t
            elif kind == "pause" and open_ts:
                out.append((open_ts, t, self.cur_tag))
                open_ts = None
        if open_ts and not self.paused:
            out.append((open_ts, datetime.now(), self.cur_tag))
        return out

    def live_session(self):
        """The session in progress in Store.sessions() form."""
        return (self.start_dt, self.elapsed, self.cur_tag, None, None, self.pauses, None)

    def _apply_topmost(self):
        """While a session is paused, keep the timer in front of every other app (Settings can turn
        this off); otherwise it is a normal window. Mini mode is always on top anyway."""
        on = bool(self.running and self.paused and self.setting("top_when_paused"))
        try:
            self.attributes("-topmost", on)
            if on and (self.mini is None or not self.mini.winfo_exists()):
                self.deiconify()
                self.lift()
                pin_topmost(self)
        except tk.TclError:
            pass

    def _compute_avg(self):
        """Expected session length for the progress bar: the current tag's own average once it has
        5 sessions (setting), otherwise your overall recent average."""
        per = self.cur_tag if self.setting("avg_per_tag") and self.cur_tag else None
        args = (self.setting("avg_last_n"), self.setting("avg_weighting"), self.setting("avg_min_min") * 60)
        tag_avg = self.store.avg_duration(*args, tag=per, min_count=5) if per else None
        self.avg_for = per if tag_avg else None   # the bar says whose average it is
        self.avg = tag_avg or self.store.avg_duration(*args) or DEFAULT_AVG_S
        self._avg_tag = self.cur_tag

    def _log_error(self, exc, val, tb):
        """Unexpected errors go to data/errors.log (kept under 200 KB) instead of vanishing."""
        import traceback
        try:
            log = self.store.path.parent / "errors.log"
            if log.exists() and log.stat().st_size > 200_000:
                log.replace(log.with_suffix(".old.log"))
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S}  v{APP_VERSION}\n")
                f.write("".join(traceback.format_exception(exc, val, tb)))
        except Exception:
            pass

    def _offer_restore(self):
        """The data file failed its health check: offer the newest healthy backup."""
        from tkinter import messagebox
        backups = self.store.healthy_backups()
        if not backups:
            messagebox.showerror("DeepTime", "Your data file looks damaged and no healthy backup was found.\n"
                                 f"Nothing has been deleted. The file is here:\n{self.store.path}")
            return
        b = backups[0]
        when = datetime.fromtimestamp(b.stat().st_mtime)
        if messagebox.askyesno("DeepTime", "Your data file looks damaged (for example after a power cut).\n\n"
                               f"Restore the most recent healthy backup, from {when:%A %d %B %H:%M}?\n"
                               "The damaged file is kept beside it, not deleted."):
            self.store.restore(b)

    def _first_run_and_monday(self):
        """New users get the welcome sheet; on Mondays, a quiet note that last week's report is ready."""
        from .onboarding import maybe_welcome
        maybe_welcome(self)
        self.after(700, self._warm_up)
        today = date.today()
        if today.weekday() == 0 and self.store.get("report_noted") != today.isoformat() and self.store.sessions():
            self.store.set("report_noted", today.isoformat())
            self.notice("Your weekly report is ready  ·  Stats → Weekly report", 12)

    def _plan_pick(self, tag, left):
        """Click a plan item: switch to its tag and, when idle, count down what is left of it today."""
        if tag:
            self._choose_tag(tag)
        if not self.running and left >= 60:
            self.mode = "countdown"
            self.planned = max(60, int(round(left / 60)) * 60)
            self.refresh()

    def _snapshot(self):
        return dict(start_dt=self.start_dt, elapsed=self.elapsed, paused_s=self.paused_s, gap_s=self.gap_s,
                    stretch=self.stretch, longest=self.longest, pauses=self.pauses, ev=list(self.ev),
                    paused=self.paused, overtime=getattr(self, "overtime", False), avg=self.avg,
                    note=self.plan.value(), stopped=datetime.now())

    def _offer_undo(self, snap):
        self._clear_undo()
        snap["sid"] = self.last_sid
        self._undo = snap
        self.undo_btn.pack(side="left", padx=10)
        self._undo_job = self.after(10_000, self._clear_undo)

    def _clear_undo(self):
        if self._undo_job:
            try:
                self.after_cancel(self._undo_job)
            except Exception:
                pass
        self._undo, self._undo_job = None, None
        self.undo_btn.pack_forget()

    def _undo_stop(self):
        """Bring back the session just stopped, exactly where it was; the gap counts as a pause."""
        u = self._undo
        if not u or self.running:
            return
        self._clear_undo()
        self.store.delete_session(u["sid"])
        self._forget_unearned_badges()
        if self.post_job:
            self.after_cancel(self.post_job)
            self.post_job = None
        if self.post_visible:                        # drop the rating / note prompt without saving it
            self.post_visible = False
            self.post.pack_forget()
            self.bottom.pack(pady=(14, 0))
            self.plan.pack(before=self.ctl, pady=(10, 0), ipady=3)
        now = datetime.now()
        for k in ("start_dt", "elapsed", "paused_s", "gap_s", "stretch", "longest", "pauses", "ev", "avg", "overtime"):
            setattr(self, k, u[k])
        if not u["paused"]:
            self.ev += [(now_iso(u["stopped"]), "pause", round(self.elapsed, 3), None),
                        (now_iso(now), "resume", round(self.elapsed, 3), None)]
            self.pauses += 1
        self.paused_s += (now - u["stopped"]).total_seconds()
        self.paused, self.running, self.last = u["paused"], True, now
        self.last_mono = time.monotonic()
        self.last_sid = None
        self.plan.set_value(u["note"] or "")
        self._show_progress()
        self.stop_btn.pack(side="left", padx=10)
        self.start_btn.config(text="resume" if self.paused else "pause")
        self.clock.config(fg=DIM if self.paused else self._clock_fg())
        self.refresh()
        self._refresh_stats()
        self._apply_topmost()
        self.cur_pause = 0.0
        self._show_pause()
        self._focus_changed()
        self._tick()

    # ------------------------------------------------------------ pause line, stop summary
    def _show_pause(self):
        """While paused, a line under the clock shows how long this break has lasted."""
        focusing = self.running and not self.paused
        locked = self._locked() if self.running else False
        want = "strict" if locked else ("pause" if focusing else self.start_btn.cget("text"))
        if self.running and self.start_btn.cget("text") != want:
            self.start_btn.config(text=want)
        focusing = focusing and not locked
        if focusing and not self.break_btn.winfo_manager():
            self.break_btn.pack(side="left", padx=10, after=self.start_btn)
        elif not focusing and self.break_btn.winfo_manager():
            self.break_btn.pack_forget()
        if self.running and self.paused:
            if self.on_break and self.break_s:
                left = self.break_s - self.cur_pause
                text, colour = ((f"Break  {fmt(math.ceil(left))} left", AMBER) if left > 0
                                else (f"break over  +{fmt(int(-left))}", RED))
            elif self.on_break:
                text, colour = f"Break  {fmt(self.cur_pause)}", AMBER
            else:
                text, colour = f"Paused  {fmt(self.cur_pause)}", AMBER
            self.pause_lbl.config(text=text, fg=colour)
            if not self.pause_lbl.winfo_manager():
                self.pause_lbl.pack(after=self.bar if self.bar.winfo_manager() else self.dial, pady=(0, 2))
            self._show_reasons(not self.on_break and self.setting("pause_reasons"))
            if self.on_break and not self.break_row.winfo_manager():
                self.break_row.pack(after=self.pause_lbl, pady=(0, 4))
            elif not self.on_break and self.break_row.winfo_manager():
                self.break_row.pack_forget()
            current = (self.break_s or 0) // 60
            for m, b in self.break_links.items():
                b.config(fg=FG if m == current else DIM)
        elif self.pause_lbl.winfo_manager():
            self.pause_lbl.pack_forget()
            self.break_row.pack_forget()
            self._show_reasons(False)

    def _log_reason(self):
        """The pause that is ending: keep its reason (if one was tapped) and how long it lasted."""
        if getattr(self, "_reason", None) and self.cur_pause >= 1:
            self.pause_log.append((self._reason_ts, self._reason, round(self.cur_pause)))
        self._reason = None

    def _show_reasons(self, show):
        """A row of optional one-tap reasons under the paused line."""
        row = getattr(self, "reason_row", None)
        if not show:
            if row is not None and row.winfo_manager():
                row.pack_forget()
            return
        if row is None:
            self.reason_row = row = tk.Frame(self, bg=BG)
            tk.Label(row, text="Why?", bg=BG, fg=DIM, font=self.f_small).pack(side="left", padx=(0, 6))
            self.reason_labels = {}
            for name in PAUSE_REASONS:
                lab = tk.Label(row, text=name, bg=BG, fg=DIM, font=self.f_small, cursor="hand2")
                lab.pack(side="left", padx=5)
                lab.bind("<Button-1>", lambda e, n=name: self._tap_reason(n))
                self.reason_labels[name] = lab
        if not row.winfo_manager():
            row.pack(after=self.pause_lbl, pady=(0, 4))
        for name, lab in self.reason_labels.items():
            lab.config(fg=ACCENT2 if name == self._reason else DIM)

    def _tap_reason(self, name):
        self._reason = None if self._reason == name else name          # tap again to clear it
        self._show_reasons(True)

    def _summary_text(self, snap):
        """One line shown when a session ends: length, pauses, vs your usual, tag total today."""
        parts = [dur(snap["elapsed"])]
        p = snap["pauses"]
        nb = sum(1 for e in snap["ev"] if e[1] == "pause" and e[3] is not None)
        npz = p - nb
        parts.append("no pauses" if not p else "  ·  ".join(
            x for x in (f"{npz} pause{'s' * (npz != 1)}" if npz else "", f"{nb} break{'s' * (nb != 1)}" if nb else "") if x))
        if snap["avg"]:
            parts.append(f"{round(100 * snap['elapsed'] / snap['avg'])}% of your usual")
        t = date.today()
        parts.append(f"{(self.cur_tag) if self.cur_tag else 'no subject'} "
                     f"{dur(self.store.total_between(t, t, self.cur_tag))} today")
        return "   ·   ".join(parts)

    # ------------------------------------------------------------ focus tools: sounds, blocking, calendar, schedule
    def _focus_changed(self):
        """Sounds play, and blocking runs, only while you are actually focusing (running and not paused)."""
        focusing = self.running and not self.paused
        if focusing and self.setting("sound") != "off":
            self.sound.play(self.setting("sound"), self.setting("sound_vol"))
        else:
            self.sound.stop()
        if focusing:
            self._block_tick(reschedule=False)

    def _block_tick(self, reschedule=True):
        try:
            if self.running and not self.paused and self.setting("block_on"):
                hit = self.blocker.enforce(parse_app_list(self.setting("block_apps")))
                if hit:
                    self.notice("blocked while you focus: " + ", ".join(n[:-4] for n in hit))
        except Exception:
            pass
        if reschedule:
            self._block_job = self.after(4000, self._block_tick)

    def notice(self, text, secs=6, action=None):
        """A short message under the controls that fades after a few seconds. action: what a click on it does."""
        try:
            self.notice_lbl.config(text=text, cursor="hand2" if action else "")
            self.notice_lbl.bind("<Button-1>", lambda e: action and (self._hide_notice(), action()))
            self.notice_lbl.pack(after=self.ctl, pady=(8, 0))
            if self._notice_job:
                self.after_cancel(self._notice_job)
            self._notice_job = self.after(secs * 1000, self._hide_notice)
        except tk.TclError:
            pass

    def _hide_notice(self):
        self._notice_job = None
        self.notice_lbl.pack_forget()

    def _bring_forward(self):
        if self.mini is not None and self.mini.winfo_exists():
            self.mini.flash()
            return
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(1500, self._apply_topmost)
        flash_taskbar(self)

    def _minute_tick(self):
        """Every 20 s: scheduled sessions and reminders, the calendar line, twice-daily calendar refresh."""
        self._evening()
        now = datetime.now()
        try:
            items = parse_schedule(self.setting("schedule"))
            since = max(self._sched_prev, now - timedelta(minutes=5))   # after sleep, skip what's long past
            for it in due_items(items, since, now):
                self._bring_forward()
                if self.running:
                    self.notice(f"scheduled {it['time']}: you are already focusing", 10)
                    continue
                if it["tag"] and it["tag"] in self.store.tags():
                    self._choose_tag(it["tag"])
                if it["minutes"]:
                    self.mode, self.planned = "countdown", it["minutes"] * 60
                    self.refresh()
                    self.notice(f"scheduled: {(it['tag'] + '  ') if it['tag'] else ''}{it['minutes']}m ready  ·  "
                                "press start, Space or Insert", 60)
                else:
                    self.notice("reminder: time to focus  ·  press start when you are ready", 60)
            self.refresh_calendar_line(now)
            if now.date() != self._backup_day:            # the app stayed open past midnight
                self._backup_day = now.date()
                self.store.daily_backup()
            url, last = self.setting("ics_url"), self.store.get("calendar_refreshed")
            if url and not self._cal_busy and (not last or (now - datetime.fromisoformat(last)).total_seconds() > 12 * 3600):
                self.import_calendar(url)
        except Exception:
            pass
        self._sched_prev = now
        self._minute_job = self.after(20_000, self._minute_tick)

    def refresh_calendar_line(self, now=None):
        """'now: Lecture until 15:00' or 'next: Seminar at 14:00' (within 3 hours) under the tag."""
        now = now or datetime.now()
        try:
            evs = self.store.calendar_between(now, now + timedelta(hours=3))
        except Exception:
            evs = []
        cur = [e for e in evs if e[0] <= now < e[1]]
        text = ""
        if cur:
            text = f"now: {cur[0][2]}  until {cur[0][1]:%H:%M}"
        elif evs:
            text = f"next: {evs[0][2]}  at {evs[0][0]:%H:%M}"
        if len(text) > 54:
            text = text[:52] + "…"
        if text:
            self.cal_lbl.config(text=text)
            self.cal_lbl.pack(before=self.plan.shell if self.plan.winfo_manager() else self.ctl, pady=(6, 0))
        else:
            self.cal_lbl.pack_forget()

    def import_calendar(self, source, done=None):
        """source: an .ics file or an https/webcal link. Fetching and parsing run in the background."""
        self._cal_busy = True

        def work():
            try:
                if os.path.exists(source):
                    with open(source, encoding="utf-8", errors="replace") as fh:
                        text = fh.read()
                else:
                    text = fetch_ics(source)
                self._cal_result = ("ok", parse_ics(text), done)
            except Exception as e:
                self._cal_result = ("error", str(e) or e.__class__.__name__, done)
        threading.Thread(target=work, daemon=True).start()
        self.after(300, self._poll_calendar)

    def _poll_calendar(self):
        r = self._cal_result
        if r is None:
            self.after(300, self._poll_calendar)
            return
        self._cal_result, self._cal_busy = None, False
        kind, payload, done = r
        if kind == "ok":
            self.store.replace_calendar(payload)
            self.store.set("calendar_refreshed", now_iso())
            msg = f"✓ {len(payload)} events imported"
        else:
            # don't retry a broken link every 20 s, but if we were just offline, try again in 15 minutes
            self.store.set("calendar_refreshed", now_iso(datetime.now() - timedelta(hours=11, minutes=45)))
            msg = "couldn't import: " + payload[:70]
        self.refresh_calendar_line()
        self._refresh_stats()
        if done:
            done(kind == "ok", msg)

    def restart(self):
        """Restart the app (used after changing the theme)."""
        if self.running:
            self.notice("stop the session first, then restart")
            return
        q = lambda p: str(p).replace("'", "''")             # PowerShell single quotes: '' is a literal '
        if FROZEN:
            target = f"Start-Process -FilePath '{q(sys.executable)}'"
        else:
            run = Path(__file__).resolve().parent.parent / "run.py"
            target = f"Start-Process -FilePath '{q(sys.executable)}' -ArgumentList '\"{q(run)}\"'"
        subprocess.Popen(["powershell", "-NoProfile", "-Command", f"Start-Sleep -Seconds 2; {target}"],
                         creationflags=0x08000000)       # CREATE_NO_WINDOW
        self._close()

    def _forget_unearned_badges(self):
        """After an undo stop: badges that were only earned by the undone session are no longer 'seen',
        so they are announced again when you really earn them."""
        raw = self.store.get("badges_seen")
        if not raw:
            return
        earned = {b[0] for b in earned_badges(badge_metrics(self.store.sessions(), self.store.goals().get(("", "week"))))}
        self.store.set("badges_seen", ",".join(sorted(set(raw.split(",")) & earned)))

    def _new_badges(self):
        """Badges earned since last time (the first call only records what you already have)."""
        earned = earned_badges(badge_metrics(self.store.sessions(), self.store.goals().get(("", "week"))))
        ids = {b[0] for b in earned}
        raw = self.store.get("badges_seen")
        if raw is None:
            self.store.set("badges_seen", ",".join(sorted(ids)))
            return []
        seen = set(raw.split(",")) if raw else set()
        new = [b for b in earned if b[0] not in seen]
        if new:
            self.store.set("badges_seen", ",".join(sorted(ids | seen)))
        return new

    # ------------------------------------------------------------ breaks and full screen
    # ------------------------------------------------------------ the dial: clock inside a progress ring
    def ring_style(self):
        return self.setting("progress_style") in ("ring", "day")

    LINES, LINES_COMPACT = 508, 425      # everything but the dial at its fullest, unscaled px (tools/fit_check.py)

    def _clock_size(self, full=False):
        """Point size of the clock; the dial is drawn around it. As big as leaves room for every line below it on this
        screen, so Start and the card after a session are never off the bottom. Small screens: fewer lines too."""
        from tkinter import font as tkfont
        whole, usable = monitor_heights(self)
        room, k, ring = (whole if full else usable), self.k, self.ring_style()
        f = tkfont.Font(family=self.thin, size=56)
        th = f.metrics("linespace")
        per_pt = (max(f.measure("0:00:00") * 1.05, th * 1.9) if ring else th) / 56
        fixed = (24 + 16 + 30 * (1.5 if full else 1)) * k if ring else 0
        self.compact = (room - fixed - self.LINES * k) / per_pt < 34
        lines = self.LINES_COMPACT if self.compact else self.LINES
        most = (room - fixed - lines * k) / per_pt
        want = 56 * whole * (0.22 if ring else 0.36) / th if full else 56
        size = int(max(26, min(want, most)))
        if full:                                             # what is left over goes above, up to an eighth of the screen
            self._full_pad = int(max(1, min(whole * 0.12, (whole - fixed - size * per_pt - lines * k) * 0.6)))
        return size

    def _layout_dial(self):
        """Size the dial: a ring around the clock (Apple Fitness style) or just the clock (bar style)."""
        from tkinter import font as tkfont
        f = tkfont.Font(font=self.clock.base)                # size the ring for the full-size digits
        tw, th, k = f.measure("0:00:00"), f.metrics("linespace"), self.k
        if self.ring_style():
            d = int(max(tw * 1.05, th * 1.9) + 24 * k)
            m = int(8 * k)
            self.ring_box = (m, m, m + d, m + d)
            w, h = d + 2 * m, d + 2 * m + int(30 * k * (1.5 if self.full else 1))
            self.dial.config(width=w, height=h)
            self.dial.coords(self.clock_item, w / 2, m + d / 2)
        else:
            w, h = int(tw + 24 * k), int(th)
            self.dial.config(width=w, height=h)
            self.dial.coords(self.clock_item, w / 2, h / 2)
        self._draw_ring()

    def _draw_ring(self):
        c = self.dial
        c.delete("ring")
        if not self.ring_style():
            return
        x0, y0, x1, y1 = self.ring_box
        s = max(6, int((x1 - x0) * 0.05))
        x0, y0, x1, y1 = x0 + s / 2, y0 + s / 2, x1 - s / 2, y1 - s / 2
        ring = Ring(c, x0, y0, x1, y1, s)                    # painted smooth (anti-aliased) in one image
        ring.track(mix(FG, BG, 0.86))
        if self.setting("progress_style") == "day" and not self.running:   # idle: your day; running: this session
            self._draw_day_ring(c, ring, x0, y0, x1, y1, s)
        elif self.setting("progress_style") == "day" and self.paused:      # paused: how this session has gone so far
            self._draw_session_dial(c, ring, x0, y0, x1, y1, s)
        elif self.running:
            countdown = self.mode == "countdown" and self.planned
            # countdown: the ring fills clockwise and reaches 12 o'clock exactly at zero (each cycle starts afresh);
            # timer: share of your average
            span = (self.planned - self.cycle_start) if countdown else 0
            f = ((self.elapsed - self.cycle_start) / span if countdown and span > 0
                 else self.elapsed / self.avg if self.avg and not countdown else 0)
            col = bar_color(f)
            if f >= 1:                                       # past 12 o'clock: the whole ring takes the overtime colour
                ring.track(mix(col, FG, 0.45))
            elif f > 0:
                ring.arc(-90, -90 + 360 * f, col)
            quest = self.question_now()
            if quest:                                        # exam practice: a cut in the ring between questions
                mid = (x1 - x0) / 2
                for i in range(quest[1]):
                    ring.radial(-90 + 360 * i / quest[1], mid - s / 2 - 1, mid + s / 2 + 1, max(2, s / 7), BG)
            ring.dot(-90 + 360 * f, s * 0.62, "#FFFFFF", BG, 2)   # the marker keeps going past 12 in overtime
            label = (("strict  ·  " if self._locked() else "")
                     + (f"cycle {self.cycle_n + 1}  ·  {f * 100:.0f}% of {dur(span)}" if self.setting("cycles")
                        else f"{f * 100:.0f}% of your {dur(span)} countdown") if countdown else
                     self._usual_text(f))
            if quest:
                q, n, left_q = quest
                label = f"Question {q} of {n}  ·  " + (dur(left_q) if left_q >= 60 else f"{int(left_q)}s") + " left on it"
            c.create_text((x0 + x1) / 2, y1 + s / 2 + 16 * self.k, text=label, fill=DIM, font=self.f_small, tags="ring")
        ring.show()
        c.tag_raise("clock")                                 # the time always sits on top

    def _day_spans(self, day=None):
        """A day's focus as [(start, end, tag)]: saved sessions (cached, refreshed when a session is saved
        or once a minute); today also gets the session running now (focus only, so pauses stay as gaps)."""
        now = datetime.now()
        day = day or now.date()
        key = (day, self.last_sid, now.minute)
        if getattr(self, "_day_key", None) != key:
            d0 = datetime(day.year, day.month, day.day)
            d1 = d0 + timedelta(days=1)
            self._day_saved = [(max(a, d0), min(b, d1), t) for a, b, t in self.store.intervals() if b > d0 and a < d1]
            self._day_key = key
        spans = list(self._day_saved)
        if self.running and self.ev and day == now.date():
            for kind, a, b in self.live_segments():
                if kind == "focus":
                    spans.append((self.start_dt + timedelta(seconds=a), self.start_dt + timedelta(seconds=b), self.cur_tag))
        return spans

    def _hour_marks(self, c, ring, cx, cy, r, s):
        """Inside the 24-hour dial: a mark every hour, a number every 3 hours."""
        for h in range(24):
            major = h % 3 == 0
            ring.radial(90 + 15 * h, r - s * (1.05 if major else 0.85), r - s * 0.6,
                        max(1, s / (6 if major else 9)), mix(FG, BG, 0.5 if major else 0.72))
            if major:
                t, rl = math.radians(90 + 15 * h), r - s * 1.9
                c.create_text(cx + rl * math.cos(t), cy + rl * math.sin(t), text=f"{h:02d}", fill=DIM,
                              font=self.f_small, tags="ring")

    def _draw_session_dial(self, c, ring, x0, y0, x1, y1, s):
        """While paused: this session alone on the 24-hour dial. Focus fills the ring in the tag's colour; pauses are
        a thin grey line and breaks a thin green one (sleep is left empty), up to now. A countdown also shows when it
        will end, which moves on with the clock while you're paused."""
        now, cx, cy, r = datetime.now(), (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2
        d0 = datetime(self.start_dt.year, self.start_dt.month, self.start_dt.day)    # past midnight it just carries on
        angle = lambda t: 90 + 360 * (t - d0).total_seconds() / 86400
        colour = (self.store.tag_colors().get(self.cur_tag) or ACCENT) if self.cur_tag else ACCENT
        segs = [(kind, angle(self.start_dt + timedelta(seconds=a)), angle(self.start_dt + timedelta(seconds=b)))
                for kind, a, b in self.live_segments()]
        for kind, a0, a1 in segs:
            if kind == "focus":
                ring.arc(a0, a1, colour)
        for kind, a0, a1 in segs:                          # a short pause still shows: at least 3 minutes wide
            if kind != "focus":
                a0 = min(a0, a1 - 0.75)
                ring.arc(a0, a1, mix(FG, BG, 0.86))
                if kind in ("pause", "break"):
                    ring.arc(a0, a1, GREEN if kind == "break" else mix(FG, BG, 0.4), 0.34)
        n_p, p_s, n_b, b_s, _ = segment_counts(self.live_segments())
        text = [f"Started {self.start_dt:%H:%M}"]
        for n, secs, word in ((n_p, p_s, "pause"), (n_b, b_s, "break")):
            if n:
                text.append(f"{n} {word}{'s' * (n != 1)} " + (dur(secs) if secs >= 60 else f"{int(secs)}s"))
        left = self.planned - self.elapsed if self.mode == "countdown" and self.planned and not self.overtime else 0
        if left > 0:
            a = angle(now)
            ring.arc(a, a + 360 * min(0.9, left / 86400), mix(colour, "#FFFFFF", 0.4))
            text.append(f"ends {now + timedelta(seconds=left):%H:%M}")
        self._hour_marks(c, ring, cx, cy, r, s)
        ring.radial(angle(now), r - s / 2, r + s / 2, max(2, 1.5 * self.k), "#FFFFFF")
        lab = c.create_text(cx, y1 + s / 2 + 16 * self.k, text="  \u00b7  ".join(text), fill=DIM, font=self.f_small, tags="ring")
        while len(text) > 1 and c.winfo_width() > 1 and c.bbox(lab)[2] - c.bbox(lab)[0] > c.winfo_width() - 8:
            text.pop(0)
            c.itemconfig(lab, text="  \u00b7  ".join(text))

    def _draw_day_ring(self, c, ring, x0, y0, x1, y1, s):
        """Today from 0:00 (bottom) clockwise through 12:00 (top) to 24:00: focus in each tag's colour, gaps left
        as track, a white line at the current time. ‹ › step back through earlier days."""
        now = datetime.now()
        shown = getattr(self, "dial_day", None) or now.date()
        is_today = shown >= now.date()
        d0 = datetime(shown.year, shown.month, shown.day)
        day = 86400.0
        colours = self.store.tag_colors()
        cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2

        def piece(start, length, colour):                  # fractions of the day; 00:00 at the bottom
            ring.arc(90 + 360 * start, 90 + 360 * (start + length), colour)
        total = 0.0
        for a, b, tag in self._day_spans(shown):
            a, b = max(a, d0), min(b, d0 + timedelta(days=1))
            if b <= a:
                continue
            total += (b - a).total_seconds()
            piece((a - d0).total_seconds() / day, (b - a).total_seconds() / day,
                  (colours.get(tag) or ACCENT) if tag else mix(FG, BG, 0.5))
        self._hour_marks(c, ring, cx, cy, r, s)
        # countdown: a chunk from now to when you'll finish (a preview before you start; while paused it moves on
        # with the clock, because the finish is getting later)
        finish = None
        if is_today and self.mode == "countdown" and self.planned and not self.overtime:
            left = (self.planned - self.elapsed) if self.running else self.planned
            if left > 0:
                finish = now + timedelta(seconds=left)
                col = (colours.get(self.cur_tag) or ACCENT) if self.cur_tag else ACCENT
                piece((now - d0).total_seconds() / day, min(0.999, left / day), mix(col, "#FFFFFF", 0.4))   # the tag's colour, lighter
        # now: a thin white line across the ring (exactly the track's width), as on the Today timeline
        if is_today:
            ring.radial(90 + 360 * (now - d0).total_seconds() / day, r - s / 2, r + s / 2, max(2, 1.5 * self.k), "#FFFFFF")
        if self.running:
            countdown = self.mode == "countdown" and self.planned
            span = (self.planned - self.cycle_start) if countdown else 0
            f = ((self.elapsed - self.cycle_start) / span if countdown and span > 0
                 else self.elapsed / self.avg if self.avg and not countdown else 0)
            label = (f"{f * 100:.0f}% of your {dur(span)} countdown" if countdown else
                     self._usual_text(f))
        elif finish:
            label = f"{dur(self.planned)} countdown"
        else:
            goal = self.store.goals().get(("", "day"))
            label = ((f"{dur(goal - total)} to your daily goal" if total < goal else "\u2713 daily goal reached")
                     if goal else (f"today  {dur(total)}" if total else "today  \u00b7  nothing yet"))
        if finish:
            label += f"  \u00b7  ends {finish:%H:%M}"
        if not is_today:                                   # an earlier day: its date and total
            label = f"{shown:%a %d %b}  \u00b7  " + (dur(total) if total else "nothing logged")
        ly = y1 + s / 2 + 16 * self.k
        lab = c.create_text(cx, ly, text=label, fill=DIM, font=for_symbols(self.f_small, label), tags="ring")
        bx0, _, bx1, _ = c.bbox(lab)                          # small ‹ › either side of the line
        for x, step, on in ((bx0 - 16 * self.k, -1, True), (bx1 + 16 * self.k, 1, not is_today)):
            arrow = c.create_text(x, ly, text="\u2039" if step < 0 else "\u203a", font=self.f_ui, tags="ring",
                                  fill=DIM if on else mix(DIM, BG, 0.65))
            if on:
                c.tag_bind(arrow, "<Button-1>", lambda e, st=step: self._dial_step(st))
                c.tag_bind(arrow, "<Enter>", lambda e: c.config(cursor="hand2"))
                c.tag_bind(arrow, "<Leave>", lambda e: c.config(cursor=""))

    def _dial_step(self, step):
        """Show the day before or after on the home dial (never past today)."""
        today = date.today()
        shown = (getattr(self, "dial_day", None) or today) + timedelta(days=step)
        self.dial_day = min(shown, today)
        self._draw_ring()

    def _dial_key(self, e, step):
        if self.running or isinstance(self.focus_get(), tk.Entry):    # typing in a field: leave the keys alone
            return
        if self.setting("progress_style") == "day":
            self._dial_step(step)

    def _show_progress(self):
        if self.ring_style():
            self._draw_ring()
        elif not self.bar.winfo_manager():
            self.bar.pack(after=self.dial, pady=(2, 0))

    def _hide_progress(self):
        self.bar.pack_forget()
        self._draw_ring()                                   # the ring stays as an empty track while idle

    def _start_break(self):
        """'break' / B: stop focusing for a set time; the timer tells you when it's over."""
        if self.running and not self.paused:
            self._pending_break = (self.setting("break_min") or 0) * 60
            self._toggle()

    def _set_break(self, minutes):
        """Change this break's length (links under the clock during a break)."""
        self.break_s = minutes * 60 or None
        self._break_alerted = bool(self.break_s and self.cur_pause >= self.break_s)
        for i in range(len(self.ev) - 1, -1, -1):        # the planned length is kept with the break's event
            if self.ev[i][1] == "pause":
                self.ev[i] = self.ev[i][:3] + (minutes * 60,)
                break
        self._show_pause()

    def _break_over(self):
        self._break_alerted = True
        if self._cycle_pending:                         # focus cycles: straight into the next countdown
            if self.setting("break_sound") and winsound is not None:
                try:
                    winsound.MessageBeep(0x40)
                except Exception:
                    pass
            self._toggle()
            self._bring_forward()
            self.notice(f"cycle {self.cycle_n + 1}: focus for {dur(self.cycle_len)}", 10)
            return
        self._bring_forward()
        self.notice("break's over: press resume, Space or Insert", 20)
        if self.setting("break_sound") and winsound is not None:
            try:
                winsound.MessageBeep(0x40)               # MB_ICONASTERISK: the gentle Windows chime
            except Exception:
                pass

    def _on_configure(self, e):
        if e.widget is self and self.state() == "zoomed":
            self.state("normal")
            if not self.full:
                self.after(10, self.toggle_fullscreen)

    def toggle_fullscreen(self):
        """F11 or 'full screen': a big clock and bar filling the screen. Esc or F11 goes back."""
        if self.mini is not None and self.mini.winfo_exists():
            return
        self.full = not self.full
        self.attributes("-fullscreen", self.full)
        if self.full:
            self.clock.config(font=(self.thin, self._clock_size(full=True)))
            self.bar_scale = 3.0
            self.top_pad.config(height=self._full_pad)
            self.full_link.pack(side="left", padx=8)
        else:
            self.f_clock = (self.thin, self._clock_size())          # maybe on another screen now
            self.clock.config(font=self.f_clock)
            self.bar_scale = 1.0
            self.top_pad.config(height=1)
            self.full_link.pack_forget()
            self.after(200, lambda: enable_maximize(self))     # leaving full screen resets the window frame
        self.bar.config(width=int(240 * self.k * self.bar_scale), height=int(26 * self.k * (1.4 if self.full else 1)))
        self._layout_dial()
        self._show_tag()
        if self.running:
            self._draw_bar()

    def _escape(self):
        if self.full:
            self.toggle_fullscreen()
        else:
            self._stop("manual")

    # ------------------------------------------------------------ strict mode, focus cycles, break nudges
    def _locked(self):
        """Strict countdown in progress: no pausing until it reaches zero."""
        return bool(self.running and not self.paused and self.mode == "countdown" and self.setting("strict")
                    and not self.overtime and self.elapsed < self.planned)

    def _cycle_done(self):
        """A focus cycle reached zero: start its break by itself (a long one every Nth cycle)."""
        self.cycle_n += 1
        every = self.setting("cycle_every")
        long_break = bool(every) and self.cycle_n % every == 0
        minutes = self.setting("long_break_min") if long_break else (self.setting("break_min") or 5)
        self._cycle_pending = True
        self._pending_break = minutes * 60
        self._toggle()
        self._bring_forward()
        self.notice(f"cycle {self.cycle_n} done  ·  {minutes}-minute {'long ' if long_break else ''}break", 15)

    def _next_cycle(self):
        """The break is over (or you resumed early): the next countdown starts from here."""
        self._cycle_pending = False
        self.cycle_start = self.elapsed
        self.planned = self.elapsed + self.cycle_len


def main():
    if already_running():
        return
    enable_dpi_awareness()
    App().mainloop()
