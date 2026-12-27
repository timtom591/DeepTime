# Deep Work

**[Documentation with screenshots](docs/README.md)**: how the app works, page by page.


A minimal Windows deep-work timer with rich logging and Anki-style stats.

## Run

    python run.py                                        # from source
    powershell -ExecutionPolicy Bypass -File build.ps1   # test, build app\DeepWork\DeepWork.exe, launch

`build.ps1` closes the running app gracefully first, so a session in progress is saved.

## Layout

    run.py                 entry point (also what PyInstaller builds)
    deepwork/config.py     paths, constants, colours
    deepwork/util.py       formatting, time maths, parsing (pure functions)
    deepwork/winapi.py     DPI awareness
    deepwork/store.py      all SQLite access and schema migrations
    deepwork/widgets.py    shared dark widgets, tag menu
    deepwork/editor.py     add/edit/delete session dialog, goals dialog
    deepwork/stats.py      statistics window
    deepwork/app.py        main timer window
    tests/                 python -m unittest discover -s tests -t .
    analysis/              Jupyter notebook (regenerate with tools/make_notebook.py)

## Data

`data/deepwork.db` (SQLite) with daily backups in `data/backups/` (last 14 days). Kept out of git.
Stats → export writes every table as CSV to `exports/<timestamp>/`.

Tables: `sessions`, `events` (start/pause/resume/stop/sleep gap), `tags` (with colours), `goals`,
`deadlines`, `settings`. Views: `v_sessions`, `v_focus_intervals`.
Nothing about your keyboard, mouse or other windows is recorded.


A session lives in memory and is written once when it stops, when the window closes, or when
Windows logs off, restarts or shuts down.

## Versions

`vX.Y`: X for major changes, Y for minor ones. Every version is a git tag; see CHANGELOG.md.


## Where things live

| File | What it does |
|---|---|
| `deepwork/app.py` | Main timer window and everything it runs (sounds, blocking, schedule, calendar line, undo stop) |
| `deepwork/stats/base.py` | Stats window: setup, drawing helpers, scrolling, filters, jump bar |
| `deepwork/stats/today.py` | All time, Overview, Today, Plan, Goals, Deadlines |
| `deepwork/stats/review.py` | Review, Personal records, Recent sessions, search |
| `deepwork/stats/calendar.py` | Calendar year / month / week |
| `deepwork/stats/analysis.py` | Focus time, When you focus best, Session patterns, Tags, By tag, Badges |
| `deepwork/stats/charts.py` | Bars, lines and goal lines shared by the sections |
| `deepwork/stats/common.py` | The list of sections, layout helpers, the sections dialog |
| `deepwork/insights.py` | The maths behind the stats (pure functions, no window code; tested in tests/test_insights.py) |
| `deepwork/store.py` | All database access (the UI never touches SQL) |
| `deepwork/plan.py` | Today's plan |
| `deepwork/focus.py` | Focus sounds, app blocker, calendar parser, schedule, badges |
| `deepwork/settings.py`, `editor.py` | Settings, session, goals, trash and search dialogs |
| `deepwork/widgets.py`, `util.py`, `config.py`, `winapi.py`, `mini.py` | Shared widgets, helpers, constants and themes, Windows-only code, mini mode |

## Safety checks before every release

1. `python -m pyflakes deepwork tests tools`
2. `python -m unittest discover -s tests -t .` (includes the snapshot test: every number and label on the timer and 7 stats views)
3. `python tools/visual_check.py few` and `... many` (no overlapping or cut-off text)
4. `python tools/bug_hunt.py` (empty, odd and real-data cases plus random actions: must report 0 problems)
5. If a change is meant to alter the screens: `python tools/snapshot.py record`
