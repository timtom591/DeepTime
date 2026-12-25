"""Dialogs: add / edit / delete a session, and set goals."""
import tkinter as tk
from datetime import datetime, date, timedelta

from .winapi import style_window
from .config import BG, FG, DIM, ACCENT2, RED, ACCENT, GREEN
from .util import dur, parse_duration, mix
from .widgets import hatch, link, entry, TagMenu, StarRating, HintEntry, PillButton, Segmented, round_rect


class _Dialog(tk.Toplevel):
    def __init__(self, master, app, title):
        super().__init__(master)
        style_window(self)
        self.app = app
        self.title(title)
        self.configure(bg=BG, padx=int(28 * app.k), pady=int(20 * app.k))
        self.resizable(False, False)
        self.transient(master)
        self.f_ui, self.f_small, self.f_head = app.f_ui, app.f_small, (app.ui, 13)
        self.bind("<Escape>", lambda e: self.destroy())
        tk.Label(self, text=title, bg=BG, fg=FG, font=(app.ui, 18, "bold"), anchor="w").pack(fill="x", pady=(0, 8))

    def caption(self, text, parent=None, pady=(10, 2)):
        tk.Label(parent or self, text=text, bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x", pady=pady)

    def footer(self, buttons):
        self.err = tk.Label(self, text="", bg=BG, fg=RED, font=self.f_small, anchor="w", wraplength=int(340 * self.app.k))
        self.err.pack(fill="x", pady=(10, 0))
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", pady=(8, 0))
        out = {}
        for text, cmd, colour, side in buttons:            # Apple-style pills: main action filled, delete in red
            kind = "destructive" if colour == RED else "primary" if colour in (ACCENT, ACCENT2, GREEN) else "plain"
            label = text[:1].upper() + text[1:]
            w = PillButton(row, label, cmd, self.f_ui, kind, self.app.k)
            w.pack(side=side, padx=(0, 10) if side == "left" else (10, 0))
            out[text] = w
        return out

    def error(self, msg):
        self.err.config(text=msg)


class SessionDialog(_Dialog):
    """Add a session by hand, or edit / delete an existing one."""

    def __init__(self, master, store, app, sid=None, on_saved=None):
        super().__init__(master, app, "Edit session" if sid else "Add session")
        self.store, self.sid, self.on_saved = store, sid, on_saved
        s = store.get_session(sid) if sid else None
        start = (datetime.fromisoformat(s["start_ts"]) if s else
                 datetime.now().replace(second=0, microsecond=0) - timedelta(hours=1))
        self.orig = dict(date=f"{start:%Y-%m-%d}", time=f"{start:%H:%M}",
                         focus=dur(s["duration_s"]).replace(" ", "") if s else "")
        self.tag = s["label"] if s else app.cur_tag
        self.rating = s["focus_rating"] if s else None
        self.menu = None
        if s and (s.get("pause_count") or 0) > 0:
            self.caption("Changing the start or focus time replaces this session's pause history.", pady=(0, 4))

        r = tk.Frame(self, bg=BG)
        r.pack(fill="x")
        for text, attr, val, width in (("Date  (YYYY-MM-DD)", "e_date", self.orig["date"], 12),
                                       ("Start  (HH:MM)", "e_time", self.orig["time"], 7),
                                       ("Focus time  (e.g. 90m, 1h30)", "e_focus", self.orig["focus"], 10)):
            col = tk.Frame(r, bg=BG)
            col.pack(side="left", padx=(0, 14))
            self.caption(text, col)
            e = entry(col, self.f_ui, val, width)
            e.pack(anchor="w", ipady=3)
            setattr(self, attr, e)

        self.caption("Tag")
        self.tag_lbl = link(self, "", self._tag_menu, self.f_ui, FG, anchor="w")
        self.tag_lbl.pack(anchor="w")
        self._show_tag()

        self.caption("Focus rating  ·  left half of a star for a half star, click again to clear")
        self.stars = StarRating(self, app.k, self.rating, self._set_rating, size=20)
        self.stars.pack(anchor="w", pady=(2, 0))

        self.caption("Note")
        self.e_note = entry(self, self.f_ui, (s or {}).get("note") or "", 44)
        self.e_note.pack(fill="x", ipady=3)

        buttons = [("save", self.save, ACCENT2, "left"), ("cancel", self.destroy, DIM, "left")]
        if sid:
            buttons.append(("delete", self.delete, RED, "right"))
        self.btns = self.footer(buttons)
        self.confirm = False
        self.overlap_ok = False
        self.bind("<Return>", lambda e: self.save())
        self.e_focus.focus_set() if not sid else None
        self.grab_set()

    def _show_tag(self):
        self.tag_lbl.config(text=("\u25cf  " + self.tag) if self.tag else "+  Add tag")
        self.tag_lbl.base = FG if self.tag else DIM
        self.tag_lbl.config(fg=self.tag_lbl.base)

    def _tag_menu(self):
        if self.menu is not None and self.menu.winfo_exists():
            self.menu.destroy()
            return
        self.grab_release()
        self.menu = TagMenu(self, self.store, self.f_ui, self.f_small, self.tag, self._set_tag, anchor=self.tag_lbl)

    def _set_tag(self, name):
        self.tag = name
        self._show_tag()
        self.grab_set()

    def _set_rating(self, n):
        self.rating = n

    def save(self):
        if self.menu is not None and self.menu.winfo_exists():
            return
        d, t, f = self.e_date.get().strip(), self.e_time.get().strip(), self.e_focus.get().strip()
        try:
            start = datetime.strptime(f"{d} {t}", "%Y-%m-%d %H:%M")
        except ValueError:
            return self.error("Date must look like 2026-11-21 and start like 14:30.")
        try:
            focus = parse_duration(f, "m")
        except ValueError:
            focus = None
        if not focus or not 60 <= focus <= 16 * 3600:
            return self.error("Focus time must be between 1 minute and 16 hours, e.g. 90m or 1h30.")
        if start + timedelta(seconds=focus) > datetime.now() + timedelta(minutes=1):
            return self.error("That session would end in the future.")
        clash = self.store.overlapping(start, start + timedelta(seconds=focus), exclude=self.sid)
        if clash and not self.overlap_ok:
            _, a, b, lab = clash[0]
            self.overlap_ok = True
            return self.error(f"This overlaps your {a:%H:%M}–{b:%H:%M} session" + (f" (#{lab})" if lab else "") +
                              ", so that time would count twice. Click save again to keep it anyway.")
        note = self.e_note.get().strip() or None
        if self.sid:
            same_start = d == self.orig["date"] and t == self.orig["time"]
            same_focus = f.replace(" ", "") == self.orig["focus"]
            self.store.edit_session(self.sid, self.tag, self.rating, note,
                                    start=None if same_start else start,
                                    focus_s=None if same_focus else focus)
        else:
            self.store.add_manual(start, focus, self.tag, self.rating, note)
        self._done()

    def delete(self):
        if not self.confirm:
            self.confirm = True
            self.btns["delete"].config(text="click again to delete")
            return
        self.store.trash_session(self.sid)          # restorable for 30 days (stats -> Recent sessions -> trash)
        self._done()

    def _done(self):
        cb = self.on_saved
        self.destroy()
        if cb:
            cb()


class GoalsDialog(_Dialog):
    """Daily and weekly goals, plus per-tag weekly goals and deadline targets."""

    def __init__(self, master, store, app, on_saved=None):
        super().__init__(master, app, "Goals")
        self.store, self.on_saved = store, on_saved
        g, dls, colours = store.goals(), store.deadlines(), store.tag_colors()
        self.caption("Times in hours, e.g. 4, 4h30 or 90m. Dates as YYYY-MM-DD. Leave blank for none.", pady=(0, 8))
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x")
        self.fields = {}
        for r, (text, key) in enumerate((("Daily goal", ("", "day")), ("Weekly goal", ("", "week")))):
            tk.Label(top, text=text, bg=BG, fg=FG, font=self.f_ui, anchor="w").grid(
                row=r, column=0, sticky="w", pady=3, padx=(0, 16))
            e = entry(top, self.f_ui, self._hours(g.get(key)), 8)
            e.grid(row=r, column=1, sticky="w", ipady=3)
            self.fields[key] = e
            if key == ("", "week"):                              # what you have actually been doing lately
                avg, weeks = self._recent_weeks(store)
                if weeks:
                    sug = max(3600, round(avg * 1.1 / 3600) * 3600)
                    hint = tk.Frame(top, bg=BG)
                    hint.grid(row=r, column=2, sticky="w", padx=(14, 0))
                    tk.Label(hint, text=f"your last {weeks} weeks averaged {dur(avg)}  \u00b7  suggested {dur(sug)}",
                             bg=BG, fg=DIM, font=self.f_small).pack(side="left")
                    link(hint, "Use", lambda e=e, s=sug: (e.delete(0, "end"), e.insert(0, self._hours(s)),
                                                         e.event_generate("<KeyRelease>")),
                         self.f_small, ACCENT2).pack(side="left", padx=(8, 0))
        self.rows, self._tag_order = {}, []
        tags = store.tags()
        if tags:                                              # how per-tag weekly goals are set
            mode_row = tk.Frame(self, bg=BG)
            mode_row.pack(fill="x", pady=(14, 0))
            tk.Label(mode_row, text="Per-tag weekly goals", bg=BG, fg=FG, font=self.f_ui).pack(side="left")
            self.mode = Segmented(mode_row, [("hours", "Hours"), ("share", "Share of weekly goal")],
                                  app.setting("goal_mode"), None, self.f_small, app.k)
            self.mode.on_change = self._set_mode
            self.mode.pack(side="left", padx=(16, 0))
            self.share_box = tk.Frame(self, bg=BG)
            self.caption("Per tag  ·  a deadline target counts focus from the 'from' date (default today) "
                         "up to and including the due date", pady=(16, 4))
            grid = tk.Frame(self, bg=BG)
            grid.pack(fill="x")
            for col, text in enumerate(("", "Weekly goal", "Deadline target", "Due", "From")):
                tk.Label(grid, text=text, bg=BG, fg=DIM, font=self.f_small, anchor="w").grid(
                    row=0, column=col, sticky="w", padx=(0, 12))
            for r, t in enumerate(tags, start=1):
                tk.Label(grid, text="#" + t, bg=BG, fg=colours.get(t) or FG, font=self.f_ui, anchor="w").grid(
                    row=r, column=0, sticky="w", padx=(0, 12), pady=3)
                self._tag_order.append(t)
                dl = dls.get(t)
                cells = []
                for col, (val, width) in enumerate(((self._hours(g.get((t, "week"))), 8),
                                                     (self._hours(dl[0]) if dl else "", 8),
                                                     (dl[1].isoformat() if dl else "", 11),
                                                     (dl[2].isoformat() if dl else "", 11)), start=1):
                    e = entry(grid, self.f_ui, val, width)
                    e.grid(row=r, column=col, sticky="w", padx=(0, 12), ipady=3)
                    cells.append(e)
                self.rows[t] = cells
            self._build_shares(g, colours)
            for ev in ("<KeyRelease>", "<FocusOut>"):              # the weekly goal changed: re-share it
                self.fields[("", "week")].bind(ev, lambda e: self._apply_shares(), add="+")
            self._set_mode(app.setting("goal_mode"))
        self.footer([("save", self.save, ACCENT2, "left"), ("cancel", self.destroy, DIM, "left")])
        self.bind("<Return>", lambda e: self.save())
        self.grab_set()

    @staticmethod
    def _recent_weeks(store):
        """(average focus per week, weeks counted) over the last 4 full weeks you studied in."""
        from datetime import timedelta
        from .util import week_start
        this = week_start(date.today())
        totals = {}
        for start, secs, *_ in store.sessions():
            w = week_start(start.date())
            if this - timedelta(weeks=4) <= w < this:
                totals[w] = totals.get(w, 0) + secs
        vals = [v for v in totals.values() if v > 0]
        return (sum(vals) / len(vals), len(vals)) if vals else (0, 0)

    @staticmethod
    def _hours(s):
        return dur(s).replace(" ", "") if s else ""

    # ---- share mode: sliders that always add up to 100%
    def _build_shares(self, g, colours):
        tags = self._tag_order
        now = {t: g.get((t, "week")) or 0 for t in tags}
        tot = sum(now.values())
        self.shares = {t: (now[t] / tot * 100 if tot else 100 / len(tags)) for t in tags}
        hint = tk.Frame(self.share_box, bg=BG)
        hint.pack(fill="x", pady=(6, 4))
        tk.Label(hint, text="set the ones you care about (they stay put); the ones marked auto share what's left",
                 bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(side="left")
        link(hint, "Split evenly", self._split_evenly, self.f_small, ACCENT2).pack(side="left", padx=(12, 0))
        self.touched = []                                    # sliders you set, oldest first
        self.sliders, self.share_labels, self.share_boxes = {}, {}, {}
        for t in tags:
            row = tk.Frame(self.share_box, bg=BG)
            row.pack(fill="x", pady=2)
            tk.Label(row, text="#" + t, bg=BG, fg=colours.get(t) or FG, font=self.f_ui, width=12, anchor="w").pack(side="left")
            sl = ShareSlider(row, self.shares[t], colours.get(t) or ACCENT, lambda v, t=t: self._move(t, v), self.app.k)
            sl.pack(side="left", padx=(0, 10))
            box = entry(row, self.f_small, "", 4)                 # type an exact share
            box.pack(side="left", ipady=2)
            box.bind("<Return>", lambda e, t=t: (self._typed(t), "break")[1])   # Enter applies the %, it doesn't save
            box.bind("<FocusOut>", lambda e, t=t: self._typed(t))
            tk.Label(row, text="%", bg=BG, fg=DIM, font=self.f_small).pack(side="left", padx=(2, 10))
            lab = tk.Label(row, text="", bg=BG, fg=FG, font=self.f_small, anchor="w")
            lab.pack(side="left")
            self.sliders[t], self.share_labels[t], self.share_boxes[t] = sl, lab, box

    def _typed(self, tag):
        """A percentage typed in a box: move that slider there (the others make room)."""
        text = self.share_boxes[tag].get().strip().rstrip("%")
        try:
            value = float(text)
        except ValueError:
            self._apply_shares()                                   # not a number: put the real value back
            return
        if abs(value - self.shares.get(tag, 0)) > 0.04:
            self._move(tag, value)

    def _split_evenly(self):
        self.touched = []
        for t in self.shares:
            self.shares[t] = 100.0 / len(self.shares)
        for t, sl in self.sliders.items():
            sl.set(self.shares[t])
        self._apply_shares()

    def _move(self, tag, value):
        """One slider moved. Sliders you have already set stay where you put them; only the untouched (auto)
        ones share what is left. If every other one has been set, the one set longest ago gives way."""
        others = [t for t in self.shares if t != tag]
        if not others:
            self.shares[tag] = 100.0
        else:
            if tag in self.touched:
                self.touched.remove(tag)
            self.touched.append(tag)
            free = [t for t in others if t not in self.touched] or [next(t for t in self.touched if t != tag)]
            locked = sum(self.shares[t] for t in others if t not in free)
            value = max(0.0, min(100.0 - locked, value))     # can't take what the set ones already hold
            left = 100.0 - locked - value
            pool = sum(self.shares[t] for t in free)
            for t in free:
                self.shares[t] = (self.shares[t] / pool * left) if pool > 0 else left / len(free)
            self.shares[tag] = value
        for t, sl in self.sliders.items():
            sl.set(self.shares[t])
        self._apply_shares()

    def _apply_shares(self):
        if getattr(self, "mode", None) is None or self.mode.value != "share":
            return
        try:
            weekly = parse_duration(self.fields[("", "week")].get(), "h") or 0
        except ValueError:
            weekly = 0
        for t, cells in self.rows.items():
            secs = weekly * self.shares.get(t, 0) / 100
            e = cells[0]
            e.config(state="normal")
            e.delete(0, "end")
            e.insert(0, self._hours(secs) if weekly else "")
            e.config(state="readonly", readonlybackground=e.cget("bg"), fg=DIM)   # locked, but still dark
            box = self.share_boxes[t]
            if self.focus_get() is not box:                       # don't overwrite what you're typing
                box.delete(0, "end")
                box.insert(0, f"{self.shares.get(t, 0):.1f}".rstrip("0").rstrip("."))
            self.share_labels[t].config(text=(dur(secs) if weekly else "set a weekly goal")
                                        + ("" if t in getattr(self, "touched", []) else "  \u00b7  auto"),
                                        fg=FG if t in getattr(self, "touched", []) else DIM)

    def _set_mode(self, mode):
        self.mode.set(mode)
        self.app.set_setting("goal_mode", mode)
        if mode == "share":
            self.share_box.pack(fill="x", after=self.mode.master)
            self._apply_shares()
        else:
            self.share_box.pack_forget()
            for cells in self.rows.values():
                cells[0].config(state="normal", fg=FG)

    def save(self):
        today = date.today()
        if getattr(self, "mode", None) is not None and self.mode.value == "share":
            try:
                weekly = parse_duration(self.fields[("", "week")].get(), "h")
            except ValueError:
                weekly = None
            if not weekly:                                   # shares of nothing would wipe every tag's goal
                return self.error("Share mode splits your weekly goal between tags: set a weekly goal first.")
            self._apply_shares()                             # hours from the weekly goal as it is right now
        try:
            overall = {k: parse_duration(e.get(), "h") for k, e in self.fields.items()}
        except ValueError:
            return self.error("Couldn't read a goal. Use something like 4, 4h30 or 90m.")
        per = {}
        for t, (wk, tgt, due, since) in self.rows.items():
            try:
                weekly, target = parse_duration(wk.get(), "h"), parse_duration(tgt.get(), "h")
            except ValueError:
                return self.error(f"#{t}: couldn't read a time. Use something like 6, 6h30 or 90m.")
            d = s = None
            if target:
                try:
                    d = date.fromisoformat(due.get().strip())
                    s = date.fromisoformat(since.get().strip()) if since.get().strip() else today
                except ValueError:
                    return self.error(f"#{t}: dates must look like {today.isoformat()}, and a target needs a due date.")
                if d < s:
                    return self.error(f"#{t}: the due date is before the 'from' date.")
            elif due.get().strip():
                return self.error(f"#{t}: add a deadline target in hours for that due date, or clear the date.")
            per[t] = (weekly, target, d, s)
        for (tag, period), v in overall.items():
            self.store.set_goal(tag, period, v)
        for t, (weekly, target, d, s) in per.items():
            self.store.set_goal(t, "week", weekly)
            self.store.set_deadline(t, target, d, s)
        cb = self.on_saved
        self.destroy()
        if cb:
            cb()


class TrashDialog(_Dialog):
    """Deleted sessions, kept for 30 days: restore them or delete them for good."""

    def __init__(self, master, app, on_change):
        super().__init__(master, app, "Trash")
        self.on_change = on_change
        self.caption("Deleted sessions stay here for 30 days, then go for good.")
        self.rows = tk.Frame(self, bg=BG)
        self.rows.pack(fill="x", pady=(6, 0))
        self._foot = self.footer([("empty trash", self._empty, RED, "left"), ("done", self.destroy, ACCENT2, "right")])
        self.render()

    def render(self):
        for w in self.rows.winfo_children():
            w.destroy()
        items = self.app.store.trashed()
        if not items:
            tk.Label(self.rows, text="The trash is empty", bg=BG, fg=DIM, font=self.f_small, anchor="w").pack(fill="x")
            if getattr(self, "_foot", None) and "empty trash" in self._foot:   # nothing to empty
                self._foot["empty trash"].pack_forget()
        for sid, st, secs, label, note, _deleted in items[:40]:
            r = tk.Frame(self.rows, bg=BG)
            r.pack(fill="x", pady=2)
            when = datetime.fromisoformat(st)
            text = f"{when:%a %d %b %H:%M}   {dur(secs)}   " + (f"#{label}" if label else "untagged")
            tk.Label(r, text=text, bg=BG, fg=FG, font=self.f_ui, width=34, anchor="w").pack(side="left")
            link(r, "restore", lambda i=sid: self._restore(i), self.f_small, ACCENT2).pack(side="left", padx=(0, 12))
            link(r, "delete forever", lambda i=sid: self._forever(i), self.f_small).pack(side="left")
            if note:
                tk.Label(self.rows, text="“" + note[:60] + "”", bg=BG, fg=DIM, font=self.f_small,
                         anchor="w").pack(fill="x", padx=(16, 0))

    def _changed(self):
        self.render()
        self.on_change()

    def _restore(self, sid):
        self.app.store.restore_session(sid)
        self._changed()

    def _forever(self, sid):
        self.app.store.delete_session(sid)
        self._changed()

    def _empty(self):
        self.app.store.empty_trash()
        self._changed()


class SearchDialog(_Dialog):
    """Find sessions by a word in their note or tag."""

    def __init__(self, master, app, on_search):
        super().__init__(master, app, "Search sessions")
        self.on_search = on_search
        self.caption("Searches your notes and tags, e.g. problem set, week 7, essay")
        self.entry = HintEntry(self, self.f_ui, "Search notes and tags", width=30)
        self.entry.pack(fill="x", ipady=3, pady=(6, 0))
        self.entry.bind("<Return>", lambda e: self._go())
        self.footer([("search", self._go, ACCENT2, "left"), ("cancel", self.destroy, DIM, "right")])
        self.after(50, self.entry.focus_set)

    def _go(self):
        text = self.entry.value().strip()
        if text:
            self.on_search(text)
            self.destroy()



class SessionDetails(_Dialog):
    """One session in detail: a large timeline and every piece of it with its clock times."""

    def __init__(self, master, app, sid):
        from datetime import timedelta
        from .insights import session_segments, segment_counts
        row = app.store.get_session(sid)
        super().__init__(master, app, "Session")
        start = datetime.fromisoformat(row["start_ts"])
        segs = session_segments(app.store.session_events(sid))
        tag = row.get("label")
        self.caption(f"{start:%A %d %B}  \u00b7  {start:%H:%M}\u2013{datetime.fromisoformat(row['end_ts']):%H:%M}  \u00b7  "
                     + (("#" + tag) if tag else "untagged"))
        k = app.k
        focus_col = (app.store.tag_colors().get(tag) or ACCENT) if tag else mix(FG, BG, 0.5)
        stripe = {"pause": mix(FG, BG, 0.45), "break": GREEN}
        segs = [sg for sg in segs if sg[0] != "sleep"]         # sleep is left out
        w, h = int(440 * k), int(16 * k)
        cv = tk.Canvas(self, width=w, height=h, bg=BG, highlightthickness=0)
        cv.pack(pady=(8, 10), anchor="w")
        total = max([b for _, _, b in segs] or [1]) or 1
        cv.create_rectangle(0, 0, w, h, fill=mix(FG, BG, 0.9), outline="")
        for kind, a, b in segs:
            x0, x1 = w * a / total, max(w * b / total, w * a / total + 2)
            if kind == "focus":
                cv.create_rectangle(x0, 0, x1, h, fill=focus_col, outline="")
            else:
                hatch(cv, x0, 0, x1, h, stripe[kind], gap=5 * k, width=max(1, 1.5 * k))
        n_p, p_s, n_b, b_s, sl = segment_counts(segs)
        f_s = sum(b - a for kind, a, b in segs if kind == "focus")
        self.caption(f"Focus {dur(f_s)}  \u00b7  {n_p} pause{'s' * (n_p != 1)} {dur(p_s)}"
                     + (f"  \u00b7  {n_b} break{'s' * (n_b != 1)} {dur(b_s)}" if n_b else ""))
        lst = tk.Frame(self, bg=BG)
        lst.pack(fill="x", pady=(8, 0))
        for kind, a, b in segs[:24]:
            r = tk.Frame(lst, bg=BG)
            r.pack(fill="x")
            tk.Label(r, text="\u25a0" if kind == "focus" else "\u25a8", bg=BG, fg=focus_col if kind == "focus" else stripe[kind], font=self.f_small).pack(side="left", padx=(0, 6))
            tk.Label(r, text=f"{start + timedelta(seconds=a):%H:%M}\u2013{start + timedelta(seconds=b):%H:%M}",
                     bg=BG, fg=DIM, font=self.f_small, width=12, anchor="w").pack(side="left")
            tk.Label(r, text=kind.capitalize(), bg=BG, fg=FG, font=self.f_small, width=7, anchor="w").pack(side="left")
            tk.Label(r, text=dur(b - a), bg=BG, fg=FG, font=self.f_small, anchor="w").pack(side="left")
        if len(segs) > 24:
            self.caption(f"\u2026 and {len(segs) - 24} more pieces")
        if row.get("note"):
            self.caption("\u201c" + row["note"] + "\u201d", pady=(10, 0))
        self.footer([("Edit session", lambda: (self.destroy(), SessionDialog(master, app.store, app, sid)), ACCENT2, "left"),
                     ("Done", self.destroy, DIM, "left")])



class ShareSlider(tk.Canvas):
    """A slider from 0 to 100 in a tag's colour (Goals, share mode)."""

    def __init__(self, master, value, colour, on_change, k):
        self.k, self.value, self.colour, self.on_change = k, value, colour, on_change
        self.w, self.h = int(220 * k), int(22 * k)
        super().__init__(master, width=self.w, height=self.h, bg=BG, highlightthickness=0, cursor="hand2")
        for ev in ("<Button-1>", "<B1-Motion>"):
            self.bind(ev, self._drag)
        self.draw()

    def _drag(self, e):
        pad = self.h / 2
        self.on_change((min(max(e.x, pad), self.w - pad) - pad) / (self.w - 2 * pad) * 100)

    def set(self, value):
        self.value = value
        self.draw()

    def draw(self):
        self.delete("all")
        pad, mid = self.h / 2, self.h / 2
        x = pad + (self.w - 2 * pad) * self.value / 100
        round_rect(self, pad - 3, mid - 3, self.w - pad + 3, mid + 3, 3, fill=mix(FG, BG, 0.85), outline="")
        round_rect(self, pad - 3, mid - 3, max(x, pad + 3), mid + 3, 3, fill=self.colour, outline="")
        r = self.h / 2 - 2
        self.create_oval(x - r, mid - r, x + r, mid + r, fill="#FFFFFF", outline="")
