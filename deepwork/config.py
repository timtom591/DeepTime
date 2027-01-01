"""Paths, constants and colours."""
import sys
from pathlib import Path

APP_VERSION = "5.1"     # vX.Y: X = major, Y = minor (see CHANGELOG.md)
GAP_THRESHOLD_S = 10         # a tick gap longer than this means the PC slept; not counted as focus
MIN_SESSION_S = 60           # shorter sessions are kept but marked 'short' and left out of stats
DEFAULT_AVG_S = 25 * 60      # progress-bar baseline until you have finished sessions

PROJECT_DIR = Path.home() / "Deepwork"
# Data lives outside the app folder so rebuilds never touch it, and outside AppData because
# Windows sandboxes AppData for programs started from Microsoft Store apps.
DATA_DIR = PROJECT_DIR / "data"
DB_PATH = DATA_DIR / "deepwork.db"
BACKUPS_KEPT = 14
EXPORT_DIR = PROJECT_DIR / "exports"

FROZEN = getattr(sys, "frozen", False)
ICON_PATH = Path(sys.executable) if FROZEN else Path(__file__).resolve().parent.parent / "deepwork.ico"

# colours
BG, FG, DIM, GRID = "#0E0E0E", "#E8E8E8", "#858585", "#222222"
PANEL, BORDER = "#161616", "#2E2E2E"
ACCENT, ACCENT2 = "#4FA3FF", "#9ACBFF"
RED, AMBER, GREEN = "#E5484D", "#F5A524", "#46C46E"
HEAT = ["#1A1A1A", "#123A63", "#1A5A9A", "#2F7ED0", "#4FA3FF", "#9ACBFF"]

# themes (Settings -> Appearance). Read once at start-up, so a change applies after a restart.
THEMES = {
    "apple": dict(BG="#000000", FG="#F5F5F7", DIM="#8E8E93", GRID="#2C2C2E", PANEL="#1C1C1E", BORDER="#2C2C2E",
                  ACCENT="#0A84FF", ACCENT2="#64D2FF", GREEN="#30D158", AMBER="#FF9F0A", RED="#FF453A",
                  HEAT=["#2C2C2E", "#0B3A6E", "#0A5BB5", "#0A84FF", "#409CFF", "#8CC4FF"]),
    "dark": {},
    "midnight": dict(BG="#0B0F1A", FG="#E6EAF2", DIM="#7C869D", GRID="#1C2338", PANEL="#121829", BORDER="#26304A",
                     ACCENT="#7AA2F7", ACCENT2="#B4C8FA",
                     HEAT=["#151B2B", "#1E2D55", "#2B4380", "#3E5FB0", "#7AA2F7", "#B4C8FA"]),
    "forest": dict(BG="#0C110E", FG="#E6EDE8", DIM="#7D8980", GRID="#1C2620", PANEL="#131A15", BORDER="#26332A",
                   ACCENT="#46C46E", ACCENT2="#9BE0B0",
                   HEAT=["#17201A", "#1C3F28", "#24613A", "#2F8A4F", "#46C46E", "#9BE0B0"]),
    "retro": dict(BG="#0F1A0F", FG="#C4E0A0", DIM="#759460", GRID="#1E2E1A", PANEL="#142214", BORDER="#2C4024",
                  ACCENT="#8BAC0F", ACCENT2="#C4E0A0",
                  HEAT=["#1A2618", "#2F4A1F", "#4E6E26", "#6E8E1F", "#8BAC0F", "#C4E0A0"]),
}
THEME_CHOICES = [("apple", "Apple"), ("dark", "Dark"), ("midnight", "Midnight"), ("forest", "Forest"), ("retro", "Retro")]
THEME_FILE = DATA_DIR / "theme.txt"


def _saved_theme():
    try:
        name = THEME_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "apple"
    return name if name in THEMES else "apple"


THEME = _saved_theme()
globals().update(THEMES[THEME])

PAUSE_REASONS = ("Phone", "Food", "Distracted", "Stuck", "Other")
HEAT_MIN = [0, 1, 30, 60, 120, 240]      # minutes per day for each calendar heat level
# progress colour by fraction of target, blended smoothly between stops
BAR_STOPS = [(0.0, RED), (0.25, RED), (0.8, AMBER), (1.0, GREEN), (1.1, ACCENT)]
# tag colours, handed out in order to new tags (editable in the tag menu)
TAG_COLORS = ["#4FA3FF", "#F5A524", "#46C46E", "#A78BFA", "#F472B6",
              "#2DD4BF", "#FB923C", "#A3E635", "#38BDF8", "#FB7185"]
UNTAGGED = "#6B6B6B"

# progress-bar baseline: weighted average of your most recent sessions
AVG_LAST_N = 10                                        # last 10 sessions

# user settings (Settings window) and their defaults; stored in the settings table as "opt_<key>"
SETTINGS = {
    "countdown_min": 50,          # default countdown length
    "flash": True,                # flash when a countdown ends
    "top_when_paused": True,      # keep the timer window on top of other apps while paused
    "break_min": 5,               # pausing starts a break of this many minutes (0 = no limit)
    "break_sound": False,         # also play a short sound when a break is over
    "strict": False,              # strict countdowns: no pausing, stopping early takes two clicks
    "goal_mode": "hours",
    "keep_awake": False,
    "presets": "",                # one-click starts on the timer (JSON; see revise.presets)
    "nag_days": 7,                # mention a subject you haven't studied for this many days (0 = never)
    "summary_hour": 22,           # one line with today's total from this hour (0 = off)
    "questions": 0,               # split a countdown into this many questions (exam practice; 0 = off)
    "pause_reasons": True,        # while paused, offer one-tap reasons (Phone, Food, ...); always optional
    "idle_min": 0,                # away detection: off for now (set minutes to switch it on)          # keep the screen awake while you focus (released when paused or stopped)         # Goals: per-tag weekly goals typed in hours, or as shares of the weekly goal
    "rest_days": "",              # weekdays you take off (digits, 0 = Monday): they don't break a streak
    "cycles": False,              # focus cycles: countdown -> automatic break -> next countdown
    "cycle_every": 4,             # ... a long break every Nth cycle (0 = never)
    "long_break_min": 15,         # ... long break length
    "nudge_min": 90,              # timer mode: suggest a break after this many unbroken minutes (0 = never)
    "post_session_s": 45,         # rating / note prompt stays this long (0 = until closed)
    "avg_last_n": 10,             # progress bar: average of the last N sessions ...
    "avg_weighting": "decreasing", # ... weighted equally, or decreasing by position (newest counts most)
    "avg_min_min": 10,            # ... ignoring sessions shorter than this many minutes (false starts)
    "avg_per_tag": True,          # ... from the current tag's own sessions once it has 5 of them
    "hotkey": "insert",           # system-wide pause / play key: insert | pause | scroll | f8 | off
    "mini_auto": False,           # switch to mini mode when a session starts
    "mini_alpha": 0.92,           # mini mode opacity
    "mini_pos": "",               # last mini position "x,y"
    "show_plan": True,            # today's plan on the timer window
    "night_hours": "22-5",        # week heatmap hides from-to unless used ("0-0" = never)
    "sound": "off",               # focus sound while you focus: off | brown | pink | rain | white
    "sound_vol": "medium",        # low | medium | high
    "block_on": False,            # minimise blocked apps while you focus
    "block_apps": "",             # comma-separated program names, e.g. "discord.exe,steam.exe"
    "ics_url": "",                # calendar link (.ics / webcal), refreshed twice a day
    "schedule": "[]",             # scheduled sessions and reminders (JSON, see focus.parse_schedule)
    "theme": "apple",             # apple | dark | midnight | forest | retro (applies after a restart)
    "progress_style": "day",      # day: 24-hour ring of today | ring: session progress | bar
}
