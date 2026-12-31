# Restina: 20-20-20 menubar app for macOS

Every 20 minutes the screen goes dark for 20 seconds so the user looks away.
Product name is Restina. The main file is still called `eyecare.py`.

## Working rules
- Change only what was asked. One fix per commit, so each can be undone alone.
- There are no work schedules. They were removed on purpose. Do not rebuild them.
- Settings UI is `settings.html` in a pywebview window. It is not tkinter.

## Files
- `eyecare.py`: the whole app. There is no sign-up, on purpose
- `settings.html`: the settings window
- `about.html`: the About window. It matches the settings window
- `setup.py`: py2app build config
- `com.restina.app.plist`: sample LaunchAgent for running from source
- `tests/`: run with `python3 -m unittest discover tests` (works without a Mac)
- `~/.restina_settings.json`: the user's settings

## Modes (first command line argument)
- none: menubar app (rumps)
- `overlay`: the dark screen (AppKit), one subprocess per break
- `settings`: settings window (pywebview + a local HTTP server)
- `about`: About window (same kind of window as settings)
- `callcheck`: prints what call detection sees, for testing

## Call detection
Only video calls hold a break. Dictation and other mic apps have no effect.
A call is: the camera in use, or a call app using the mic, or a browser using
the mic while a call tab is open (tab addresses read by AppleScript, only then).
An app that is merely open never counts. The countdown is never paused or
reset. `BreakGate` only holds back a break that is already due.

## Rules that keep it from breaking
- Change settings only through `update_settings(key=value)`. Several processes
  write the file. Never save a whole settings dict you loaded earlier.
- The settings window sends only the key the user changed.
- Touch the menu only on the main thread. Background threads use
  `AppHelper.callAfter`. A one second timer already redraws the menu.
- On/off in the menu is `ToggleView`, drawn by hand (green on, gray off). A
  standard NSSwitch looks off inside a menu. `_refresh_menu()` keeps it in step.
- No long dashes in any text people see.
- `_refresh_menu()` reads memory only. No file or process calls in it.
- Launch at Login only writes or deletes the plist file. Never call
  `launchctl load` (starts a second copy) or `unload` (can quit the app).
- Only one menubar app may run. `acquire_single_instance()` enforces it.
- Never wait on the overlay without a time limit.

## Settings keys
`sound_start`, `sound_end`, `manual_override` (false = off),
`pause_during_calls`, `breaks_today`, `breaks_today_date`

## Network
The app reads restina.app/version. When the user updates, it also downloads
the newest release from GitHub. There is no sign-up and no usage report, on
purpose. Do not add one without asking.

## Updates and releases
The app installs only a download signed with the release key. The private key
is `~/.restina-signing/private.pem`, outside the repo. Never commit it, and
keep a backup: without it, installed copies cannot be updated.
For each release: raise the version in `eyecare.py`, `setup.py` and
`version.txt`, build `dist/Restina.dmg`, run `sh sign_release.sh`, attach
`Restina.dmg` and `Restina.dmg.sig` to a GitHub release, and only then change
restina.app/version.

## Run and build
```bash
python3 -m pip install rumps pywebview pyobjc-framework-Cocoa pyobjc-framework-Quartz py2app
python3 eyecare.py          # run from source (Python 3.13, not /usr/bin/python3)
python3 setup.py py2app     # build dist/Restina.app
```

## Known limits
- The dark screen cannot reliably cover full screen apps. The app skips it and
  sends a notification.
- The app is not code-signed, so macOS may warn testers.
