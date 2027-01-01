# Ideas for later

Suggestions that were discussed but not built yet, kept so nothing gets lost.

## Speed
- **Cache "your usual day"** for the pace chart: it only depends on past days, so work it out once a day.
- **Load lazily at start-up:** Stats, the reports, the editor and Pillow only when first opened (start ~0.7 s -> ~0.5 s).
- **Cache data between Stats refreshes:** only re-read when something changed (reload ~50 ms -> under 5 ms).

## Accuracy and focus
- **Idle detection** (built, switched off for now): no keyboard/mouse input for ~10 min during a session -> "Still focusing?" and offer to remove the idle time (reads only Windows' last-input time).
- **Do Not Disturb while focusing:** switch on Windows Focus Assist for the session (check what Windows 11 allows).

## Getting started faster
- **Tray icon and start with Windows,** so the hotkey and reminders always work.

## Motivation and planning

## Reviewing your work

## Look and feel
- **Calendar events on the day dial** as faint marks (declined for now).

## Getting it to people
- **Microsoft Store (MSIX):** free individual developer account; Microsoft signs the app, so no SmartScreen warning. Needs the data moved to the app-data folder.
- **Installer** (Inno Setup) and/or Nuitka build.

## Bigger features
- Website blocking (browser extension), task estimates, the Mac app, then website and iPhone/iPad.

## More ideas (22 Dec)
- **Light theme,** optionally following Windows' own light/dark setting.
