# Ideas for later

Suggestions that were discussed but not built yet, kept so nothing gets lost.

## Speed
- **Cache "your usual day"** for the pace chart: it only depends on past days, so work it out once a day.
- **Load lazily at start-up:** Stats, the reports, the editor and Pillow only when first opened (start ~0.7 s -> ~0.5 s).
- **Cache data between Stats refreshes:** only re-read when something changed (reload ~50 ms -> under 5 ms).
- **Remember text measurements** used to fit labels (each page draws ~15-20% faster).

## Accuracy and focus
- **Idle detection:** no keyboard/mouse input for ~10 min during a session -> "Still focusing?" and offer to remove the idle time (reads only Windows' last-input time).
- **Do Not Disturb while focusing:** switch on Windows Focus Assist for the session (check what Windows 11 allows).

## Getting started faster
- **Session presets:** one click for "MA221 problem set - 50m - strict" (3-4 favourites as chips under the tag).
- **Tray icon and start with Windows,** so the hotkey and reminders always work.
- **Keyboard shortcuts sheet:** press ? to see them all.

## Motivation and planning
- **Exam countdown on the home screen:** nearest deadline under the dial ("MA221 exam in 23 days - 12h to go").
- **End-of-day summary** at a chosen time, with the Today report one click away.
- **Weekly goal coach:** on Mondays, a suggested weekly goal from the last 4 weeks.

## Reviewing your work
- **Notes journal:** all session notes by day, searchable (a study log).
- **Undo toast** after editing, re-tagging or deleting a session in Stats.

## Look and feel
- **Smooth (anti-aliased) round buttons, segmented controls and pill buttons,** like the dial and switches.
- **Calendar events on the day dial** as faint marks (declined for now).

## Getting it to people
- **Microsoft Store (MSIX):** free individual developer account; Microsoft signs the app, so no SmartScreen warning. Needs the data moved to the app-data folder.
- **Installer** (Inno Setup) and/or Nuitka build.

## Bigger features
- Website blocking (browser extension), task estimates, the Mac app, then website and iPhone/iPad.

## More ideas (22 Dec)
- **Year in review:** a "Wrapped"-style summary of the year (hours, best month, longest session, top subject, streaks, typical start time) as a shareable image with the DeepTime brand.
- **Pause reasons:** tap why you paused (phone, food, toilet, distracted, stuck) or skip; Stats shows why you pause, not just when.
- **Which subject you focus best on:** focus efficiency and pauses per hour for each tag.
- **Session intentions:** say what you will finish before starting, tick done or not at the end; a completion rate.
- **Milestones:** quiet celebrations at 100 h, 500 h, your first 6-hour day and so on.
- **Light theme,** optionally following Windows' own light/dark setting.
