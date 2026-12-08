"""Paths, constants and colours."""
import sys
from pathlib import Path

APP_VERSION = "2.27"     # vX.Y: X = major, Y = minor (see CHANGELOG.md)
GAP_THRESHOLD_S = 10         # a tick gap longer than this means the PC slept; not counted as focus
MIN_SESSION_S = 60           # shorter sessions are kept but marked 'short' and left out of stats
DEFAULT_AVG_S = 25 * 60      # progress-bar baseline until you have finished sessions
POST_SESSION_S = 45          # how long the rating / note prompt stays after a session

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
BG, FG, DIM, GRID = "#0E0E0E", "#E8E8E8", "#5A5A5A", "#222222"
PANEL, BORDER = "#161616", "#2E2E2E"
ACCENT, ACCENT2 = "#4FA3FF", "#9ACBFF"
RED, AMBER, GREEN = "#E5484D", "#F5A524", "#46C46E"
HEAT = ["#1A1A1A", "#123A63", "#1A5A9A", "#2F7ED0", "#4FA3FF", "#9ACBFF"]
HEAT_MIN = [0, 1, 30, 60, 120, 240]      # minutes per day for each calendar heat level
# progress colour by fraction of target, blended smoothly between stops
BAR_STOPS = [(0.0, RED), (0.25, RED), (0.8, AMBER), (1.0, GREEN), (1.1, ACCENT)]
# tag colours, handed out in order to new tags (editable in the tag menu)
TAG_COLORS = ["#4FA3FF", "#F5A524", "#46C46E", "#A78BFA", "#F472B6",
              "#2DD4BF", "#FB923C", "#A3E635", "#38BDF8", "#FB7185"]
UNTAGGED = "#6B6B6B"

# progress-bar baseline: weighted average of your most recent sessions
AVG_LAST_N, AVG_RECENT_N, AVG_RECENT_WEIGHT = 10, 5, 2.0   # last 10 sessions, newest 5 count double

# user settings (Settings window) and their defaults; stored in the settings table as "opt_<key>"
SETTINGS = {
    "countdown_min": 50,          # default countdown length
    "flash": True,                # flash when a countdown ends
    "top_when_paused": True,      # keep the timer window on top of other apps while paused
    "post_session_s": 45,         # rating / note prompt stays this long (0 = until closed)
    "avg_last_n": 10,             # progress bar: average of the last N sessions ...
    "avg_weighting": "decreasing", # ... weighted equally, or decreasing by position (newest counts most)
    "avg_min_min": 10,            # ... ignoring sessions shorter than this many minutes (false starts)
    "hotkey": "insert",           # system-wide pause / play key: insert | pause | scroll | f8 | off
    "mini_auto": False,           # switch to mini mode when a session starts
    "mini_alpha": 0.92,           # mini mode opacity
    "mini_pos": "",               # last mini position "x,y"
    "show_plan": True,            # today's plan on the timer window
    "night_hours": "22-5",        # week heatmap hides from-to unless used ("0-0" = never)
}
