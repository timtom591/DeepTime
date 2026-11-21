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


def hm(sec):
    """Compact: '2h05'."""
    h, m = divmod(int(sec) // 60, 60)
    return f"{h}h{m:02d}"


def dur(sec):
    """Human duration: '1h 20m', '45m', '0m'."""
    m = int(round(sec / 60))
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def week_start(d):
    """Monday of the week containing date d."""
    return d - timedelta(days=d.weekday())


def split(a, b, unit):
    """Split an interval at day or hour boundaries -> [(start, seconds), ...]."""
    out = []
    while a < b:
        if unit == "day":
            nxt = datetime.combine(a.date() + timedelta(days=1), datetime.min.time())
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
