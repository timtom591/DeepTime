# Changelog

Versions are `vX.Y`: **X** goes up for major changes (new data model, big redesigns) and Y restarts at 1;
**Y** goes up for minor changes (features, improvements, fixes). Each version is a git tag.

## v5 — built for exams

- **v5.3** A calmer timer: today's goal, what each subject still needs and the week are each shown once. While you work, the line under the ring says how long you've gone without a pause, and when it's your best stretch today. Rounded text fields. Settings in six full pages instead of eight half-empty ones, with your goals in reach. The app is called DeepTime everywhere. Stats > Progress draws faster.
- **v5.2** A clearer, faster Stats. Six pages that each answer one question, with nothing shown twice: Today, Progress, Subjects (one table instead of four cards), Revision, Insights and History (one list by day, notes included). New: What stands out puts your numbers into words. The more detailed charts are behind All charts. Less chrome: one row of controls, everything else under ⋯. One word, subject, everywhere. Faster: the app starts in about 60% of the time, Stats opens three times as fast and Settings four times.
- **v5.1** The timer fits every screen: in full screen and on small laptops the dial leaves room for everything below it (Start could be off the bottom). Year in review opens on last year in January, with ‹ › to move between years; the calendar's Year view shows the last 12 months and counts days from your first session. Revise next uses your deadlines: near ones pull topics up, passed ones drop out. Any past session can have a topic, and search finds topics. Exports include topics, papers and pause reasons. Fixed: today's value label on the Focus time chart could hide part of the bars next to it.
- **v5.0** A Revision page in Stats: list each subject's topics, rate them red, amber or green, and see what to revise next (weakest and longest
  ago first), with the time spent on each. Papers to do, ticked off by your notes and filled in with your marks. On the timer: pick a topic under the
  subject, one-click presets ("Maths · 2h · 4 questions"), a quiet line when a subject hasn't been studied for a week, and an evening summary.
  After a session: rate the topic, and say whether you finished what you set out to do (Stats > Patterns shows which session lengths get things done).
  Undo (Ctrl+Z) for edits, new tags and deletes in Stats. Start with Windows.

## v4 — your day at a glance

- **v4.18** While paused, the ring shows this session on the 24-hour dial: focus, pauses (thin grey) and breaks (thin green), with when it started and, for a countdown, when it will now end. Exam pacing: split a countdown into questions and the ring shows which one you should be on. Marks for past papers: add 34/50 or 68% after a session (or to any old one) and see them over time in Stats > Progress > Past papers.
- **v4.17** Far fewer windows: goals, sessions, details, trash, sections and the reports open as pages inside Stats, blocked apps, schedule and restore inside Settings, shortcuts and the welcome over the timer, each with ‹ Back (or Esc). Search is a field in History that filters as you type (Ctrl+F). Pause reasons: tap why you paused, and see why you pause on the Patterns page. Smooth corners on every card and pill; readable secondary text in every theme. Stats redraws about three times faster with long tags and notes. Fixed: overlapping text in two-column Stats, month labels running together, too many lines on the When chart after a year of data, half-empty wide pages.
- **v4.16** Stats on wide windows: sections stop growing at a comfortable width and stay centred, and when two fit side by side they sit in two balanced columns.
- **v4.15** Smooth (anti-aliased) segmented controls, pill buttons, the tag pill and the Settings cards, matching the dial, switches and round buttons.
- **v4.14** Fixed: clicking a tag no longer shrinks the selected period (it starts at your first session of any tag), so the Tags table and every other number stay put when you filter.
- **v4.13** Year in review (Stats > ⋯); milestones; weekly goal suggestion in Goals; nearest-deadline countdown under the tag; keep the screen awake while you focus; keyboard shortcuts sheet (?); notes journal (History); focus quality by subject (Progress); Goals sliders you set stay put and Enter applies a share; chart values no longer have lines running through them (new readability check); sentence case and consistent wording throughout; smooth round buttons. Away detection is built but switched off.
- **v4.12** Goals share mode: type an exact percentage next to each slider (the others rebalance to 100%).
- **v4.11** Goals: set per-tag weekly goals in hours or as shares of your weekly goal, with sliders that always add up to 100%.
- **v4.10** Step back through earlier days on the home dial with small ‹ › arrows (or the arrow keys); starting a session returns to today.
- **v4.9** Session timelines: focus in the tag's colour, pauses as grey stripes, breaks as green stripes, sleep left out; finished subjects on the plan line keep a dimmed shade of their colour; rest days that don't break a streak; double-click mini mode for the full window.
- **v4.8** Faster: the pace chart works out its curves in one pass (12x faster), sessions and focus spans are read once and shared, Stats only refreshes live on the pages that change; the two reports share one base (the Today report gains the DeepTime brand line); dead code and the archived legacy folder removed; calendar and per-session event indexes. IDEAS.md keeps the suggestions for later.
- **v4.7** Smaller app (unused parts of Pillow left out: 42 MB -> 31 MB); smooth switches; Settings no longer flicks through every category when it opens; the countdown chunk is a lighter shade of the tag colour; the Full screen link only appears in full screen (use the window's maximise button).
- **v4.6** The ring around the clock is drawn smooth (anti-aliased; Pillow now bundled); All time by subject card on the Progress page (click a subject to filter Stats).
- **v4.5** The weekly report carries the DeepTime logo and name (included when you copy it as an image).
- **v4.4** The countdown chunk on the day dial uses the tag's own colour.
- **v4.3** The now line on the day dial is white.
- **v4.2** Stats in six pages (Today, Progress, Trends, When, Patterns, History) with a simpler header; Settings with a sidebar of categories; Today report and copy-as-image for both reports; click a session timeline for its details; restore a backup; floating hover bubbles; periods start at your first session; goal line under the ring; motivating streak tile; longest stretch tile; the day dial only while idle, rotated (00 at the bottom), with the countdown finish chunk and exact-size pieces; mini mode shows the pause/break timer.
- **v4.1** The day ring looks like the Today timeline (tick every hour, numbers every 3 hours, a thin line at now); fixed very short spans drawing as a full blue ring (Windows draws a near-zero arc as a whole circle).
- **v4.0** The ring on the home screen is your day: 0:00 at the top, clockwise to 24:00, each stretch of focus in its tag's colour with the gaps left empty, the session running now growing live and a white marker at the current time (Settings: 24h day ring / session ring / bar). Sleep never counts as focus or pause; it's shown as sleep, also inside pauses.

## v3 — focus tools

- **v3.37** Pauses run by the real clock from the moment you paused, so sleep during a pause counts as pause (it used to be filed as a sleep gap); one-time repair moves that time back for past sessions (backup first). Every session in Today shows pauses and breaks separately and a timeline from 0 to its full length (focus, pause, break, sleep) with hover details and a legend.
- **v3.36** Focus efficiency card: today's figure (live), compared with your best day (days with 1h+ of focus) instead of a red/amber/green 0-100% bar; green only at or above your best.
- **v3.35** Past 12 o'clock the whole ring changes to the overtime colour (the white marker still shows how far round you are).
- **v3.34** Start time and End time distributions are dot plots: one point per session, stacked by hour and coloured by tag.
- **v3.33** End time distribution (when sessions stop), next to Start time.
- **v3.32** Two new distributions in Session patterns: First pause (focus before your first pause) and All pauses (focus time into the session at every pause or break), with medians and tag colours.
- **v3.31** The tag picker is a dropdown inside the window (under the tag, or where you clicked in Stats) instead of a separate pop-up; closes on a pick, a click elsewhere, or Esc.
- **v3.30** Code review: a running session survives a crash or power cut (saved each minute, recovered at the next start); thread-safe Insert key; focus timed by a monotonic clock (clock changes add nothing); one copy at a time (a second launch brings the first forward); moved timetable lessons no longer appear twice; calendar time zones converted; monthly/yearly repeats; friendly calendar errors and a 15-minute retry when offline; theme restart works with apostrophes in paths; CSV export neutralises formulas and includes goal history; database busy timeout, health check with restore from the newest healthy backup, backup before upgrades; errors written to data/errors.log; stats idle while minimised; tests for all of it.
- **v3.29** The window's maximise button (and double-clicking the title bar) puts the timer in full screen.
- **v3.28** Generic examples in the welcome and search hints (ready to share).
- **v3.27** Pace chart: your usual day is the average of your last 7 study days.
- **v3.26** Less dead space: personal records as compact tiles; Session patterns two charts to a row on wide windows; Review table across the whole card; tighter session columns; one-line empty Today; round scales on every chart (2h 4h 6h, 2.5 5); date labels fit their width. Stats page about 10% shorter.
- **v3.25** Audit: no average treats an unfinished today as a full day (per day this week, Review and Calendar daily averages, per studied day, average over period, the 7-day and 4-week average lines, weekly rhythm); 'days studied' doesn't count today as missed before you've studied; 'vs last Tuesday' compares with last Tuesday up to the same time. Goal history: changing your daily goal no longer rewrites the past, so streaks judge each day against the goal it had.
- **v3.24** 'On pace for' (Goals and the Overview card) projects the week fairly: what's done plus your average finished day for each day left, so an unfinished today no longer drags it down (10h 27m by Wednesday morning -> ~36h, not 24h).
- **v3.23** Weekly report: the daily average counts finished days only, so an unfinished today no longer drags it down (Mon 5h 26m + Tue 5h 01m = 5h 13m, not 3h 29m).
- **v3.22** Mini mode is only as wide as its contents (about half the width for '16:41', growing for '1:05:12' or 'paused'); its bar follows the countdown in countdown mode, like the ring.
- **v3.21** Weekly report chart explains itself: bars split by subject colour, a labelled hour scale instead of grey 'full' columns, each day's total above its bar, daily average and daily goal lines with a legend, and a one-line caption.
- **v3.20** The note after a session saves itself as you type (and when you click away or close the app), with a quiet 'Saved ✓'; no Enter needed. Build is sturdier: it builds into a separate folder while the app runs, then closes the app and swaps folders (retrying if a file is briefly locked).
- **v3.19** Pace chart in Today: running total of focus through the day, today vs your usual day (last 4 weeks' study days), with the current time marked, an above / below / on-pace verdict, round gridlines and hover details. tools/history_shot.py screenshots any past version off-screen (screenshots/ stays local).
- **v3.18** Weekly report (Screen Time style: focus time and change, daily bars, sessions, focus efficiency, best day and hours, subjects; week-by-week history; Monday reminder); welcome screen for new users (feature highlights, daily goal, first subject); sentence-case labels, dot tag pill, friendlier totals; sliding segmented controls and switches; tools/render.py renders windows off-screen for design review; build retries if the old exe is still locked.
- **v3.17** Strict countdowns (no pausing; stopping early takes two clicks), focus cycles (countdown, automatic break, next countdown; long break every Nth cycle), break nudges in timer mode; Settings rows a little tighter so it still fits a 1080p screen.
- **v3.16** Apple-style dialogs: pill buttons (main action filled blue, delete in red, capitalised labels) and segmented option pickers; mini mode as a raised card with a visible track; in countdown mode the ring follows the countdown (fills clockwise, back to 12 o'clock at zero, overtime laps after).
- **v3.15** The clock is drawn on the dial (no black box over the ring); the ring has a white marker that keeps going past 12 o'clock, with overtime as a brighter second lap; dark title bars and rounded corners on every window (Windows 11); rounded tag pill; tag menu as a raised card; 'undo'; times over an hour use slightly smaller digits. Test tools now run off-screen (DEEPWORK_OFFSCREEN), so checks never pop up over your work.
- **v3.14** iOS-style Settings: grey group headings over rounded cards, label left and control right, switches for on/off options, segmented controls for the rest.
- **v3.13** Apple-style stats: every section on a rounded card, large bold title and section titles, segmented controls (period, bars/lines, calendar, review), tag chips, pill navigation buttons. Timer plan line says what's left ('2h 40m left').
- **v3.12** Apple-style timer: Apple theme (default; system colours on black), segmented Timer / Countdown control, progress ring around the clock (Settings: ring or bar), round tinted buttons like the iPhone Clock app, pill tag, filled text fields.
- **v3.11** Two ways to step away: 'pause' (open-ended, as before; Space / Insert) and 'break' (B): a timed break (5/10/15/30 min or no limit under the clock): it counts down, and when it's over the timer comes forward and flashes (optional sound) and counts how far over you are. Full screen: F11 or the 'full screen' link (Esc or F11 to leave; Esc no longer stops a session in full screen). Pauses and breaks are recorded separately: Today, Pauses and the end-of-session summary show both, with breaks that ran over.
- **v3.10** Undo stop also un-earns badges that only the undone session earned; switching tag mid-session switches the progress bar to that tag's own average straight away.
- **v3.9** Bug fixes: a paused timer no longer covers the stats or settings window while you use it; search treats % and _ literally; after the PC wakes from sleep, schedule items that were long past no longer all fire at once. New tools/bug_hunt.py (edge-case datasets + random actions).
- **v3.7** Restructure: the 2,000-line stats.py is now a package of seven smaller files (common, base, charts, today, review, calendar, analysis), code moved unchanged; the snapshot test confirms all 3,727 lines on screen are identical.
- **v3.6** Plan labels say what a tick means (EC2C1 ✓ today, ✓ today's share, plus time left this week); deleted sessions go to a trash for 30 days (restore or delete forever); search notes and tags in Recent sessions; the progress bar uses the tag's own average once it has 5 sessions (setting).
- **v3.5** Removed the iCloud Drive backup (backups stay in the data folder only). Local daily backup still runs if the app stays open past midnight.
- **v3.4** Daily off-PC backup: each daily backup is also copied to iCloud Drive / Deep Work backups (last 14 kept; real data only; Settings -> Data). Snapshot test: everything the timer and 7 stats views show for a fixed dataset at a frozen time, so the coming restructure can prove nothing changed (tools/snapshot.py).
- **v3.3** While paused the timer re-pins itself above every window (including other always-on-top windows) and un-minimises itself every 2 s, without taking focus.
- **v3.2** Today is a full section: headline numbers, longest session, first start, focus efficiency and pauses, time per tag, the timeline, and every session today with its note (plus the one running). Plan for today has its own section.
- **v3.1** Focus sounds (brown / pink / rain / white noise, generated locally, play only while you focus); app blocking (minimises chosen apps while you focus; program names only, nothing recorded); calendar import (.ics file or link, shown on the timer and on the Today and week timelines); schedule (reminders and planned sessions that bring the timer forward with tag and countdown ready); themes (Dark, Midnight, Forest, Retro); badges (18 milestones, announced when you earn them, Badges section in stats).

## v2 — privacy and insight

- **v2.28** New: weekly rhythm heatmap (weekday × hour), ideal session length (rating vs length, best band shaded), pauses per focused hour by week, first-start-time trend, weekly progress per tag vs goal, personal records. Merged: Hourly + Focus quality → When you focus best; Distributions + Ratings → Session patterns.
- **v2.27** Overview cards (this week vs goal with pace forecast, streak, focus efficiency, typical session with sparkline, best hours); Focus time chart gets a goal line, a 7-day / 4-week rolling average and value labels on today and the best bar.
- **v2.26** 'paused 4:12' line while paused; stats jump bar; show/hide/reorder stats sections (⋯ sections); session summary when you stop (length, pauses, % of usual, tag total today).
- **v2.25** While a session is paused the timer window comes to the front and stays on top of other apps (also when paused with the Insert key); back to normal on resume or stop. Setting: Stay on top while paused.
- **v2.24** Click a timeline block (Today or week) to edit that session; clicking a plan item sets the tag and a countdown for what's left; sessions under 10 minutes are ignored in the expected session (setting); live stats while a session runs (refresh each minute, plan and totals include it); undo stop for 10 s (link or Ctrl+Z).
- **v2.23** Week view is seven stacked day timelines like Today's: tag-coloured blocks to the minute, pauses as gaps, hand-added sessions outlined, hover for details.
- **v2.22** Today's plan sticks to today's target (daily goal): split between tags by what each needs, counts what you've done, spare time goes to tags still behind; a note says when goals would need more than that.
- **v2.21** Expected session length uses weights decreasing by position (last 10 sessions: 0.10, 0.09 … 0.01, normalised); Settings: weighting decreasing or equal.
- **v2.20** Review back to this / last / change columns, with change computed directly between the two numbers shown (per-day column removed).
- **v2.19** Review shows a per-day column so the % change is visibly comparing per-day averages (e.g. 2h 21m vs 2h 10m = +8%), with the day counts stated.
- **v2.18** Week heatmap shows 15-minute boxes (four per hour, wider gaps between hours); hover shows the exact quarter.
- **v2.17** Settings window (timer, progress bar, pause/play key, mini mode, plan, night hours, data folders); Insert (configurable) starts/pauses/resumes from any app; today's plan per tag from goals and deadlines on the timer and in stats; mini mode, an always-on-top draggable pill.
- **v2.16** Calendar hover read-out no longer clashes with the title bar: it temporarily replaces the summary line under the grid and is restored when the mouse leaves.
- **v2.15** Week heatmap hides 22:00–05:00 unless you worked then; all-time total moves from the main window into an "All time" line in stats; new Distributions section (focus per studied day, session length, start time) with median, middle half, average and max, one curve per tag in line view.
- **v2.14** Visual fixes: line-view tag key moves to the subtitle line and shortens or summarises (+N more) instead of running off the window; long tag names are shortened with … in every column; the tags table's share bar no longer hits the date; the year summary wraps; hover read-outs never cover section titles. Added tools/visual_check.py.
- **v2.13** Bug fixes: the timer no longer loses time if the PC clock moves back during a session (e.g. when the clocks go back); closing stats mid-resize or mid-scroll no longer leaves a stray timer; saving a session is safe even if the window is already gone; unused code removed.
- **v2.12** Calendar and review periods get proper ‹ › buttons with hover and a larger click area, a "back to now" link, and ← / → keys to step through past weeks, months and years.
- **v2.11** Calendar heatmaps for year, month (calendar grid) and week (hour-by-hour), each navigable. Version shown in the stats window title.
- **v2.10** Review section: week / month switch, step back through past periods, best day and days studied.
- **v2.9** Countdown end is silent: visual flash only.
- **v2.8** Countdown keeps counting overtime with a flash and taskbar alert; weekly review compares against all of last week using daily rates.
- **v2.7** Hand-added sessions stand out on the Today timeline; add/edit warns about overlapping sessions.
- **v2.6** Today timeline labels every hour; "daily average this week" replaces "vs yesterday".
- **v2.5** Richer Today section with a timeline of the day; bars / lines view with one line per tag.
- **v2.4** Progress bar uses a weighted recent average (last 10 sessions, newest 5 count double); session note can be written before and during a session.
- **v2.3** Smooth eased scrolling in stats; charts and calendar drawn as single images (about 2× faster).
- **v2.2** Letterboxd-style 5-star focus ratings with half stars.
- **v2.1** Foreground-window logging removed and erased; goal pace; per-tag deadline targets; tag colours across stats.

## v1 — modular app

- **v1.4** Build script closes the app through its visible window so it reliably saves and exits before building.
- **v1.3** Calendar and goal bars scale sensibly on wide windows; build script waits for the app to exit.
- **v1.2** Stats window layout follows the window width; keyboard scrolling.
- **v1.1** Modular package with tests; manual session editing; goals; session notes; weekly review; focus-quality stats; CSV export; analysis notebook; save on shutdown; build script.
