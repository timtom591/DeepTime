# Ideas for later

Suggestions that were discussed but not built yet, kept so nothing gets lost.

## Speed
- **Cache "your usual day"** for the pace chart: it only depends on past days, so work it out once a day.
- **Load lazily at start-up:** Stats, the reports, the editor and Pillow only when first opened (start ~0.7 s -> ~0.5 s).
- **Cache data between Stats refreshes:** only re-read when something changed (reload ~50 ms -> under 5 ms).
- **Remember text measurements** used to fit labels (each page draws ~15-20% faster).

## Accuracy and focus
- **Idle detection** (built, switched off for now): no keyboard/mouse input for ~10 min during a session -> "Still focusing?" and offer to remove the idle time (reads only Windows' last-input time).
- **Do Not Disturb while focusing:** switch on Windows Focus Assist for the session (check what Windows 11 allows).

## Getting started faster
- **Session presets:** one click for "MA221 problem set - 50m - strict" (3-4 favourites as chips under the tag).
- **Tray icon and start with Windows,** so the hotkey and reminders always work.

## Motivation and planning
- **End-of-day summary** at a chosen time, with the Today report one click away.

## Reviewing your work
- **Undo toast** after editing, re-tagging or deleting a session in Stats.

## Look and feel
- **Calendar events on the day dial** as faint marks (declined for now).

## Getting it to people
- **Microsoft Store (MSIX):** free individual developer account; Microsoft signs the app, so no SmartScreen warning. Needs the data moved to the app-data folder.
- **Installer** (Inno Setup) and/or Nuitka build.

## Bigger features
- Website blocking (browser extension), task estimates, the Mac app, then website and iPhone/iPad.

## More ideas (22 Dec)
- **Session intentions:** say what you will finish before starting, tick done or not at the end; a completion rate.
- **Light theme,** optionally following Windows' own light/dark setting.

## Exam season (1 Jan)
- **Revision topics with red / amber / green:** list each subject's topics, rate your confidence after a session, and see what to revise next (weakest and longest ago first), with the time spent on each.
- **Not studied lately:** a quiet line when a subject with a deadline hasn't been touched for a week ("AC102: 9 days ago").
- **Papers still to do:** tick off years per subject (2019-2025), linked to their marks.

