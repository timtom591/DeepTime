# Deep Work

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
