"""Small pure helpers: formatting, time maths, colours, parsing. No Tk, no SQL."""
import re
from datetime import datetime, timedelta

from .config import BAR_STOPS


def now_iso(dt=None):
    return (dt or datetime.now()).isoformat(timespec="milliseconds")


def fmt(sec):
    """Clock display: '05:00' or '1:02:30'."""
    h, r = divmod(max(0, int(sec)), 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def dur(sec):
    """Human duration: '1h 20m', '45m', '0m'."""
    m = int(round(sec / 60))
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def week_start(d):
    """Monday of the week containing date d."""
    return d - timedelta(days=d.weekday())


def split(a, b, unit):
    """Split an interval at day, hour or quarter-hour boundaries -> [(start, seconds), ...]."""
    out = []
    while a < b:
        if unit == "day":
            nxt = datetime.combine(a.date() + timedelta(days=1), datetime.min.time())
        elif unit == "quarter":
            nxt = a.replace(minute=a.minute // 15 * 15, second=0, microsecond=0) + timedelta(minutes=15)
        else:
            nxt = a.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        e = min(b, nxt)
        out.append((a, (e - a).total_seconds()))
        a = e
    return out


def bar_color(f):
    """Colour for a fraction of a target: red -> amber -> green -> blue."""
    if f >= BAR_STOPS[-1][0]:
        return BAR_STOPS[-1][1]
    for (a, ca), (b, cb) in zip(BAR_STOPS, BAR_STOPS[1:]):
        if f <= b:
            t = (f - a) / (b - a) if b > a else 0
            rgb = [round(int(ca[i:i + 2], 16) * (1 - t) + int(cb[i:i + 2], 16) * t) for i in (1, 3, 5)]
            return "#%02x%02x%02x" % tuple(rgb)
    return BAR_STOPS[-1][1]


def clean_tag(text):
    """Normalise a tag name; None if empty."""
    return " ".join((text or "").split())[:30] or None


def parse_duration(text, default_unit="m"):
    """'90', '90m', '1h30', '1h 30m', '1.5h', '1:30' -> seconds. Bare numbers use default_unit
    ('m' or 'h'). Empty -> None. Anything else raises ValueError."""
    t = (text or "").strip().lower().replace(" ", "")
    if not t:
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)h(?:(\d{1,2})m?)?", t)
    if m:
        return int(float(m.group(1)) * 3600 + int(m.group(2) or 0) * 60)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)m(?:in)?", t)
    if m:
        return int(float(m.group(1)) * 60)
    m = re.fullmatch(r"(\d+):(\d{2})", t)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60
    m = re.fullmatch(r"\d+(?:\.\d+)?", t)
    if m:
        return int(float(t) * (3600 if default_unit == "h" else 60))
    raise ValueError(f"can't read duration {text!r}")


def pick_font(root, *names):
    import tkinter.font as tkfont
    fams = set(tkfont.families(root))
    return next((n for n in names if n in fams), "Segoe UI")


def mix(c1, c2, t):
    """Blend two #rrggbb colours; t=0 gives c1, t=1 gives c2."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x * (1 - t) + y * t) for x, y in zip(a, b))


def project_week(done_s, today_s, weekday):
    """Where the week ends up: what's done, plus your average finished day for each day still to come.
    Today isn't over, so it doesn't drag the average down; if today already beats your average, it
    counts as it is. On a Monday, today's total so far stands in for 'a usual day'."""
    finished = done_s - today_s
    if weekday == 0:
        return done_s * 7
    avg = finished / weekday
    days_left = 7 - weekday                              # including today
    return max(finished + avg * days_left, done_s + avg * (days_left - 1))


def week_pace(done_s, target_s, weekday, today_s=0.0):
    """Monday-Sunday week, weekday 0 = Monday, today counted as a day left.
    -> (projected total at your usual pace, per-day needed to hit target, days left)."""
    days_left = 7 - weekday
    return project_week(done_s, today_s, weekday), max(0, target_s - done_s) / days_left, days_left


def deadline_status(done_s, target_s, today, due, recent_per_day=None):
    """Progress towards 'target_s of focus by due (inclusive)'. recent_per_day (seconds a day,
    e.g. the last 14 days' average) decides on_track / slightly_behind / behind."""
    left = max(0, target_s - done_s)
    days_left = (due - today).days + 1                 # today still counts
    per_day = left / days_left if days_left > 0 else left
    if left == 0:
        state = "done"
    elif days_left <= 0:
        state = "overdue"
    elif recent_per_day is None:
        state = "open"
    elif recent_per_day >= per_day * 0.95:
        state = "on_track"
    elif recent_per_day >= per_day * 0.67:
        state = "slightly_behind"
    else:
        state = "behind"
    return dict(left=left, days_left=max(0, days_left), per_day=per_day, state=state)


def stars(v):
    """Rating as stars, Letterboxd style: 3.5 -> '★★★½', 0.5 -> '½', None -> ''."""
    if not v:
        return ""
    full = int(v)
    return "★" * full + ("½" if v - full >= 0.5 else "")


def star_points(cx, cy, outer, inner):
    """The 10 corners of a five-pointed star, first point straight up."""
    import math
    pts = []
    for i in range(10):
        r = outer if i % 2 == 0 else inner
        a = math.radians(-90 + 36 * i)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def clip_left(pts, xc):
    """The part of a polygon left of the vertical line x = xc (Sutherland-Hodgman)."""
    out = []
    for i in range(len(pts)):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % len(pts)]
        if x1 <= xc:
            out.append((x1, y1))
        if (x1 <= xc) != (x2 <= xc):
            t = (xc - x1) / (x2 - x1)
            out.append((xc, y1 + t * (y2 - y1)))
    return out


def decreasing_weighted_avg(values):
    """Expected value with linearly decreasing weights by position, values given newest first.
    With n values the weights are n, n-1, ..., 1, normalised to sum to 1
    (for 10 values: 0.10, 0.09, ..., 0.01, each divided by 0.55). None if empty."""
    if not values:
        return None
    n = len(values)
    return sum(v * (n - i) for i, v in enumerate(values)) / (n * (n + 1) / 2)


PAPER = re.compile(r"\b(past ?papers?|papers?|mocks?|exams?|tests?|quiz(?:zes)?|marked|20[0-3]\d)\b", re.I)


def is_paper(text):
    """Does a note sound like a past paper, mock or exam ("2024 paper", "mock exam")?"""
    return bool(text and PAPER.search(text))


def parse_mark(text):
    """A mark as a percentage: "34/50" -> 68.0, "68%" or "68" -> 68.0, blank -> None. ValueError if it isn't one."""
    t = (text or "").strip().replace(",", ".")
    if not t:
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:/|out of)\s*(\d+(?:\.\d+)?)", t, re.I)
    if m:
        got, of = float(m.group(1)), float(m.group(2))
        pct = got / of * 100 if of else -1
    else:
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%?", t)
        pct = float(m.group(1)) if m else -1
    if not 0 <= pct <= 100:
        raise ValueError(text)
    return round(pct, 1)


def fmt_mark(pct):
    """68.0 -> "68%", 67.5 -> "67.5%"."""
    return f"{pct:.1f}".rstrip("0").rstrip(".") + "%"


SYMBOLS = frozenset("\u2713\u2605\u2606\u25b2\u25bc\u22ef\u25a8\u2715")


def for_symbols(font, text):
    """The font to draw this text in. Segoe UI has no ticks, stars or triangles, and the first one makes Windows search
    every installed font for it (a tenth of a second); its symbol font has them, and the same letters."""
    return ("Segoe UI Symbol",) + tuple(font[1:]) if SYMBOLS.intersection(text or "") else font
