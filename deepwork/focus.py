"""Focus tools: ambient sounds, app blocking, calendar import, scheduled sessions and badges.

Privacy: nothing here records what you do on the PC. The blocker only compares running program
names with your own block list while a session is running, minimises matching windows, and
keeps no record. The calendar is fetched only from a link you add yourself.
"""
import array
import ctypes
import json
import math
import os
import random
import re
import threading
import wave
from collections import defaultdict
from ctypes import wintypes
from datetime import datetime, timedelta, timezone, time as dtime

try:
    import winsound
except ImportError:                                  # not on Windows (tests elsewhere)
    winsound = None

from .config import DATA_DIR

# ====================================================================== focus sounds
SOUNDS = [("off", "off"), ("brown", "brown noise"), ("pink", "pink noise"), ("rain", "rain"), ("white", "white noise")]
VOLUMES = {"low": 0.12, "medium": 0.25, "high": 0.45}
RATE, LOOP_S, FADE_S = 22050, 20, 1.0


def make_samples(kind, n, rng):
    """n samples in [-1, 1] of the given noise colour (pure Python, no numpy needed)."""
    out = [0.0] * n
    if kind == "white":
        for i in range(n):
            out[i] = rng.uniform(-1, 1)
    elif kind == "brown":
        last = 0.0
        for i in range(n):
            last = (last + 0.02 * rng.uniform(-1, 1)) / 1.02
            out[i] = last
    else:                                            # pink (Paul Kellet's filter); rain = pink + drops
        b0 = b1 = b2 = 0.0
        for i in range(n):
            w = rng.uniform(-1, 1)
            b0 = 0.99765 * b0 + w * 0.0990460
            b1 = 0.96300 * b1 + w * 0.2965164
            b2 = 0.57000 * b2 + w * 1.0526913
            out[i] = (b0 + b1 + b2 + w * 0.1848) * 0.18
        if kind == "rain":
            for i in range(n):
                out[i] *= 0.55
            for _ in range(int(n / RATE * 40)):     # about 40 drops a second
                start, amp, length = rng.randrange(n), rng.uniform(0.15, 0.6), rng.randint(60, 360)
                for j in range(length):
                    k = (start + j) % n
                    out[k] += amp * math.exp(-j / (length / 5)) * rng.uniform(-1, 1)
    peak = max(abs(v) for v in out) or 1.0
    return [v / peak for v in out]


def sound_path(kind, volume):
    d = DATA_DIR / "sounds"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{kind}_{volume}.wav"


def ensure_sound(kind, volume):
    """A seamless 20-second loop, generated once and cached in data/sounds."""
    p = sound_path(kind, volume)
    if p.exists():
        return p
    rng = random.Random(sum(map(ord, kind)))
    n, f = int(RATE * LOOP_S), int(RATE * FADE_S)
    s = make_samples(kind, n + f, rng)
    for i in range(f):                               # cross-fade the tail into the head: no click at the loop
        t = i / f
        s[i] = s[i] * t + s[n + i] * (1 - t)
    amp = VOLUMES.get(volume, VOLUMES["medium"]) * 32767
    data = array.array("h", (int(max(-1.0, min(1.0, v)) * amp) for v in s[:n]))
    tmp = p.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    os.replace(tmp, p)
    return p


class SoundPlayer:
    """Loops one sound in the background; generating a new sound happens off the UI thread."""

    def __init__(self):
        self.current = None
        self._lock = threading.Lock()

    def play(self, kind, volume):
        if kind == "off" or winsound is None:
            return self.stop()
        key = (kind, volume)
        if self.current == key:
            return
        self.current = key

        def work():
            try:
                p = ensure_sound(kind, volume)
                with self._lock:
                    if self.current == key:
                        winsound.PlaySound(str(p), winsound.SND_FILENAME | winsound.SND_ASYNC |
                                           winsound.SND_LOOP | winsound.SND_NODEFAULT)
            except Exception:
                self.current = None
        threading.Thread(target=work, daemon=True).start()

    def stop(self):
        with self._lock:
            if self.current is not None and winsound is not None:
                winsound.PlaySound(None, 0)
            self.current = None


# ====================================================================== app blocking
def parse_app_list(text):
    """'Discord, steam.exe; chrome' -> ['discord.exe', 'steam.exe', 'chrome.exe'] (no duplicates)."""
    out = []
    for part in re.split(r"[,;\s]+", (text or "").lower()):
        if part:
            name = part if part.endswith(".exe") else part + ".exe"
            if name not in out:
                out.append(name)
    return out


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


def running_processes():
    """{pid: program name in lower case}. Names only: no window titles, nothing stored."""
    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    snap = k32.CreateToolhelp32Snapshot(2, 0)        # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return {}
    out = {}
    try:
        e = _PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out[e.th32ProcessID] = e.szExeFile.lower()
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return out


def _app_windows(pids):
    """[(hwnd, pid)] of visible, unowned top-level windows belonging to pids (titles are never read)."""
    u32 = ctypes.windll.user32
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and u32.IsWindowVisible(hwnd) and not u32.GetWindow(hwnd, 4):   # GW_OWNER
            found.append((hwnd, pid.value))
        return True
    u32.EnumWindows(proto(cb), 0)
    return found


NEVER_BLOCK = {"explorer.exe", "deepwork.exe", "python.exe", "pythonw.exe", "applicationframehost.exe",
               "textinputhost.exe", "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe",
               "systemsettings.exe", "lockapp.exe", "dwm.exe", "taskmgr.exe"}


def visible_apps():
    """Program names that have a window open right now, for the 'add an app' picker."""
    procs = running_processes()
    me = os.getpid()
    names = {procs.get(pid) for _, pid in _app_windows(set(procs) - {me})}
    return sorted(n for n in names if n and n not in NEVER_BLOCK)


class AppBlocker:
    def enforce(self, names):
        """Minimise windows of blocked programs; returns the names that were minimised."""
        blocked = set(names) - NEVER_BLOCK
        if not blocked:
            return []
        procs = running_processes()
        pids = {pid for pid, n in procs.items() if n in blocked and pid != os.getpid()}
        if not pids:
            return []
        u32 = ctypes.windll.user32
        hit = set()
        for hwnd, pid in _app_windows(pids):
            if not u32.IsIconic(hwnd):
                u32.ShowWindow(hwnd, 6)              # SW_MINIMIZE
                hit.add(procs[pid])
        return sorted(hit)


# ====================================================================== calendar (.ics)
def _unfold(text):
    lines = []
    for raw in text.splitlines():
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw.rstrip("\r"))
    return lines


def _parse_dt(value, params=()):
    """A local naive datetime, or None for all-day dates and anything unreadable."""
    value = value.strip()
    if any("VALUE=DATE" == p.upper() for p in params) or re.fullmatch(r"\d{8}", value):
        return None
    m = re.fullmatch(r"(\d{8})T(\d{4,6})(Z?)", value)
    if not m:
        return None
    dt = datetime.strptime(m[1] + m[2].ljust(6, "0"), "%Y%m%d%H%M%S")
    if m[3]:                                         # UTC -> local time
        return dt.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
    tzid = next((p.split("=", 1)[1].strip('"') for p in params if p.upper().startswith("TZID=")), None)
    if tzid:                                         # a named zone (e.g. America/New_York) -> local time
        try:
            from zoneinfo import ZoneInfo
            return dt.replace(tzinfo=ZoneInfo(tzid)).astimezone().replace(tzinfo=None)
        except Exception:
            pass                                     # unknown zone name (e.g. Outlook's own names): local
    return dt                                        # floating time: local


def _parse_until(value):
    value = value.strip()
    if re.fullmatch(r"\d{8}", value):
        return datetime.strptime(value, "%Y%m%d") + timedelta(days=1) - timedelta(seconds=1)
    return _parse_dt(value)


def _duration(value):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value.strip())
    if not m or not any(m.groups()):
        return None
    d, h, mi, s = (int(g or 0) for g in m.groups())
    return timedelta(days=d, hours=h, minutes=mi, seconds=s)


DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def _expand(ev, window=400):
    s = ev.get("DTSTART")
    if not isinstance(s, datetime) or ev.get("STATUS", "").upper() == "CANCELLED":
        return []
    e = ev.get("DTEND")
    length = (e - s) if isinstance(e, datetime) and e > s else (ev.get("DURATION") or timedelta(hours=1))
    summary = ev.get("SUMMARY") or "event"
    rule = ev.get("RRULE")
    if not rule:
        return [(s, s + length, summary)]
    parts = dict(p.split("=", 1) for p in rule.upper().split(";") if "=" in p)
    freq, interval = parts.get("FREQ"), max(1, int(parts.get("INTERVAL", "1") or 1))
    count = int(parts["COUNT"]) if parts.get("COUNT", "").isdigit() else None
    until = _parse_until(parts["UNTIL"]) if "UNTIL" in parts else None
    now = datetime.now()
    lo, hi = now - timedelta(days=window), now + timedelta(days=window)
    ex = set(ev.get("EXDATE", []))
    out, n = [], 0

    def add(occ):
        nonlocal n
        if until and occ > until or count is not None and n >= count:
            return False
        n += 1
        if occ not in ex and lo <= occ <= hi:
            out.append((occ, occ + length, summary))
        return True

    if freq == "WEEKLY":
        byday = sorted({DAYS.index(d[-2:]) for d in parts.get("BYDAY", "").split(",") if d[-2:] in DAYS}) or [s.weekday()]
        week0 = s - timedelta(days=s.weekday())
        for k in range(0, 3000):
            wk = week0 + timedelta(weeks=k * interval)
            if wk > hi:
                break
            for wd in byday:
                occ = wk + timedelta(days=wd)
                if occ >= s and not add(occ):
                    return out
    elif freq == "DAILY":
        for k in range(0, 5000):
            occ = s + timedelta(days=k * interval)
            if occ > hi or not add(occ):
                break
    elif freq in ("MONTHLY", "YEARLY"):
        # same day of the month (or of the year); months without that day are skipped, as calendars do
        step = interval * (12 if freq == "YEARLY" else 1)
        day = int(parts["BYMONTHDAY"]) if parts.get("BYMONTHDAY", "").isdigit() else s.day
        for k in range(0, 1200):
            mi = s.month - 1 + k * step
            y, mo = s.year + mi // 12, mi % 12 + 1
            try:
                occ = s.replace(year=y, month=mo, day=day)
            except ValueError:
                continue
            if occ > hi:
                break
            if occ >= s and not add(occ):
                break
    else:                                            # other rules: first occurrence only
        return [(s, s + length, summary)]
    return out


def parse_ics(text):
    """[(start, end, summary)] sorted, from iCalendar text (Outlook, Google, LSE timetable exports).
    Weekly and daily repeats are expanded; all-day items are skipped."""
    events, cur, raw = [], None, []
    for line in _unfold(text):
        up = line.upper()
        if up == "BEGIN:VEVENT":
            cur = {}
            continue
        if up == "END:VEVENT":
            if cur is not None:
                raw.append(cur)
            cur = None
            continue
        if cur is None or ":" not in line:
            continue
        head, value = line.split(":", 1)
        name, *params = head.split(";")
        name = name.upper()
        if name in ("DTSTART", "DTEND"):
            cur[name] = _parse_dt(value, params)
        elif name == "SUMMARY":
            cur["SUMMARY"] = value.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").replace("\\N", " ").strip()
        elif name == "RRULE":
            cur["RRULE"] = value
        elif name == "EXDATE":
            cur.setdefault("EXDATE", []).extend(d for d in (_parse_dt(v, params) for v in value.split(",")) if d)
        elif name == "DURATION":
            cur["DURATION"] = _duration(value)
        elif name == "STATUS":
            cur["STATUS"] = value.strip()
        elif name == "UID":
            cur["UID"] = value.strip()
        elif name == "RECURRENCE-ID":
            cur["RID"] = _parse_dt(value, params)
    # a moved or changed occurrence comes as its own event with RECURRENCE-ID: drop the original slot
    moved = {}
    for ev in raw:
        if ev.get("UID") and ev.get("RID"):
            moved.setdefault(ev["UID"], []).append(ev["RID"])
    for ev in raw:
        if ev.get("RRULE") and ev.get("UID") in moved and not ev.get("RID"):
            ev.setdefault("EXDATE", []).extend(moved[ev["UID"]])
        events.extend(_expand(ev))
    return sorted(events)


def fetch_ics(url):
    import urllib.error                                    # slow to load, and only calendar links need them
    import urllib.request
    url = url.strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[9:]
    req = urllib.request.Request(url, headers={"User-Agent": "DeepWork calendar import"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            text = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"the calendar link didn't work (error {e.code}): check it's the full link") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise RuntimeError("couldn't reach the calendar: are you online?") from None
    if "BEGIN:VCALENDAR" not in text[:2000].upper():
        raise RuntimeError("that link isn't a calendar (.ics) file")
    return text


# ====================================================================== scheduled sessions / reminders
def parse_schedule(text):
    """Schedule items: {days: [0-6], time: 'HH:MM', tag: str|None, minutes: int (0 = reminder only)}."""
    try:
        items = json.loads(text or "[]")
    except ValueError:
        return []
    out = []
    for it in items if isinstance(items, list) else []:
        try:
            hh, mm = (int(v) for v in str(it.get("time", "")).split(":"))
            if 0 <= hh < 24 and 0 <= mm < 60:
                out.append(dict(days=[int(d) for d in it.get("days", []) if 0 <= int(d) < 7], time=f"{hh:02d}:{mm:02d}",
                                tag=it.get("tag") or None, minutes=int(it.get("minutes") or 0)))
        except (ValueError, TypeError, AttributeError):
            continue
    return out


def due_items(items, prev, now):
    """Items whose time fell in (prev, now] on one of their days."""
    out = []
    for it in items:
        hh, mm = (int(v) for v in it["time"].split(":"))
        for d in sorted({prev.date(), now.date()}):
            t = datetime.combine(d, dtime(hh, mm))
            if prev < t <= now and t.weekday() in it["days"]:
                out.append(it)
    return out


def next_due(items, now):
    """(datetime, item) of the next scheduled item within a week, or None."""
    best = None
    for it in items:
        hh, mm = (int(v) for v in it["time"].split(":"))
        for k in range(8):
            t = datetime.combine(now.date() + timedelta(days=k), dtime(hh, mm))
            if t > now and t.weekday() in it["days"]:
                if best is None or t < best[0]:
                    best = (t, it)
                break
    return best


# ====================================================================== badges
# (id, text in the medal, name, description, metric, target)
BADGES = [
    ("first", "1", "First session", "Finish your first session", "sessions", 1),
    ("s10", "10", "Getting going", "Finish 10 sessions", "sessions", 10),
    ("s50", "50", "Regular", "Finish 50 sessions", "sessions", 50),
    ("s100", "100", "Centurion", "Finish 100 sessions", "sessions", 100),
    ("h10", "10h", "Ten hours", "10 hours of focus in total", "hours", 10),
    ("h50", "50h", "Fifty hours", "50 hours of focus in total", "hours", 50),
    ("h100", "100h", "Hundred hours", "100 hours of focus in total", "hours", 100),
    ("h500", "500h", "Deep worker", "500 hours of focus in total", "hours", 500),
    ("st3", "3d", "Three in a row", "Focus 1h+ on 3 days in a row", "streak", 3),
    ("st7", "7d", "Week streak", "Focus 1h+ on 7 days in a row", "streak", 7),
    ("st30", "30d", "Month streak", "Focus 1h+ on 30 days in a row", "streak", 30),
    ("deep90", "90m", "Deep diver", "A single 90-minute session", "longest", 90),
    ("deep120", "2h", "Marathon", "A single 2-hour session", "longest", 120),
    ("clean60", "60m", "Unbroken", "60 minutes without a pause", "unbroken", 60),
    ("early", "AM", "Early bird", "Start a session before 07:00", "early", 1),
    ("owl", "PM", "Night owl", "Focus past 23:00", "late", 1),
    ("five", "5★", "Perfect focus", "Rate a session 5 stars", "five", 1),
    ("goal", "✓", "Goal crusher", "Meet your weekly goal", "goal", 1),
]


def badge_metrics(sessions, week_goal_s=None):
    """sessions: Store.sessions() tuples (start, focus s, tag, rating, id, pauses, note)."""
    day = defaultdict(float)
    for x in sessions:
        day[x[0].date()] += x[1]
    best = run = 0
    prev = None
    for d in sorted(k for k, v in day.items() if v >= 3600):
        run = run + 1 if prev is not None and (d - prev).days == 1 else 1
        best, prev = max(best, run), d
    goal = 0
    if week_goal_s:
        wk = defaultdict(float)
        for d, v in day.items():
            wk[d - timedelta(days=d.weekday())] += v
        goal = int(any(v >= week_goal_s for v in wk.values()))
    return dict(
        sessions=len(sessions), hours=sum(x[1] for x in sessions) / 3600, streak=best,
        longest=max((x[1] for x in sessions), default=0) / 60,
        unbroken=max((x[1] for x in sessions if not x[5]), default=0) / 60,
        early=int(any(x[0].hour < 7 for x in sessions)),
        late=int(any(x[0].hour >= 23 or (x[0] + timedelta(seconds=x[1])).date() > x[0].date() for x in sessions)),
        five=int(any((x[3] or 0) >= 5 for x in sessions)), goal=goal)


def earned_badges(metrics):
    return [b for b in BADGES if metrics.get(b[4], 0) >= b[5]]
