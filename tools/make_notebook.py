"""Regenerates analysis/deepwork_analysis.ipynb. Run: python tools/make_notebook.py"""
import json
from pathlib import Path

CELLS = [
    ("md", """# Deep Work analysis

Reads `~/Deepwork/data/deepwork.db` read-only, so it is safe to run while the app is open.

First time only: `pip install pandas matplotlib jupyter`, then open this file in VS Code or run `jupyter notebook`."""),
    ("code", """import sqlite3
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

DB = Path.home() / "Deepwork" / "data" / "deepwork.db"
con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)

sessions = pd.read_sql("SELECT * FROM v_sessions WHERE status IN ('done','recovered')", con,
                       parse_dates=["start_ts", "end_ts"])
intervals = pd.read_sql("SELECT * FROM v_focus_intervals", con, parse_dates=["from_ts", "to_ts"])
samples = pd.read_sql("SELECT * FROM samples", con, parse_dates=["ts"])
sessions["hours"] = sessions.duration_s / 3600
sessions["label"] = sessions.label.fillna("untagged")
print(f"{len(sessions)} sessions, {sessions.hours.sum():.1f} focused hours")
sessions.tail()"""),
    ("md", "## Daily focus time with a 7-day average"),
    ("code", """daily = sessions.groupby(sessions.start_ts.dt.normalize()).hours.sum()
daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max()), fill_value=0)
ax = daily.plot(kind="bar", figsize=(12, 4), color="#4FA3FF", width=0.8)
ax.plot(range(len(daily)), daily.rolling(7, min_periods=1).mean().values, color="black", label="7-day mean")
ax.set_xticks(range(0, len(daily), max(1, len(daily) // 15)))
ax.set_xticklabels([d.strftime("%d %b") for d in daily.index[::max(1, len(daily) // 15)]], rotation=45)
ax.set_ylabel("hours"); ax.legend(); plt.tight_layout()"""),
    ("md", "## When you work: weekday × hour heatmap\nBuilt from the exact focus intervals (pauses excluded)."),
    ("code", """import numpy as np
grid = np.zeros((7, 24))
for a, b in zip(intervals.from_ts, intervals.to_ts):
    t = a
    while t < b:
        nxt = min(b, t.floor("h") + pd.Timedelta(hours=1))
        grid[t.dayofweek, t.hour] += (nxt - t).total_seconds() / 3600
        t = nxt
fig, ax = plt.subplots(figsize=(12, 3.5))
im = ax.imshow(grid, aspect="auto", cmap="Blues")
ax.set_yticks(range(7)); ax.set_yticklabels(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
ax.set_xticks(range(24)); ax.set_xlabel("hour of day"); fig.colorbar(im, label="hours"); plt.tight_layout()"""),
    ("md", "## Focus quality: rating by start hour and by session length"),
    ("code", """rated = sessions.dropna(subset=["focus_rating"])
fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 3.5))
rated.groupby("start_hour").focus_rating.mean().plot(kind="bar", ax=a1, color="#4FA3FF", ylim=(0, 5),
                                                     title="average rating by start hour")
bins = [0, 15, 30, 45, 60, 90, 120, 1e9]
names = ["<15", "15-30", "30-45", "45-60", "60-90", "90-120", "2h+"]
rated.groupby(pd.cut(rated.minutes, bins, labels=names), observed=False).focus_rating.mean().plot(
    kind="bar", ax=a2, color="#4FA3FF", ylim=(0, 5), title="average rating by length (min)")
plt.tight_layout()
rated[["minutes", "pause_count", "start_hour", "focus_rating"]].corr()["focus_rating"]"""),
    ("md", "## Hours per tag per week"),
    ("code", """weekly = (sessions.groupby([pd.Grouper(key="start_ts", freq="W-MON", label="left", closed="left"), "label"])
          .hours.sum().unstack(fill_value=0))
weekly.plot(kind="bar", stacked=True, figsize=(12, 4)).set_ylabel("hours")
plt.tight_layout()
weekly.tail()"""),
    ("md", "## What was on screen during focus\nForeground app sampled every 30 s (timer sessions only)."),
    ("code", """focus = samples[samples.state == "focus"]
(focus.app.value_counts().head(15) * 0.5).rename("minutes")"""),
    ("code", """# window titles, e.g. to spot distractions; edit the keywords
keywords = ["YouTube", "WhatsApp", "Instagram", "Netflix", "Reddit"]
hits = focus[focus.title.fillna("").str.contains("|".join(keywords), case=False)]
print(f"{len(hits) * 0.5:.0f} minutes of focus samples matched {keywords}")
hits.title.value_counts().head(20)"""),
    ("md", "## Session notes"),
    ("code", """sessions.dropna(subset=["note"])[["start_ts", "label", "minutes", "focus_rating", "note"]].tail(30)"""),
]


def main():
    cells = []
    for i, (kind, text) in enumerate(CELLS):
        cell = {"cell_type": "markdown" if kind == "md" else "code", "id": f"c{i:02d}", "metadata": {},
                "source": text.splitlines(True)}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    nb = {"cells": cells, "nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}}}
    out = Path(__file__).resolve().parent.parent / "analysis" / "deepwork_analysis.ipynb"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(nb, indent=1), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
