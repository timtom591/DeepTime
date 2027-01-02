# Ideas for later

Suggestions that were discussed but not built yet, kept so nothing gets lost. Tidied after v5.3.

## Next up
- **Marks and topics in the weekly report,** and your best unbroken stretch of the week, so revision shows up there too.
- **A target for your first pause:** "What stands out" says when it usually comes (8 minutes, say) and what to aim for (10). Show that target as a
  small mark on the ring while you work, and count how often you reach it.
- **What stands out, per subject:** it looks at everything at once now. With a subject selected, it could say what's different about that one.
- **Light theme,** optionally following Windows' own light/dark setting. Every colour is already in one place (config.py), but each page needs checking.
- **Tray icon,** so the pause/play key and reminders work with the window closed.

## Speed
- **Stats > Progress** is the slowest page (about 0.12 s); most of that is the year calendar. Draw it once a day and keep the picture.
- **Cache "your usual day"** for the pace chart: it only depends on past days, so work it out once a day.
- **Cache data between Stats refreshes:** only re-read when something changed (reload ~50 ms -> under 5 ms).
- **Start-up** is close to its floor (about 1.3 s from source): a third of it is Windows' window toolkit loading. What's left is Pillow (0.17 s), which
  could load after the window appears if the ring were drawn plainly for a moment.
- **The layout check** takes 10 minutes or more (tools/visual_check.py). It redraws every section for 216 combinations; testing each page on its own would be much faster.

## Accuracy and focus
- **Idle detection** (built, switched off for now): no keyboard/mouse input for ~10 min during a session -> "Still focusing?" and offer to remove the idle time (reads only Windows' last-input time).
- **Do Not Disturb while focusing:** switch on Windows Focus Assist for the session (check what Windows 11 allows).
- **Website blocking** (needs a browser extension).

## Planning
- **Task estimates:** guess how long something will take, and see how good your guesses are.
- **Calendar events on the day dial** as faint marks (declined for now).

## Getting it to people
- **A fresh zip for friends:** the last one made was v4.8, before the small-laptop fix.
- **Microsoft Store (MSIX):** free individual developer account; Microsoft signs the app, so no SmartScreen warning. Needs the data moved to the app-data folder.
- **Installer** (Inno Setup) and/or Nuitka build.

## Bigger
- The Mac app, then the website, then iPhone and iPad.
