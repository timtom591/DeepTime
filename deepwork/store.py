"""All database access. The UI never touches SQL directly."""
import csv
import socket
import re
import sqlite3
from datetime import datetime, date, timedelta
from pathlib import Path

from .config import (FROZEN, APP_VERSION, DB_PATH, BACKUPS_KEPT, MIN_SESSION_S, TAG_COLORS,
                     AVG_LAST_N)
from .util import now_iso, decreasing_weighted_avg

SCHEMA_VERSION = 7
DONE = "status IN ('done','recovered')"   # sessions that count towards stats

SESSION_COLS = {"score": "REAL", "topic_id": "INTEGER", "finished": "INTEGER", 
    "start_ts": "TEXT", "end_ts": "TEXT",
    "duration_s": "INTEGER",              # focused seconds (pauses and sleep excluded)
    "paused_s": "INTEGER", "gap_s": "INTEGER",
    "input_active_s": "INTEGER",          # legacy, no longer recorded
    "mode": "TEXT",                       # timer | countdown | manual
    "planned_s": "INTEGER", "completed": "INTEGER",
    "status": "TEXT",                     # done | short | recovered
    "stop_reason": "TEXT",                # manual | countdown_done | window_closed | shutdown | added
    "pause_count": "INTEGER", "longest_stretch_s": "INTEGER",
    "focus_rating": "INTEGER", "label": "TEXT",
    "note": "TEXT",                       # one-line "what did I get done"
    "manual": "INTEGER",                  # 1 if added by hand
    "edited_ts": "TEXT",                  # last manual edit
    "tz_offset": "TEXT", "host": "TEXT", "app_version": "TEXT",
}


class Store:
    def __init__(self, path=None, backup=True):
        self.path = Path(path or DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # timeout: if antivirus or a backup tool holds the file for a moment, wait instead of failing
        self.c = sqlite3.connect(self.path, timeout=5)
        self.c.execute("PRAGMA journal_mode=DELETE")   # one file, nothing pending in side files
        self.healthy = self._quick_check(self.c)
        if not self.healthy:                           # damaged file: leave it alone; the app offers a restore
            return
        if not (FROZEN and self._checked_by() == APP_VERSION):     # once per version in the built app, always in development
            self._backup_before_upgrade()
            self._migrate()
            self.set("checked_by", APP_VERSION)
        if backup:
            self.daily_backup()

    def _checked_by(self):
        """The version that last brought this file up to date."""
        try:
            row = self.c.execute("SELECT value FROM settings WHERE key = 'checked_by'").fetchone()
            return row and row[0]
        except sqlite3.DatabaseError:                  # a new file: nothing in it yet
            return None

    @staticmethod
    def _quick_check(conn):
        try:
            return conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        except sqlite3.DatabaseError:
            return False

    def _backup_before_upgrade(self):
        """Before the app changes the database format, keep a copy of it as it was."""
        old = self.c.execute("PRAGMA user_version").fetchone()[0]
        has_data = self.c.execute("SELECT 1 FROM sqlite_master WHERE name = 'sessions'").fetchone()
        if has_data and 0 < old < SCHEMA_VERSION:
            bdir = self.path.parent / "backups"
            bdir.mkdir(exist_ok=True)
            b = sqlite3.connect(bdir / f"before-upgrade-v{old}-to-v{SCHEMA_VERSION}.db")
            try:
                self.c.backup(b)
            finally:
                b.close()

    def healthy_backups(self):
        """Backups that pass the health check, newest first."""
        out = []
        for p in sorted((self.path.parent / "backups").glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                conn = sqlite3.connect(p)
                ok = self._quick_check(conn)
                conn.close()
            except sqlite3.DatabaseError:
                ok = False
            if ok:
                out.append(p)
        return out

    def restore(self, backup, label="damaged"):
        """Swap in a backup; the file it replaces is kept beside it (never deleted)."""
        import shutil
        self.c.close()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.path.replace(self.path.with_name(f"deepwork-{label}-{stamp}.db"))
        shutil.copy2(backup, self.path)
        self.__init__(self.path)

    # ------------------------------------------------------------ schema
    def _migrate(self):
        c = self.c
        c.execute("CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY AUTOINCREMENT)")
        have = {r[1] for r in c.execute("PRAGMA table_info(sessions)")}
        for col, typ in SESSION_COLS.items():
            if col not in have:
                c.execute(f"ALTER TABLE sessions ADD COLUMN {col} {typ}")
        c.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL REFERENCES sessions(id),
                ts TEXT NOT NULL, kind TEXT NOT NULL, elapsed_s REAL, value REAL);
            CREATE TABLE IF NOT EXISTS samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL REFERENCES sessions(id),
                ts TEXT NOT NULL, state TEXT NOT NULL, elapsed_s REAL,
                idle_s REAL, app TEXT, title TEXT);
            CREATE TABLE IF NOT EXISTS tags (
                name TEXT PRIMARY KEY, created_ts TEXT, archived INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS goals (
                tag TEXT NOT NULL DEFAULT '',     -- '' = overall
                period TEXT NOT NULL,             -- day | week
                target_s INTEGER NOT NULL,
                PRIMARY KEY (tag, period));
            CREATE INDEX IF NOT EXISTS idx_s_start ON sessions(start_ts);
            CREATE INDEX IF NOT EXISTS idx_e_sess  ON events(session_id);
            CREATE INDEX IF NOT EXISTS idx_sm_sess ON samples(session_id);

            DROP VIEW IF EXISTS v_sessions;
            CREATE VIEW v_sessions AS
            SELECT *, date(start_ts) AS day,
                   CAST(strftime('%w', start_ts) AS INT) AS weekday,
                   CAST(strftime('%H', start_ts) AS INT) AS start_hour,
                   strftime('%Y-%W', start_ts) AS year_week,
                   duration_s / 60.0 AS minutes
            FROM sessions;

            DROP VIEW IF EXISTS v_focus_intervals;
            CREATE VIEW v_focus_intervals AS
            SELECT session_id, ts AS from_ts, nxt AS to_ts,
                   (julianday(nxt) - julianday(ts)) * 86400 AS seconds
            FROM (SELECT session_id, kind, ts,
                         LEAD(ts) OVER (PARTITION BY session_id ORDER BY id) AS nxt FROM events)
            WHERE kind IN ('start', 'resume') AND nxt IS NOT NULL;

            DROP VIEW IF EXISTS v_hourly;
            CREATE TABLE IF NOT EXISTS deadlines (
                tag TEXT PRIMARY KEY,
                target_s INTEGER NOT NULL,        -- total focus wanted
                due TEXT NOT NULL,                -- YYYY-MM-DD, inclusive
                since TEXT NOT NULL);             -- YYYY-MM-DD, sessions counted from here
        """)
        c.execute("CREATE TABLE IF NOT EXISTS calendar_events (start_ts TEXT NOT NULL, end_ts TEXT NOT NULL, summary TEXT)")
        for table, extra in (("topics", "rating INTEGER, rated_ts TEXT"), ("todo_papers", "done_ts TEXT")):
            c.execute(f"CREATE TABLE IF NOT EXISTS {table} (id INTEGER PRIMARY KEY, tag TEXT NOT NULL, name TEXT NOT NULL, "
                      f"{extra}, pos INTEGER, UNIQUE (tag, name))")
        c.execute("CREATE INDEX IF NOT EXISTS idx_s_topic ON sessions(topic_id)")
        c.execute("CREATE TABLE IF NOT EXISTS pause_reasons (session_id INTEGER, ts TEXT, reason TEXT, secs INTEGER)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_pr_sess ON pause_reasons(session_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_cal_start ON calendar_events(start_ts)")   # timelines look up by time
        c.execute("CREATE INDEX IF NOT EXISTS idx_e_sess_ts ON events(session_id, ts)")      # one session's events, in order
        # goal history: each change with the day it took effect, so past days are judged by the goal they had
        c.execute("CREATE TABLE IF NOT EXISTS goal_history (tag TEXT NOT NULL, period TEXT NOT NULL, since TEXT NOT NULL, "
                  "target_s INTEGER NOT NULL, PRIMARY KEY (tag, period, since))")
        if not c.execute("SELECT 1 FROM goal_history LIMIT 1").fetchone():      # today's goals applied all along
            c.execute("INSERT INTO goal_history (tag, period, since, target_s) "
                      "SELECT tag, period, '0001-01-01', target_s FROM goals")
        cols = {r[1] for r in c.execute("PRAGMA table_info(sessions)")}
        if "deleted_ts" not in cols:                 # v7: trash (deleted sessions kept 30 days)
            c.execute("ALTER TABLE sessions ADD COLUMN deleted_ts TEXT")
            c.execute("ALTER TABLE sessions ADD COLUMN deleted_status TEXT")
        old = [r[0] for r in c.execute("SELECT id FROM sessions WHERE status = 'deleted' AND deleted_ts < ?",
                                       (now_iso(datetime.now() - timedelta(days=30)),))]
        for sid in old:
            for table, col in (("samples", "session_id"), ("events", "session_id"), ("sessions", "id")):
                c.execute(f"DELETE FROM {table} WHERE {col} = ?", (sid,))
        if "color" not in {r[1] for r in c.execute("PRAGMA table_info(tags)")}:
            c.execute("ALTER TABLE tags ADD COLUMN color TEXT")
        if c.execute("PRAGMA user_version").fetchone()[0] < 6:
            c.execute("DELETE FROM samples")   # foreground-window logging was removed in v6: erase it
            c.commit()
            c.execute("VACUUM")                # and make sure it is gone from the file itself
        c.execute("UPDATE sessions SET status = 'short' WHERE status = 'running'")   # legacy rows
        c.execute("INSERT OR IGNORE INTO tags (name, created_ts) SELECT label, MIN(start_ts) "
                  "FROM sessions WHERE label IS NOT NULL GROUP BY label")
        c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        c.commit()
        self._assign_colors()

    def daily_backup(self):
        """One snapshot per day in backups/ next to the database, keeping the last BACKUPS_KEPT."""
        try:
            bdir = self.path.parent / "backups"
            bdir.mkdir(exist_ok=True)
            dest = bdir / f"deepwork-{date.today().isoformat()}.db"
            if not dest.exists():
                b = sqlite3.connect(dest)        # (a with-block would commit but not close it)
                try:
                    self.c.backup(b)
                finally:
                    b.close()
            for old in sorted(bdir.glob("deepwork-*.db"))[:-BACKUPS_KEPT]:
                old.unlink()
        except Exception:
            pass

    def close(self):
        self.c.close()

    # ------------------------------------------------------------ sessions
    def save_session(self, row, events, samples):
        """Write a finished session, its events and samples in one transaction."""
        with self.c:
            cur = self.c.execute(f"INSERT INTO sessions ({', '.join(row)}) "
                                 f"VALUES ({', '.join('?' * len(row))})", tuple(row.values()))
            sid = cur.lastrowid
            self.c.executemany("INSERT INTO events (session_id, ts, kind, elapsed_s, value) "
                               "VALUES (?,?,?,?,?)", [(sid, *e) for e in events])
            self.c.executemany("INSERT INTO samples (session_id, ts, state, elapsed_s, app, title) "
                               "VALUES (?,?,?,?,?,?)", [(sid, *s) for s in samples])
        return sid

    def update(self, sid, **cols):
        with self.c:
            self.c.execute(f"UPDATE sessions SET {', '.join(k + '=?' for k in cols)} WHERE id=?",
                           (*cols.values(), sid))

    def get_session(self, sid):
        cur = self.c.execute("SELECT * FROM sessions WHERE id = ?", (sid,))
        r = cur.fetchone()
        return dict(zip([d[0] for d in cur.description], r)) if r else None

    def add_manual(self, start, focus_s, label=None, rating=None, note=None):
        """A session entered by hand, e.g. when you forgot to start the timer."""
        focus_s = int(focus_s)
        end = start + timedelta(seconds=focus_s)
        row = dict(start_ts=now_iso(start), end_ts=now_iso(end), duration_s=focus_s, paused_s=0, gap_s=0,
                   mode="manual", planned_s=None, completed=1, status="done", stop_reason="added",
                   pause_count=0, longest_stretch_s=focus_s, focus_rating=rating, label=label, note=note,
                   manual=1, tz_offset=datetime.now().astimezone().strftime("%z"),
                   host=socket.gethostname(), app_version=APP_VERSION)
        sid = self.save_session(row, [(now_iso(start), "start", 0.0, None),
                                      (now_iso(end), "stop", float(focus_s), None)], [])
        if label:
            self.add_tag(label)
        return sid

    def edit_session(self, sid, label, rating, note, start=None, focus_s=None):
        """Change a session. Passing start and/or focus_s rewrites its timeline as one
        continuous block (any pause history is replaced); otherwise only the details change."""
        cols = dict(label=label, focus_rating=rating, note=note, edited_ts=now_iso())
        with self.c:
            if start is not None or focus_s is not None:
                old = self.get_session(sid)
                start = start or datetime.fromisoformat(old["start_ts"])
                focus_s = int(focus_s if focus_s is not None else old["duration_s"])
                end = start + timedelta(seconds=focus_s)
                cols.update(start_ts=now_iso(start), end_ts=now_iso(end), duration_s=focus_s,
                            paused_s=0, gap_s=0, pause_count=0, longest_stretch_s=focus_s,
                            status="done" if focus_s >= MIN_SESSION_S else "short")
                self.c.execute("DELETE FROM events WHERE session_id = ?", (sid,))
                self.c.executemany("INSERT INTO events (session_id, ts, kind, elapsed_s, value) "
                                   "VALUES (?,?,?,?,?)",
                                   [(sid, now_iso(start), "start", 0.0, None),
                                    (sid, now_iso(end), "stop", float(focus_s), None)])
            self.c.execute(f"UPDATE sessions SET {', '.join(k + '=?' for k in cols)} WHERE id=?",
                           (*cols.values(), sid))
        if label:
            self.add_tag(label)

    def manual_spans(self, day):
        """(start, end, tag) of sessions added by hand that started on day."""
        rows = self.c.execute(f"SELECT start_ts, end_ts, label FROM sessions WHERE {DONE} AND manual = 1 "
                              "AND substr(start_ts, 1, 10) = ?", (day.isoformat(),)).fetchall()
        return [(datetime.fromisoformat(a), datetime.fromisoformat(b), lab) for a, b, lab in rows]

    def overlapping(self, start, end, exclude=None):
        """Counted sessions whose start-end span overlaps [start, end): (id, start, end, tag)."""
        q = f"SELECT id, start_ts, end_ts, label FROM sessions WHERE {DONE} AND start_ts < ? AND end_ts > ?"
        args = [now_iso(end), now_iso(start)]
        if exclude:
            q += " AND id != ?"
            args.append(exclude)
        return [(i, datetime.fromisoformat(a), datetime.fromisoformat(b), lab)
                for i, a, b, lab in self.c.execute(q + " ORDER BY start_ts", args)]

    def focus_paused(self, since, tag=None):
        """(focused s, paused s) of timed sessions started on or after `since` (hand-added ones have no pauses)."""
        q = (f"SELECT COALESCE(SUM(duration_s), 0), COALESCE(SUM(paused_s), 0) FROM sessions WHERE {DONE} "
             "AND COALESCE(manual, 0) = 0 AND substr(start_ts, 1, 10) >= ?")
        args = [since.isoformat()]
        if tag is not None:
            q += " AND label = ?"
            args.append(tag)
        return tuple(self.c.execute(q, args).fetchone())

    def save_pause_reasons(self, sid, log):
        """log: [(pause start, reason, seconds)] for one session."""
        if sid and log:
            with self.c:
                self.c.executemany("INSERT INTO pause_reasons VALUES (?, ?, ?, ?)",
                                   [(sid, ts, reason, int(secs)) for ts, reason, secs in log])

    def pause_reason_totals(self, since, tag=None):
        """[(reason, pauses, seconds)] for sessions from `since` (a date), longest total first."""
        q = (f"SELECT r.reason, COUNT(*), SUM(r.secs) FROM pause_reasons r JOIN sessions s ON s.id = r.session_id "
             f"WHERE {DONE} AND s.start_ts >= ?" + (" AND s.label = ?" if tag else "") +
             " GROUP BY r.reason ORDER BY SUM(r.secs) DESC")
        return self.c.execute(q, (since.isoformat(),) + ((tag,) if tag else ())).fetchall()

    def papers(self, tag=None):
        """Sessions you gave a mark, oldest first: [(id, start, focus s, tag, note, mark %)]."""
        q = (f"SELECT id, start_ts, duration_s, label, note, score FROM sessions WHERE {DONE} AND score IS NOT NULL"
             + (" AND label = ?" if tag else "") + " ORDER BY start_ts")
        return [(i, datetime.fromisoformat(st), secs or 0, t, note, score)
                for i, st, secs, t, note, score in self.c.execute(q, (tag,) if tag else ())]

    # ------------------------------------------------------------ revision: topics and papers to do
    def topic_ids(self, sids):
        """{session id: topic id} for these sessions, where they have one."""
        marks = ",".join("?" * len(sids))
        return dict(self.c.execute(f"SELECT id, topic_id FROM sessions WHERE topic_id IS NOT NULL AND id IN ({marks})", list(sids)))

    def topics(self, tag=None):
        """[(id, tag, name, rating 1-3 or None, rated day, focus s, last studied day)] in the order you listed them."""
        day = lambda ts: datetime.fromisoformat(ts).date() if ts else None
        q = (f"SELECT t.id, t.tag, t.name, t.rating, t.rated_ts, COALESCE(SUM(s.duration_s), 0), MAX(s.start_ts) "
             f"FROM topics t LEFT JOIN sessions s ON s.topic_id = t.id AND s.{DONE} "
             "WHERE t.tag NOT IN (SELECT name FROM tags WHERE archived = 1)" + (" AND t.tag = ?" if tag else "")
             + " GROUP BY t.id ORDER BY t.tag, t.pos")
        return [(i, t, n, r, day(rts), secs, day(last)) for i, t, n, r, rts, secs, last in self.c.execute(q, (tag,) if tag else ())]

    def todo_papers(self, tag=None):
        """[(id, tag, name, ticked by hand)] in the order you listed them."""
        q = "SELECT id, tag, name, done_ts IS NOT NULL FROM todo_papers WHERE tag NOT IN (SELECT name FROM tags WHERE archived = 1)" + (
            " AND tag = ?" if tag else "") + " ORDER BY tag, pos"
        return self.c.execute(q, (tag,) if tag else ()).fetchall()

    def set_lines(self, table, tag, names):
        """Make a subject's list exactly these names, in this order. Lines you keep keep their rating or tick."""
        assert table in ("topics", "todo_papers")
        want, seen = [], set()
        for n in (" ".join(n.split()) for n in names):
            if n and n.lower() not in seen:
                seen.add(n.lower())
                want.append(n)
        with self.c:
            have = {n.lower(): i for i, n in self.c.execute(f"SELECT id, name FROM {table} WHERE tag = ?", (tag,))}
            for low, i in have.items():
                if low not in seen:
                    self.c.execute(f"DELETE FROM {table} WHERE id = ?", (i,))
            for pos, n in enumerate(want):
                if n.lower() in have:
                    self.c.execute(f"UPDATE {table} SET name = ?, pos = ? WHERE id = ?", (n, pos, have[n.lower()]))
                else:
                    self.c.execute(f"INSERT INTO {table} (tag, name, pos) VALUES (?, ?, ?)", (tag, n, pos))

    def rate_topic(self, tid, rating):
        with self.c:
            self.c.execute("UPDATE topics SET rating = ?, rated_ts = ? WHERE id = ?", (rating, now_iso(), tid))

    def tick_paper(self, pid, on):
        with self.c:
            self.c.execute("UPDATE todo_papers SET done_ts = ? WHERE id = ?", (now_iso() if on else None, pid))

    def noted(self):
        """Sessions with a note, oldest first: [(id, tag, note, mark or None)]."""
        return self.c.execute(f"SELECT id, label, note, score FROM sessions WHERE {DONE} AND note IS NOT NULL ORDER BY start_ts").fetchall()

    def last_studied(self):
        """{tag: the last day you studied it}."""
        return {t: datetime.fromisoformat(ts).date() for t, ts in self.c.execute(
            f"SELECT label, MAX(start_ts) FROM sessions WHERE {DONE} AND label IS NOT NULL GROUP BY label")}

    def finished_rows(self, since, tag=None):
        """[(focus s, finished 0/1)] for sessions where you said whether you finished what you set out to do."""
        q = f"SELECT duration_s, finished FROM sessions WHERE {DONE} AND finished IS NOT NULL AND start_ts >= ?" + (" AND label = ?" if tag else "")
        return self.c.execute(q, (since.isoformat(),) + ((tag,) if tag else ())).fetchall()

    # ------------------------------------------------------------ undo in Stats
    def snapshot(self, sid):
        """Everything about one session, to put back later."""
        cur = self.c.execute("SELECT * FROM sessions WHERE id = ?", (sid,))
        row = cur.fetchone()
        if row is None:
            return None
        ev = self.c.execute("SELECT * FROM events WHERE session_id = ? ORDER BY rowid", (sid,)).fetchall()
        return {"cols": [d[0] for d in cur.description], "row": row, "events": ev}

    def put_back(self, snap):
        """Undo an edit, a new tag or a delete: the session exactly as it was."""
        row = dict(zip(snap["cols"], snap["row"]))
        with self.c:
            self.c.execute(f"INSERT OR REPLACE INTO sessions ({', '.join(snap['cols'])}) VALUES ({', '.join('?' * len(snap['cols']))})", snap["row"])
            self.c.execute("DELETE FROM events WHERE session_id = ?", (row["id"],))
            for e in snap["events"]:
                self.c.execute(f"INSERT INTO events VALUES ({', '.join('?' * len(e))})", e)

    def best_stretch(self, day):
        """The longest stretch without a pause in that day's sessions (s)."""
        q = f"SELECT MAX(longest_stretch_s) FROM sessions WHERE {DONE} AND start_ts >= ? AND start_ts < ?"
        return self.c.execute(q, (day.isoformat(), (day + timedelta(days=1)).isoformat())).fetchone()[0] or 0

    def timed(self, since):
        """Sessions the timer measured (not added by hand) from `since` on, oldest first:
        [(start, focus s, pauses, rating or None, focus s before the first pause or None)]."""
        q = ("SELECT s.start_ts, COALESCE(s.duration_s, 0), COALESCE(s.pause_count, 0), s.focus_rating, "
             "(SELECT MIN(e.elapsed_s) FROM events e WHERE e.session_id = s.id AND e.kind = 'pause') "
             f"FROM sessions s WHERE s.{DONE} AND COALESCE(s.manual, 0) = 0 AND s.start_ts >= ? ORDER BY s.start_ts")
        return [(datetime.fromisoformat(st), secs, n, r, f) for st, secs, n, r, f in self.c.execute(q, (since.isoformat(),))]

    def tag_quality(self, since=None):
        """{tag: (focused s, paused s, pauses, sessions)} for timed sessions, all time or from `since`."""
        q = ("SELECT label, SUM(COALESCE(duration_s, 0)), SUM(COALESCE(paused_s, 0)), SUM(COALESCE(pause_count, 0)), "
             f"COUNT(*) FROM sessions WHERE {DONE} AND COALESCE(manual, 0) = 0 AND start_ts >= ? GROUP BY label")
        return {t: (f, p, n, c) for t, f, p, n, c in self.c.execute(q, (since.isoformat() if since else "",))}

    def pause_rows(self, since, tag=None):
        """[(start dt, focused s, paused s, pauses)] for timed sessions started on or after `since`."""
        q = (f"SELECT start_ts, duration_s, COALESCE(paused_s, 0), COALESCE(pause_count, 0) FROM sessions "
             f"WHERE {DONE} AND COALESCE(manual, 0) = 0 AND substr(start_ts, 1, 10) >= ?")
        args = [since.isoformat()]
        if tag is not None:
            q += " AND label = ?"
            args.append(tag)
        return [(datetime.fromisoformat(a), b or 0, c, d) for a, b, c, d in self.c.execute(q + " ORDER BY start_ts", args)]

    def replace_calendar(self, events):
        """Replace the imported calendar with [(start dt, end dt, summary)]."""
        with self.c:
            self.c.execute("DELETE FROM calendar_events")
            self.c.executemany("INSERT INTO calendar_events (start_ts, end_ts, summary) VALUES (?, ?, ?)",
                               [(now_iso(a), now_iso(b), s) for a, b, s in events])

    def calendar_between(self, start, end):
        """[(start dt, end dt, summary)] of calendar events overlapping [start, end)."""
        rows = self.c.execute("SELECT start_ts, end_ts, summary FROM calendar_events WHERE start_ts < ? AND end_ts > ? "
                              "ORDER BY start_ts", (now_iso(end), now_iso(start))).fetchall()
        return [(datetime.fromisoformat(a), datetime.fromisoformat(b), s or "event") for a, b, s in rows]

    def calendar_count(self):
        return self.c.execute("SELECT COUNT(*) FROM calendar_events").fetchone()[0]

    def interruptions(self, since, tag=None):
        """[(start dt, 'pause' | 'break', planned s or None, actual s)] for sessions started on or after `since`.
        A break is a pause whose event carries its planned length."""
        q = (f"SELECT e.session_id, e.ts, e.kind, e.value FROM events e JOIN sessions s ON s.id = e.session_id "
             f"WHERE {DONE.replace('status', 's.status')} AND substr(s.start_ts, 1, 10) >= ?"
             + (" AND s.label = ?" if tag else "") + " ORDER BY e.session_id, e.ts, e.id")
        out, open_ = [], None
        for sid, ts, kind, value in self.c.execute(q, (since.isoformat(), tag) if tag else (since.isoformat(),)):
            t = datetime.fromisoformat(ts)
            if open_ and (open_[0] != sid or kind in ("resume", "stop", "start")):
                if open_[0] == sid:
                    out.append((open_[1], "break" if open_[2] is not None else "pause",
                                open_[2] or None, (t - open_[1]).total_seconds()))
                open_ = None
            if kind == "pause":
                open_ = (sid, t, value)
        return out

    def session_at(self, when, manual=None):
        """Id of the counted session whose span contains the moment `when` (newest if several).
        manual=True / False restricts to hand-added / timed sessions."""
        q = f"SELECT id FROM sessions WHERE {DONE} AND start_ts <= ? AND end_ts >= ?"
        args = [now_iso(when), now_iso(when)]
        if manual is not None:
            q += " AND COALESCE(manual, 0) = ?"
            args.append(1 if manual else 0)
        r = self.c.execute(q + " ORDER BY start_ts DESC LIMIT 1", args).fetchone()
        return r[0] if r else None

    def trash_session(self, sid):
        """Move a session to the trash: it stops counting everywhere but can be restored for 30 days."""
        with self.c:
            self.c.execute("UPDATE sessions SET deleted_status = status, status = 'deleted', deleted_ts = ? "
                           "WHERE id = ? AND status != 'deleted'", (now_iso(), sid))

    def restore_session(self, sid):
        with self.c:
            self.c.execute("UPDATE sessions SET status = COALESCE(deleted_status, 'done'), deleted_status = NULL, "
                           "deleted_ts = NULL WHERE id = ? AND status = 'deleted'", (sid,))

    def trashed(self):
        """[(id, start_ts, duration_s, label, note, deleted_ts)] newest deletion first."""
        return self.c.execute("SELECT id, start_ts, duration_s, label, note, deleted_ts FROM sessions "
                              "WHERE status = 'deleted' ORDER BY deleted_ts DESC").fetchall()

    def empty_trash(self):
        for row in self.trashed():
            self.delete_session(row[0])

    def search_sessions(self, text, n=100, tag=None):
        """Sessions whose note, tag or topic contains text (case-insensitive), newest first, in recent() form."""
        safe = text.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{safe}%"
        q = ("SELECT id, start_ts, end_ts, duration_s, label, focus_rating, COALESCE(pause_count, 0), "
             f"note, COALESCE(manual, 0) FROM sessions WHERE {DONE} AND (note LIKE ? ESCAPE '\\' OR label LIKE ? ESCAPE '\\' "
             "OR topic_id IN (SELECT id FROM topics WHERE name LIKE ? ESCAPE '\\'))"
             + (" AND label = ?" if tag else "") + " ORDER BY start_ts DESC LIMIT ?")
        return self.c.execute(q, (like, like, like) + ((tag,) if tag else ()) + (n,)).fetchall()

    def delete_session(self, sid):
        with self.c:
            self.c.execute("DELETE FROM samples WHERE session_id = ?", (sid,))
            self.c.execute("DELETE FROM events WHERE session_id = ?", (sid,))
            self.c.execute("DELETE FROM pause_reasons WHERE session_id = ?", (sid,))
            self.c.execute("DELETE FROM sessions WHERE id = ?", (sid,))

    def total(self, since=None, tag=None):
        q, args = f"SELECT COALESCE(SUM(duration_s), 0) FROM sessions WHERE {DONE}", []
        if since:
            q += " AND start_ts >= ?"
            args.append(since)
        if tag:
            q += " AND label = ?"
            args.append(tag)
        return self.c.execute(q, args).fetchone()[0]

    def total_between(self, first, last, tag=None):
        """Focused seconds of counted sessions that started between two dates (inclusive)."""
        if last < first:
            return 0
        q = (f"SELECT COALESCE(SUM(duration_s), 0) FROM sessions WHERE {DONE} "
             "AND substr(start_ts, 1, 10) BETWEEN ? AND ?")
        args = [first.isoformat(), last.isoformat()]
        if tag:
            q += " AND label = ?"
            args.append(tag)
        return self.c.execute(q, args).fetchone()[0]

    def avg_duration(self, last_n=AVG_LAST_N, weighting="decreasing", min_s=0, tag=None, min_count=1):
        """Expected session length for the progress bar: your last last_n sessions, either weighted
        equally or with weights decreasing by position (newest counts most; see decreasing_weighted_avg)."""
        rows = [r[0] for r in self.c.execute(
            f"SELECT duration_s FROM sessions WHERE {DONE} AND duration_s >= ?" + (" AND label = ?" if tag else "")
            + " ORDER BY start_ts DESC LIMIT ?", (min_s, tag, last_n) if tag else (min_s, last_n))]
        if len(rows) < min_count:                    # e.g. a tag with too few sessions of its own
            return None
        if weighting == "equal":
            return sum(rows) / len(rows) if rows else None
        return decreasing_weighted_avg(rows)

    def sessions(self):
        """Cached until the data changes (SQLite's change counter), so the timer, the plan line, the ring and
        Stats share one read. Callers get their own copy."""
        key = ("sessions", self.c.total_changes)
        cache = self.__dict__.setdefault("_cache", {})
        if cache.get("sessions", (None,))[0] != key:
            cache["sessions"] = (key, self._sessions_uncached())
        return list(cache["sessions"][1])

    def _sessions_uncached(self):
        """(start dt, focus s, tag, rating, id, pauses, note) for every counted session, oldest first."""
        rows = self.c.execute(
            "SELECT start_ts, duration_s, label, focus_rating, id, COALESCE(pause_count, 0), note "
            f"FROM sessions WHERE {DONE} ORDER BY start_ts").fetchall()
        return [(datetime.fromisoformat(r[0]), r[1] or 0, *r[2:]) for r in rows]

    def recent(self, n=5, tag=None):
        q = ("SELECT id, start_ts, end_ts, duration_s, label, focus_rating, COALESCE(pause_count, 0), "
             f"note, COALESCE(manual, 0) FROM sessions WHERE {DONE}" + (" AND label = ?" if tag else "") +
             " ORDER BY start_ts DESC LIMIT ?")
        return self.c.execute(q, (tag, n) if tag else (n,)).fetchall()

    def end_times(self):
        """{session id: when it ended} for counted sessions."""
        return {sid: datetime.fromisoformat(ts) for sid, ts in self.c.execute(
            f"SELECT id, end_ts FROM sessions WHERE {DONE} AND end_ts IS NOT NULL")}

    def session_events(self, sid):
        """[(timestamp, kind, value)] of one session, in order."""
        return self.c.execute("SELECT ts, kind, value FROM events WHERE session_id = ? ORDER BY ts, id", (sid,)).fetchall()

    def undo_pause_sleep_repair(self):
        """v3.37 moved sleep during pauses into pause time; sleep shouldn't count, so move it back (once,
        backup first). Returns (sessions, seconds)."""
        if self.get("pause_sleep_repaired") != "1" or self.get("pause_sleep_unrepaired"):
            return 0, 0.0
        rows = self.c.execute("SELECT session_id, ts, kind, value FROM events ORDER BY session_id, ts, id").fetchall()
        moved, cur, paused = {}, None, False
        for sid, ts, kind, val in rows:
            if sid != cur:
                cur, paused = sid, False
            if kind == "pause":
                paused = True
            elif kind in ("resume", "stop", "start"):
                paused = False
            elif kind == "gap" and paused and val:
                moved[sid] = moved.get(sid, 0.0) + float(val)
        if moved:
            bdir = self.path.parent / "backups"
            bdir.mkdir(exist_ok=True)
            b = sqlite3.connect(bdir / "before-undo-pause-sleep-repair.db")
            try:
                self.c.backup(b)
            finally:
                b.close()
            with self.c:
                for sid, secs in moved.items():
                    self.c.execute("UPDATE sessions SET paused_s = MAX(0, COALESCE(paused_s, 0) - ?), "
                                   "gap_s = COALESCE(gap_s, 0) + ? WHERE id = ?", (int(secs), int(secs), sid))
        self.set("pause_sleep_unrepaired", "1")
        return len(moved), sum(moved.values())

    def pause_points(self):
        """{session id: [focus seconds into the session at each pause or break, in order]} for counted
        sessions. Sessions with no pauses don't appear."""
        out = {}
        for sid, el in self.c.execute(
                "SELECT e.session_id, e.elapsed_s FROM events e JOIN sessions s ON s.id = e.session_id "
                f"WHERE s.{DONE} AND e.kind = 'pause' AND e.elapsed_s IS NOT NULL ORDER BY e.session_id, e.id"):
            out.setdefault(sid, []).append(el)
        return out

    def intervals(self):
        """Cached until the data changes (SQLite's change counter), so the timer, the plan line, the ring and
        Stats share one read. Callers get their own copy."""
        key = ("intervals", self.c.total_changes)
        cache = self.__dict__.setdefault("_cache", {})
        if cache.get("intervals", (None,))[0] != key:
            cache["intervals"] = (key, self._intervals_uncached())
        return list(cache["intervals"][1])

    def _intervals_uncached(self):
        """Focused (start, end, tag) spans, rebuilt from start/pause/resume/stop/gap events."""
        rows = self.c.execute(
            "SELECT e.session_id, e.ts, e.kind, e.value, s.label FROM events e "
            f"JOIN sessions s ON s.id = e.session_id WHERE s.{DONE} ORDER BY e.session_id, e.id").fetchall()
        out, cur_sid, open_ts = [], None, None
        for sid, ts, kind, value, label in rows:
            t = datetime.fromisoformat(ts)
            if sid != cur_sid:
                cur_sid, open_ts = sid, None
            if kind in ("start", "resume"):
                open_ts = t
            elif kind == "gap" and open_ts:
                end = t - timedelta(seconds=value or 0)
                if end > open_ts:
                    out.append((open_ts, end, label))
                open_ts = t
            elif kind in ("pause", "stop") and open_ts:
                out.append((open_ts, t, label))
                open_ts = None
        return out

    # ------------------------------------------------------------ tags
    def tags(self):
        """Active tags, most recently used first."""
        return [r[0] for r in self.c.execute(
            "SELECT t.name FROM tags t LEFT JOIN sessions s ON s.label = t.name WHERE t.archived = 0 "
            "GROUP BY t.name ORDER BY MAX(s.start_ts) IS NULL, MAX(s.start_ts) DESC, t.created_ts DESC")]

    def stat_tags(self):
        """Every tag with counted sessions (including removed ones), biggest first."""
        return [r[0] for r in self.c.execute(
            f"SELECT label FROM sessions WHERE label IS NOT NULL AND {DONE} "
            "GROUP BY label ORDER BY SUM(duration_s) DESC")]

    def add_tag(self, name):
        with self.c:
            self.c.execute("INSERT INTO tags (name, created_ts) VALUES (?, ?) "
                           "ON CONFLICT(name) DO UPDATE SET archived = 0", (name, now_iso()))
        self._assign_colors()

    def rename_tag(self, old, new):
        """Rename everywhere, including past sessions and goals. Renaming onto an existing tag merges."""
        with self.c:
            self.c.execute("UPDATE sessions SET label = ? WHERE label = ?", (new, old))
            self.c.execute("UPDATE OR REPLACE goals SET tag = ? WHERE tag = ?", (new, old))
            self.c.execute("UPDATE OR REPLACE deadlines SET tag = ? WHERE tag = ?", (new, old))
            self.c.execute("UPDATE OR REPLACE topics SET tag = ? WHERE tag = ?", (new, old))
            self.c.execute("UPDATE OR REPLACE todo_papers SET tag = ? WHERE tag = ?", (new, old))
            colour = (self.c.execute("SELECT color FROM tags WHERE name = ?", (old,)).fetchone() or [None])[0]
            self.c.execute("INSERT INTO tags (name, created_ts, color) VALUES (?, ?, ?) "
                           "ON CONFLICT(name) DO UPDATE SET archived = 0", (new, now_iso(), colour))
            self.c.execute("DELETE FROM tags WHERE name = ?", (old,))

    def remove_tag(self, name):
        """Hide from the pickers; past sessions keep the tag for stats."""
        with self.c:
            self.c.execute("UPDATE tags SET archived = 1 WHERE name = ?", (name,))

    # ------------------------------------------------------------ settings & goals
    def get(self, key, default=None):
        r = self.c.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return r[0] if r else default

    def set(self, key, value):
        with self.c:
            self.c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))

    def goals(self):
        """{(tag, period): target seconds}; tag '' is the overall goal, period 'day' or 'week'."""
        return {(t, p): s for t, p, s in self.c.execute("SELECT tag, period, target_s FROM goals")}

    def set_goal(self, tag, period, target_s, since=None):
        """Set (or with 0 / None, remove) a goal from `since` (default today) onwards; earlier days keep theirs."""
        since = (since or datetime.now().date()).isoformat()
        with self.c:
            if target_s:
                self.c.execute("INSERT OR REPLACE INTO goals (tag, period, target_s) VALUES (?, ?, ?)",
                               (tag or "", period, int(target_s)))
            else:
                self.c.execute("DELETE FROM goals WHERE tag = ? AND period = ?", (tag or "", period))
            self.c.execute("INSERT OR REPLACE INTO goal_history (tag, period, since, target_s) VALUES (?, ?, ?, ?)",
                           (tag or "", period, since, int(target_s or 0)))

    def goal_history(self, tag, period):
        """[(since date, target seconds or 0 = none)] oldest first."""
        return [(datetime.fromisoformat(s).date() if s != "0001-01-01" else None, t) for s, t in self.c.execute(
            "SELECT since, target_s FROM goal_history WHERE tag = ? AND period = ? ORDER BY since", (tag or "", period))]

    # ------------------------------------------------------------ tag colours & deadlines
    def _assign_colors(self):
        """Give every tag without a colour the next unused one from TAG_COLORS."""
        used = [r[0] for r in self.c.execute("SELECT color FROM tags WHERE color IS NOT NULL")]
        todo = self.c.execute("SELECT name FROM tags WHERE color IS NULL ORDER BY created_ts").fetchall()
        for (name,) in todo:
            colour = next((x for x in TAG_COLORS if x not in used), TAG_COLORS[len(used) % len(TAG_COLORS)])
            used.append(colour)
            self.c.execute("UPDATE tags SET color = ? WHERE name = ?", (colour, name))
        if todo:
            self.c.commit()

    def tag_colors(self):
        return {n: col for n, col in self.c.execute("SELECT name, color FROM tags")}

    def set_tag_color(self, name, colour):
        with self.c:
            self.c.execute("UPDATE tags SET color = ? WHERE name = ?", (colour, name))

    def deadlines(self):
        """{tag: (target seconds, due date, counting-from date)}."""
        return {t: (s, date.fromisoformat(d), date.fromisoformat(f))
                for t, s, d, f in self.c.execute("SELECT tag, target_s, due, since FROM deadlines")}

    def set_deadline(self, tag, target_s=None, due=None, since=None):
        """'target_s of focus on tag between since and due'. No target clears it."""
        with self.c:
            if target_s:
                self.c.execute("INSERT OR REPLACE INTO deadlines (tag, target_s, due, since) VALUES (?, ?, ?, ?)",
                               (tag, int(target_s), due.isoformat(), since.isoformat()))
            else:
                self.c.execute("DELETE FROM deadlines WHERE tag = ?", (tag,))

    # ------------------------------------------------------------ export
    def export_csv(self, folder):
        """Every table as a CSV (Excel-friendly UTF-8) in folder."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        def safe(v):
            # a note starting with = + - @ would run as a formula in Excel: show it as text instead
            if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") and not re.fullmatch(r"[+-]?\d+(\.\d+)?", v):
                return "'" + v
            return v
        for table in ("sessions", "events", "tags", "goals", "goal_history", "deadlines", "topics", "todo_papers",
                      "pause_reasons"):
            cur = self.c.execute(f"SELECT * FROM {table}")
            with open(folder / f"{table}.csv", "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow([d[0] for d in cur.description])
                w.writerows([safe(v) for v in row] for row in cur)
        return folder
