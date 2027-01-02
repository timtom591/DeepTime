<p align="center"><img src="docs/images/timer-day-dial.png" width="380" alt="DeepTime: your day around a 24-hour dial"></p>

<h1 align="center">DeepTime</h1>

<p align="center"><b>A focus timer for Windows that shows honestly how much deep work you do, and when.</b><br>
A mirror, not a blocker: it times your sessions, draws your day around the clock, and turns it into stats you can learn from.</p>

<p align="center">
<a href="#your-day-around-the-clock">Tour</a> ·
<a href="#getting-started">Getting started</a> ·
<a href="docs/README.md">Full guide</a> ·
<a href="#for-developers">Developers</a>
</p>

*Screenshots use made-up demo data (Maths, Economics, Reading).*

---

## Your day around the clock

When nothing is running, the ring is a **24-hour dial**: 00:00 at the bottom, 12:00 at the top. Every stretch of focus
is an arc in its subject's colour, the white line is *now*, and the small **‹ ›** arrows step back through earlier days.
In countdown mode the dial previews **when you'll finish**.

<p>
<img src="docs/images/timer-yesterday.png" width="330" alt="An earlier day on the dial">
<img src="docs/images/countdown-preview.png" width="330" alt="A countdown showing when it ends">
</p>

## Focus sessions

**Start** a timer or a countdown for a subject, **pause** for interruptions or take a timed **break**. Pauses, breaks and
sleep never count as focus. While you work, the ring fills against your usual session length; afterwards you can rate
your focus and leave a note. Focus cycles, strict countdowns, focus sounds and app blocking are there if you want them.

<p>
<img src="docs/images/timer-running.png" width="300" alt="A session running">
<img src="docs/images/timer-paused.png" width="300" alt="Paused">
<img src="docs/images/after-session.png" width="300" alt="After a session">
</p>

**Mini mode** keeps a small pill on top while you work: click to pause, double-click for the full window.

<img src="docs/images/mini-mode.png" width="260" alt="Mini mode">

## Built for exams

List each subject's **topics** and rate them red, amber or green. **Revise next** puts the weakest and longest-forgotten
first; one click and the timer is ready for it.

<img src="docs/images/stats-revision.png" width="760" alt="Revision: what to revise next, topics in red, amber and green">

**Split a countdown into questions** and the ring paces you through a past paper. Give it a **mark** afterwards, watch your
marks over time, and tick off the papers still to do.

<p>
<img src="docs/images/exam-pacing.png" width="330" alt="A countdown split into four questions">
<img src="docs/images/stats-papers.png" width="480" alt="Past papers: marks over time">
</p>

Full guide: [Revision](docs/revision.md).

## Stats that tell you something

Six pages, each answering one question: **Today** (how is today going?), **Progress** (more or less than before?),
**Subjects** (how is each one doing?), **Revision** (what next?), **Insights** (when and how do I work best?) and **History**
(what did I do?).

**What stands out** puts your numbers into words: *"You're pausing more: 8.5 times an hour"*, *"Early starts make longer days:
3h 50m against 2h 34m"*. It only speaks when there's enough data behind it.

<p>
<img src="docs/images/stats-insights.png" width="440" alt="Stats: Insights">
<img src="docs/images/stats-subjects.png" width="440" alt="Stats: Subjects">
</p>
<p>
<img src="docs/images/stats-today.png" width="440" alt="Stats: Today">
<img src="docs/images/stats-history.png" width="440" alt="Stats: History">
</p>

## Reports you can share

The **Today report**, **Weekly report** and **Year in review** each have *Copy as image*, ready to paste anywhere.

<p>
<img src="docs/images/report-today.png" width="290" alt="Today report">
<img src="docs/images/report-weekly.png" width="290" alt="Weekly report">
<img src="docs/images/report-year.png" width="290" alt="Year in review">
</p>

## Goals that fit how you study

Daily and weekly goals (with a suggestion based on your last four weeks), per-subject goals as hours or as **shares
that always add up to 100%**, deadlines that tell you how much a day is left, and rest days that don't break a streak.

<img src="docs/images/goals.png" width="560" alt="Goals in share mode">

## Private by design

Everything stays on your PC. Only session times, pauses, breaks, subjects, ratings and notes are recorded: **no window
titles, keystrokes, mouse activity or screenshots**. Daily backups, one-click restore, and crash recovery that saves a
running session every minute. Press **?** on the timer for every keyboard shortcut.

---

## Getting started

1. Download the zip, **right-click > Extract All**, and run **DeepWork.exe**.
2. If Windows says *"Windows protected your PC"*, click **More info > Run anyway** (once).
3. A short welcome asks for your daily goal and your subjects. Pick a subject, press **Start**.

**Updating:** close the old version, extract the new zip and run it. Your data lives in
`C:\Users\<you>\Deepwork\data`, so it carries over (a backup is taken first).

**Full guide with every screen:** [docs/README.md](docs/README.md): [the timer](docs/timer.md) ·
[stats](docs/stats.md) · [reports](docs/reports.md) · [goals](docs/goals.md) · [settings](docs/settings.md) ·
[your data](docs/data.md) · [FAQ](docs/faq.md)

---

## For developers

<details>
<summary><b>Run, build, code layout, data and release checks</b></summary>

### Run and build

    python run.py                                      # from source
    powershell -ExecutionPolicy Bypass -File build.ps1 # test, build app\DeepWork\DeepWork.exe, launch

`build.ps1` closes the running app gracefully first, so a session in progress is saved.

### Where things live

| File | What it does |
|---|---|
| `run.py` | Entry point (also what PyInstaller builds) |
| `deepwork/app.py` | Main timer window and everything it runs (sounds, blocking, schedule, undo, keep-awake) |
| `deepwork/dial.py` | The smooth (anti-aliased) ring, switches and round buttons |
| `deepwork/mini.py` | Mini mode |
| `deepwork/pages.py` | Pages: goals, reports, trash and the rest open inside the window they came from, with ‹ Back |
| `deepwork/revise.py` | Topics, papers to do, presets: the maths (tested), their pages and the topic dropdown |
| `deepwork/report.py` | Today report, Weekly report, Year in review, Copy as image |
| `deepwork/settings.py` | Settings (sidebar of categories), schedule, blocked apps, restore, shortcuts |
| `deepwork/editor.py` | Add or edit a session, session details, goals, trash |
| `deepwork/stats/base.py` | Stats window: pages, drawing helpers, scrolling, filters |
| `deepwork/stats/today.py` | Overview, Today, Plan, Goals, Deadlines |
| `deepwork/stats/review.py` | Review, subjects, focus quality, records, recent sessions, notes |
| `deepwork/stats/analysis.py` | Focus time, What stands out, When you focus, How sessions go, Weekly hours, Badges |
| `deepwork/stats/calendar.py`, `charts.py`, `common.py` | Calendar, shared charts, the list of sections |
| `deepwork/insights.py` | The maths behind the stats (pure functions, tested in `tests/test_insights.py`) |
| `deepwork/store.py` | All database access (the UI never touches SQL) |
| `deepwork/plan.py`, `focus.py`, `onboarding.py` | Today's plan; sounds, blocker, calendar, schedule, badges; welcome |
| `deepwork/widgets.py`, `util.py`, `config.py`, `winapi.py`, `logo.py` | Shared widgets, helpers, settings and themes, Windows calls, logo |
| `tests/` | `python -m unittest discover -s tests -t .` |
| `tools/` | Checks (snapshot, visual, readability, bug hunt), demo data and docs screenshots |

### Data

`data/deepwork.db` (SQLite), with daily backups in `data/backups/` (last 14). Kept out of git.
Tables: `sessions`, `events` (start/pause/resume/stop/sleep gap), `tags`, `goals`, `goal_history`, `deadlines`,
`calendar_events`, `settings`. Stats > ⋯ > Export writes every table as CSV.

### Versions

`vX.Y`: X for major changes, Y for minor ones. Every version is a git tag; see `CHANGELOG.md`. Ideas for later are in
`IDEAS.md`.

### Checks before every release

1. `python -m pyflakes deepwork tests tools`
2. `python -m unittest discover -s tests -t .` (includes the snapshot of every number and label on the timer and stats)
3. `python tools/visual_check.py few` and `... many` (no overlapping or cut-off text)
4. `python tools/readability.py` (no text drawn over bars, lines or shapes)
5. `python tools/overlap_check.py` (no overlapping text on any Stats page, at every tight window width and period)
6. `python tools/pages_check.py` (pages open inside their window, fit, and keep their keys to themselves)
7. `python tools/fit_check.py` (every state of the timer fits common screens, in a window and in full screen)
8. `python tools/bug_hunt.py` (must report 0 problems)
9. If a change is meant to alter the screens: `python tools/snapshot.py record`
10. If it changes how the app looks: `python tools/docs_shots.py` (refreshes the screenshots here)

</details>
