#!/usr/bin/env python3
"""
Restina: 20-20-20 menubar app for macOS
Usage: python3 eyecare.py
"""

import sys
import os
import json
import time
import fcntl
import contextlib
import re
import ctypes
import threading
import datetime
import subprocess
from pathlib import Path

# ──────────────────────────────────────────────────────────────────────────────
# Constants
# ──────────────────────────────────────────────────────────────────────────────

SCRIPT_PATH = os.path.abspath(__file__)
SETTINGS_FILE = Path.home() / '.restina_settings.json'

SOUNDS = [
    'None', 'Basso', 'Blow', 'Bottle', 'Frog', 'Funk', 'Glass', 'Hero',
    'Morse', 'Ping', 'Pop', 'Purr', 'Sosumi', 'Submarine', 'Tink',
]
DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

DEFAULT_SETTINGS = {
    'sound_start': 'Blow',
    'sound_end': 'Glass',
    'manual_override': True,        # True = on, False = off
    'pause_during_calls': True,     # delay breaks while on a video call
    'registered': False,            # True after first-launch email collection
    'device_id': None,              # UUID generated on first launch
    'breaks_today': 0,              # break count persisted across restarts
    'breaks_today_date': None,      # YYYY-MM-DD the break count belongs to
}

# The only keys the settings window may change
WINDOW_SETTINGS = ('sound_start', 'sound_end', 'manual_override',
                   'pause_during_calls')

# The sign-up address lives in signup_config.py, which is not in the public code
try:
    from signup_config import REGISTRATION_URL
except ImportError:
    REGISTRATION_URL = ''

APP_VERSION       = '0.0.1'
SUPPORT_EMAIL     = 'hello@restina.app'
VERSION_CHECK_URL = 'https://restina.app/version'
DOWNLOAD_URL      = 'https://restina.app'

BREAK_INTERVAL_SECS = 20 * 60      # 20 minutes
COUNTDOWN_SECS      = 20
OVERLAY_MAX_SECS    = COUNTDOWN_SECS + 20   # then force the dark screen closed
OVERLAY_ALPHA       = 0.92         # near-black but obviously intentional
FADE_MS             = 1000         # 1-second fade in / fade out
OVERLAY_BG          = '#111111'

# ──────────────────────────────────────────────────────────────────────────────
# Settings helpers
# ──────────────────────────────────────────────────────────────────────────────

_SETTINGS_LOCK = threading.Lock()


def load_settings():
    if SETTINGS_FILE.exists():
        try:
            with open(SETTINGS_FILE) as fh:
                data = json.load(fh)
            for k, v in DEFAULT_SETTINGS.items():
                if k not in data:
                    data[k] = v
            return data
        except Exception as e:
            print(f'load_settings error: {e}', file=sys.stderr)
    return dict(DEFAULT_SETTINGS)


def save_settings(settings):
    """Write the whole file in one step, so a reader never sees half a file.
    Call update_settings() instead, unless you already hold the lock."""
    tmp = Path(f'{SETTINGS_FILE}.{os.getpid()}.tmp')
    try:
        with open(tmp, 'w') as fh:
            json.dump(settings, fh, indent=2)
        os.replace(tmp, SETTINGS_FILE)
    except Exception as e:
        print(f'save_settings error: {e}', file=sys.stderr)


@contextlib.contextmanager
def settings_lock():
    """One writer at a time, across threads and across processes."""
    with _SETTINGS_LOCK:
        with open(f'{SETTINGS_FILE}.lock', 'w') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield


def _keep_unreadable_file():
    """Before overwriting a damaged settings file, keep a copy of it."""
    try:
        if SETTINGS_FILE.exists():
            json.loads(SETTINGS_FILE.read_text())
    except Exception:
        try:
            Path(f'{SETTINGS_FILE}.damaged').write_bytes(SETTINGS_FILE.read_bytes())
        except Exception as e:
            print(f'could not keep damaged settings: {e}', file=sys.stderr)


def update_settings(**changes):
    """Change only the named keys, on top of what is in the file right now."""
    with settings_lock():
        _keep_unreadable_file()
        settings = load_settings()
        settings.update(changes)
        save_settings(settings)
    return settings


# ──────────────────────────────────────────────────────────────────────────────
# Launch at Login helpers
# ──────────────────────────────────────────────────────────────────────────────

LAUNCH_AGENTS_DIR  = Path.home() / 'Library' / 'LaunchAgents'
LAUNCH_PLIST_PATH  = LAUNCH_AGENTS_DIR / 'com.restina.app.plist'
LAUNCH_PLIST_LABEL = 'com.restina.app'


# ──────────────────────────────────────────────────────────────────────────────
# One-time move from the old EyeCare name
# ──────────────────────────────────────────────────────────────────────────────

OLD_SETTINGS_FILE      = Path.home() / '.eyecare_settings.json'
OLD_LAUNCH_PLIST_PATH  = Path.home() / 'Library' / 'LaunchAgents' / 'com.eyecare.app.plist'


def migrate_from_eyecare():
    """Copy old settings and the old login item over to the Restina names.
    The old settings file stays in place. The old login item is renamed to
    .bak so macOS no longer starts it. Nothing is deleted or unloaded."""
    import plistlib
    try:
        if OLD_SETTINGS_FILE.exists() and not SETTINGS_FILE.exists():
            SETTINGS_FILE.write_bytes(OLD_SETTINGS_FILE.read_bytes())
        if OLD_LAUNCH_PLIST_PATH.exists():
            if not LAUNCH_PLIST_PATH.exists():
                with open(OLD_LAUNCH_PLIST_PATH, 'rb') as fh:
                    job = plistlib.load(fh)
                job['Label']             = LAUNCH_PLIST_LABEL
                # A built Restina.app must not keep starting the old EyeCare.app.
                if getattr(sys, 'frozen', None):
                    job['ProgramArguments'] = _get_launch_executable()
                job['StandardOutPath']   = '/tmp/restina.log'
                job['StandardErrorPath'] = '/tmp/restina.err'
                with open(LAUNCH_PLIST_PATH, 'wb') as fh:
                    plistlib.dump(job, fh)
            OLD_LAUNCH_PLIST_PATH.rename(
                OLD_LAUNCH_PLIST_PATH.with_name('com.eyecare.app.plist.bak'))
    except Exception as e:
        print(f'migrate_from_eyecare error: {e}', file=sys.stderr)


def _get_launch_executable():
    """
    Return the path that should be used in the LaunchAgent.
    - If we're running inside a .app bundle (e.g. /Applications/Restina.app/…)
      use the bundle's named entry point (e.g. Restina), not sys.executable
      which points to the embedded python interpreter.
    - Otherwise fall back to the current python3 + this script.
    """
    exe = os.path.abspath(sys.executable)
    if '.app/Contents/MacOS/' in exe:
        # sys.executable is the embedded python; the real launcher is the
        # app-named binary in the same MacOS directory (e.g. Restina).
        macos_dir = os.path.dirname(exe)
        app_root = exe[:exe.index('.app/Contents/MacOS/') + len('.app')]
        app_name = os.path.splitext(os.path.basename(app_root))[0]
        bundle_exe = os.path.join(macos_dir, app_name)
        if os.path.exists(bundle_exe):
            return [bundle_exe]
        return [exe]
    return [exe, SCRIPT_PATH]


def is_launch_at_login_enabled():
    return LAUNCH_PLIST_PATH.exists()


def enable_launch_at_login():
    """Write the LaunchAgent. macOS reads it at the next login.

    Do not call "launchctl load" here: RunAtLoad would start a second copy
    of the app right away."""
    import plistlib
    LAUNCH_AGENTS_DIR.mkdir(parents=True, exist_ok=True)
    job = {
        'Label':             LAUNCH_PLIST_LABEL,
        'ProgramArguments':  _get_launch_executable(),
        'RunAtLoad':         True,
        'KeepAlive':         {'Crashed': True},
        'StandardOutPath':   '/tmp/restina.log',
        'StandardErrorPath': '/tmp/restina.err',
    }
    with open(LAUNCH_PLIST_PATH, 'wb') as fh:
        plistlib.dump(job, fh)


def disable_launch_at_login():
    """Delete the LaunchAgent. No "launchctl unload": if macOS started the
    running app from this file, unloading it would quit the app."""
    LAUNCH_PLIST_PATH.unlink(missing_ok=True)


# ──────────────────────────────────────────────────────────────────────────────
# Single running copy
# ──────────────────────────────────────────────────────────────────────────────

INSTANCE_LOCK_FILE = Path.home() / '.restina.lock'
_instance_lock = None      # kept open for as long as the app runs


def acquire_single_instance():
    """Return False if another Restina menubar app is already running.
    macOS frees the lock by itself when a process exits or crashes."""
    global _instance_lock
    handle = open(INSTANCE_LOCK_FILE, 'w')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False
    _instance_lock = handle
    return True


# ──────────────────────────────────────────────────────────────────────────────
# Sound & notification
# ──────────────────────────────────────────────────────────────────────────────

def play_sound(name):
    if name and name != 'None':
        path = f'/System/Library/Sounds/{name}.aiff'
        if os.path.exists(path):
            subprocess.Popen(
                ['afplay', path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


def send_notification(title, body):
    # Escape double quotes so osascript doesn't choke
    t = title.replace('"', "'")
    b = body.replace('"', "'")
    script = f'display notification "{b}" with title "{t}"'
    subprocess.Popen(
        ['osascript', '-e', script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


# ──────────────────────────────────────────────────────────────────────────────
# Fullscreen detection
# ──────────────────────────────────────────────────────────────────────────────

def fullscreen_app_running():
    """
    Return True if any non-Restina window currently occupies the full
    bounds of any display.  Uses Quartz CGWindowListCopyWindowInfo —
    reliable, no AppleScript, no screen-recording permission needed.
    """
    try:
        import Quartz
        from AppKit import NSScreen

        # Build a set of all screen rects (as integer tuples)
        # Window bounds are measured from the top left of the main display,
        # screen frames from its bottom left, so convert before comparing
        screens = NSScreen.screens()
        primary_h = screens[0].frame().size.height
        screen_rects = set()
        for s in screens:
            f = s.frame()
            screen_rects.add((
                int(f.origin.x),
                int(primary_h - f.origin.y - f.size.height),
                int(f.size.width), int(f.size.height),
            ))

        wins = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly |
            Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGNullWindowID,
        )
        # System processes that legitimately span the full screen but are
        # not user fullscreen apps — exclude them.
        EXCLUDE = {'Dock', 'Window Server', 'Wallpaper', 'Control Center',
                   'NotificationCenter', 'SystemUIServer', 'Restina',
                   'loginwindow', 'Spotlight'}

        for win in (wins or []):
            owner = win.get('kCGWindowOwnerName', '')
            if owner in EXCLUDE:
                continue
            # Skip windows with layer != 0 (overlays, menus, etc.)
            if win.get('kCGWindowLayer', 0) != 0:
                continue
            bounds = win.get('kCGWindowBounds', {})
            wx = int(bounds.get('X', -1))
            wy = int(bounds.get('Y', -1))
            ww = int(bounds.get('Width', 0))
            wh = int(bounds.get('Height', 0))
            # Allow 2-pixel tolerance for retina rounding
            for sx, sy, sw, sh in screen_rects:
                if (abs(ww - sw) <= 2 and abs(wh - sh) <= 2 and
                        abs(wx - sx) <= 2 and abs(wy - sy) <= 2):
                    print(f'Fullscreen window detected: {owner}', flush=True)
                    return True
    except Exception as e:
        print(f'fullscreen_app_running: {e}', file=sys.stderr)
    return False


# ──────────────────────────────────────────────────────────────────────────────
# Call detection: is the microphone or a camera in use?
# ──────────────────────────────────────────────────────────────────────────────
# Asks macOS directly, so it works for any call app and needs no permission
# prompt. An app that is only open does not count.

_SYSTEM_OBJECT = 1                        # same id in CoreAudio and CoreMediaIO

# Apple's always-listening services ("Hey Siri") are not calls
_IGNORED_MIC_USERS = ('com.apple.corespeechd', 'com.apple.CoreSpeech',
                      'com.apple.assistantd')


def _code(four_chars):
    return int.from_bytes(four_chars.encode('ascii'), 'big')


class _PropertyAddress(ctypes.Structure):
    _fields_ = [('selector', ctypes.c_uint32),
                ('scope',    ctypes.c_uint32),
                ('element',  ctypes.c_uint32)]


def _address(selector):
    return _PropertyAddress(_code(selector), _code('glob'), 0)


def _framework(name):
    return ctypes.CDLL(f'/System/Library/Frameworks/{name}.framework/{name}')


def _audio_read(lib, obj, selector, buffer):
    """Fill buffer with a CoreAudio property. Returns the bytes written."""
    size = ctypes.c_uint32(ctypes.sizeof(buffer))
    status = lib.AudioObjectGetPropertyData(
        ctypes.c_uint32(obj), ctypes.byref(_address(selector)),
        ctypes.c_uint32(0), None, ctypes.byref(size), ctypes.byref(buffer))
    if status != 0:
        raise OSError(f'CoreAudio {selector} failed ({status})')
    return size.value


def _bundle_id(lib, obj):
    """The app id of an audio process, or '' when it has none."""
    try:
        ref = ctypes.c_void_p()
        _audio_read(lib, obj, 'pbid', ref)
        if not ref.value:
            return ''
        cf = _framework('CoreFoundation')
        cf.CFStringGetCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        text = ctypes.create_string_buffer(512)
        cf.CFStringGetCString(ref, text, len(text), 0x08000100)   # UTF-8
        cf.CFRelease(ref)
        return text.value.decode('utf-8', 'replace')
    except Exception:
        return ''


def mic_processes():
    """(pid, app id) of each process recording from a microphone (macOS 14+).

    Asked per process, because a headset is one device for both sound and
    microphone: playing music on it must not look like a call."""
    lib = _framework('CoreAudio')
    processes = (ctypes.c_uint32 * 512)()
    size = _audio_read(lib, _SYSTEM_OBJECT, 'prs#', processes)
    users = []
    for obj in processes[:size // ctypes.sizeof(ctypes.c_uint32)]:
        running, pid = ctypes.c_uint32(0), ctypes.c_int32(0)
        try:
            _audio_read(lib, obj, 'piri', running)
            if not running.value:
                continue
            _audio_read(lib, obj, 'ppid', pid)
        except OSError:
            continue        # the process ended while we were looking
        if pid.value == os.getpid():
            continue
        users.append((pid.value, _bundle_id(lib, obj)))
    return users


def mic_users():
    """App ids of the processes recording from a microphone."""
    return [app_id or f'process {pid}' for pid, app_id in mic_processes()]


def process_name(pid):
    """A readable name for a process, for the call check."""
    try:
        from AppKit import NSRunningApplication
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if app is not None and app.localizedName():
            return str(app.localizedName())
    except Exception:
        pass
    try:                            # helpers are not listed as running apps
        out = subprocess.run(['ps', '-p', str(pid), '-o', 'comm='],
                             capture_output=True, text=True, timeout=3).stdout
        return os.path.basename(out.strip()) or 'unknown'
    except Exception:
        return 'unknown'


def describe_mic_processes():
    """One line per process on the mic: name, app id and how it is treated."""
    lines = []
    for pid, app_id in mic_processes():
        if app_id in _IGNORED_MIC_USERS:
            kind = 'ignored'
        else:
            kind = mic_kind(app_id)
        lines.append(f'{process_name(pid)} | {app_id or "no app id"} | {kind}')
    return lines


def camera_in_use():
    lib = _framework('CoreMediaIO')

    def read(obj, selector, buffer):
        used = ctypes.c_uint32(0)
        status = lib.CMIOObjectGetPropertyData(
            ctypes.c_uint32(obj), ctypes.byref(_address(selector)),
            ctypes.c_uint32(0), None, ctypes.c_uint32(ctypes.sizeof(buffer)),
            ctypes.byref(used), ctypes.byref(buffer))
        if status != 0:
            raise OSError(f'CoreMediaIO {selector} failed ({status})')
        return used.value

    cameras = (ctypes.c_uint32 * 64)()
    size = read(_SYSTEM_OBJECT, 'dev#', cameras)
    for camera in cameras[:size // ctypes.sizeof(ctypes.c_uint32)]:
        running = ctypes.c_uint32(0)
        try:
            read(camera, 'gone', running)
        except OSError:
            continue
        if running.value:
            return True
    return False


# Only video call apps hold a break back. Dictation and other mic apps do not.
_CALL_APPS = ('us.zoom', 'teams', 'webex', 'facetime', 'avconferenced',
              'telephonyutilities', 'slackmacgap', 'discord', 'whatsapp',
              'skype')

# Start of a browser's app id, and its name for AppleScript. A browser on the
# mic counts only when it also has a call tab open. 'com.apple.webkit' is the
# Safari engine, which some other apps use too.
_BROWSERS = (('com.google.chrome',   'Google Chrome'),
             ('com.apple.safari',    'Safari'),
             ('com.apple.webkit',    'Safari'),
             ('com.microsoft.edgemac', 'Microsoft Edge'),
             ('com.brave.browser',   'Brave Browser'),
             ('company.thebrowser',  'Arc'),
             ('com.operasoftware',   'Opera'),
             ('com.vivaldi',         'Vivaldi'))

# A Meet link counts only with a meeting code, not the Meet home page
_CALL_TAB = re.compile(
    r'meet\.google\.com/([a-z]{3}-[a-z]{4}-[a-z]{3}|lookup/)'
    r'|teams\.(microsoft|live)\.com/'
    r'|zoom\.us/(wc|j)/'
    r'|\.webex\.com/(meet|wbxmjs|webappng)')


def is_call_app(app_id):
    return any(part in app_id.lower() for part in _CALL_APPS)


def browser_name(app_id):
    for start, name in _BROWSERS:
        if app_id.lower().startswith(start):
            return name
    return None


def browser_has_call_tab(name):
    """Is a video call page open in this browser? macOS asks the user once for
    permission. If that is refused, the answer is no."""
    script = (f'if application "{name}" is running then\n'
              f'  tell application "{name}" to get URL of every tab of every window\n'
              'end if')
    try:
        result = subprocess.run(['osascript', '-e', script],
                                capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            print(f'could not read {name} tabs: {result.stderr.strip()}',
                  file=sys.stderr)
            return False
        return bool(_CALL_TAB.search(result.stdout))
    except Exception as e:
        print(f'could not read {name} tabs: {e}', file=sys.stderr)
        return False


def mic_kind(app_id):
    """'call' or 'not a call' for one process that is using the mic."""
    if is_call_app(app_id):
        return 'call'
    name = browser_name(app_id)
    if name and browser_has_call_tab(name):
        return 'call'
    return 'not a call'


def active_video_call():
    """'camera' or 'call' while a due break should wait, otherwise None.
    A check that fails is logged and counts as no call."""
    try:
        if camera_in_use():
            return 'camera'
    except Exception as e:
        print(f'camera check failed: {e}', file=sys.stderr)
    try:
        users = [u for u in mic_users() if u not in _IGNORED_MIC_USERS]
    except Exception as e:
        print(f'microphone check failed: {e}', file=sys.stderr)
        return None
    return 'call' if any(mic_kind(u) == 'call' for u in users) else None


QUIET_SECS = 8        # a call must be over this long before a waiting break


class BreakGate:
    """Decides whether a break may start now.

    The countdown is never paused or reset by a call. Only a break that is
    already due waits."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.waiting     = None     # 'camera' or 'call' while a break waits
        self._held       = False
        self._free_since = None

    def due(self, now, next_break, usage_now):
        if now < next_break:
            self.reset()
            return False
        return self.allows(now, usage_now())

    def allows(self, now, usage):
        if usage is None:
            if not self._held:
                return True
            if self._free_since is None:
                self._free_since = now
            return now - self._free_since >= QUIET_SECS
        self._held       = True
        self._free_since = None
        self.waiting     = usage
        return False


# ──────────────────────────────────────────────────────────────────────────────
def should_timer_run(settings, now=None):
    """Return True if the break timer should currently be active."""
    override = settings.get('manual_override')
    # False = explicitly off; True or None = on
    return override is not False


# ──────────────────────────────────────────────────────────────────────────────
# Multi-monitor screen geometry
# ──────────────────────────────────────────────────────────────────────────────

def get_screen_geometries():
    """
    Returns [[x, y, w, h], ...] for every connected display.
    Uses AppKit for multi-monitor; falls back to tkinter (primary only).
    Coordinates use top-left origin (matching tkinter's geometry strings).
    """
    try:
        from AppKit import NSScreen
        main_h = NSScreen.mainScreen().frame().size.height
        result = []
        for s in NSScreen.screens():
            f = s.frame()
            x = int(f.origin.x)
            # AppKit origin is bottom-left; flip to top-left for tkinter
            y = int(main_h - f.origin.y - f.size.height)
            w = int(f.size.width)
            h = int(f.size.height)
            result.append([x, y, w, h])
        return result
    except Exception:
        pass

    try:
        import tkinter as tk
        r = tk.Tk()
        r.withdraw()
        w = r.winfo_screenwidth()
        h = r.winfo_screenheight()
        r.destroy()
        return [[0, 0, w, h]]
    except Exception:
        return [[0, 0, 1440, 900]]


# ──────────────────────────────────────────────────────────────────────────────
# OVERLAY MODE  (run as subprocess: python3 eyecare.py overlay '<screens_json>')
# ──────────────────────────────────────────────────────────────────────────────

def run_overlay_mode(screens_json):
    """
    Pure PyObjC/AppKit overlay — no tkinter.

    Why: tkinter creates NSWindows with default collection behaviours that
    macOS Spaces can override.  By building the window directly in AppKit we
    set NSWindowCollectionBehaviorCanJoinAllSpaces BEFORE the window is ever
    shown, which is the only reliable way to appear on top of fullscreen apps
    and videos on macOS 13+.
    """
    import objc
    from AppKit import (
        NSApplication, NSApplicationActivationPolicyAccessory,
        NSWindow, NSBackingStoreBuffered,
        NSColor, NSScreen, NSTextField, NSFont, NSButton, NSObject, NSTimer,
        NSTextAlignmentCenter, NSAttributedString,
        NSFontAttributeName, NSForegroundColorAttributeName,
    )
    from Foundation import NSMakeRect, NSMutableDictionary
    from PyObjCTools import AppHelper

    cfg   = load_settings()
    STEPS = 25                              # fade animation steps
    DT    = FADE_MS / 1000.0 / STEPS       # seconds per step

    # All shared mutable state lives here so Ctrl methods can mutate it
    S = dict(
        cancelled = False,
        remaining = COUNTDOWN_SECS,
        step      = 0,
        wins      = [],     # NSWindow list
        clabels   = [],     # NSTextField countdown labels (primary screen only)
        timers    = [],
    )

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

    class Ctrl(NSObject):

        # ── App launched — build one window per display ───────────────────────

        def applicationDidFinishLaunching_(self, _notif):
            for screen in NSScreen.screens():
                f = screen.frame()
                x = f.origin.x
                y = f.origin.y
                w = f.size.width
                h = f.size.height

                win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                    NSMakeRect(x, y, w, h),
                    0,                      # NSWindowStyleMaskBorderless
                    NSBackingStoreBuffered,
                    False,
                )
                win.setBackgroundColor_(
                    NSColor.colorWithCalibratedRed_green_blue_alpha_(
                        0.067, 0.067, 0.067, 1.0)   # #111111
                )
                win.setAlphaValue_(0.0)
                win.setOpaque_(False)
                win.setHasShadow_(False)

                # ── MUST be set before orderFrontRegardless ───────────────────
                # CanJoinAllSpaces (1)      → window lives on every Space
                # FullScreenAuxiliary (512) → window appears alongside
                #                            full-screen app spaces
                win.setCollectionBehavior_(1 | 512)
                win.setLevel_(1000)         # NSScreenSaverWindowLevel

                if screen == NSScreen.mainScreen():
                    self._build_ui(win.contentView(), w, h)

                win.orderFrontRegardless()
                S['wins'].append(win)

            # Begin fade-in
            self._start_timer(DT, self.fadeInTick_, repeats=True)

        # ── UI elements on the primary screen ────────────────────────────────

        def _build_ui(self, view, w, h):
            # Large countdown number
            cf = NSTextField.alloc().initWithFrame_(
                NSMakeRect(w / 2 - 160, h * 0.38, 320, 200)
            )
            cf.setStringValue_(str(COUNTDOWN_SECS))
            cf.setFont_(NSFont.boldSystemFontOfSize_(140))
            cf.setTextColor_(NSColor.whiteColor())
            cf.setBackgroundColor_(NSColor.clearColor())
            cf.setBordered_(False)
            cf.setEditable_(False)
            cf.setAlignment_(NSTextAlignmentCenter)
            view.addSubview_(cf)
            S['clabels'].append(cf)

            # Instruction text
            tf = NSTextField.alloc().initWithFrame_(
                NSMakeRect(w / 2 - 340, h * 0.28, 680, 54)
            )
            tf.setStringValue_('Look 20 feet away and relax your eyes')
            tf.setFont_(NSFont.systemFontOfSize_(26))
            tf.setTextColor_(
                NSColor.colorWithCalibratedRed_green_blue_alpha_(0.8, 0.8, 0.8, 1.0))
            tf.setBackgroundColor_(NSColor.clearColor())
            tf.setBordered_(False)
            tf.setEditable_(False)
            tf.setAlignment_(NSTextAlignmentCenter)
            view.addSubview_(tf)

            # Cancel button — top-right, styled with attributed title
            btn = NSButton.alloc().initWithFrame_(
                NSMakeRect(w - 62, h - 56, 44, 44)
            )
            # Use NSAttributedString to get a grey coloured ✕
            attrs = NSMutableDictionary.dictionary()
            attrs[NSFontAttributeName] = NSFont.systemFontOfSize_(22)
            attrs[NSForegroundColorAttributeName] = \
                NSColor.colorWithCalibratedRed_green_blue_alpha_(0.6, 0.6, 0.6, 1.0)
            btn.setAttributedTitle_(
                NSAttributedString.alloc().initWithString_attributes_('✕', attrs)
            )
            btn.setBordered_(False)
            btn.setWantsLayer_(True)
            btn.setTarget_(self)
            btn.setAction_(objc.selector(
                self.onCancel_,
                selector=b'onCancel:',
                signature=b'v@:@',
            ))
            view.addSubview_(btn)

        # ── Cancel ────────────────────────────────────────────────────────────

        def onCancel_(self, _sender):
            if not S['cancelled']:
                S['cancelled'] = True
                self._kill_timers()
                S['step'] = 0
                self._start_timer(DT, self.fadeOutTick_, repeats=True)

        # ── Fade in ───────────────────────────────────────────────────────────

        def fadeInTick_(self, timer):
            S['step'] += 1
            a = min(OVERLAY_ALPHA * S['step'] / STEPS, OVERLAY_ALPHA)
            for win in S['wins']:
                win.setAlphaValue_(a)
            if S['step'] >= STEPS:
                self._kill_timers()
                S['step'] = 0
                # Brief pause, then start countdown
                self._start_timer(0.3, self.beginCountdown_, repeats=False)

        def beginCountdown_(self, _timer):
            self._start_timer(1.0, self.countdownTick_, repeats=True)

        # ── Countdown ─────────────────────────────────────────────────────────

        def countdownTick_(self, timer):
            if S['cancelled']:
                timer.invalidate()
                return
            S['remaining'] -= 1           # the label already shows the start number
            for lbl in S['clabels']:
                lbl.setStringValue_(str(max(S['remaining'], 0)))
            if S['remaining'] <= 0:
                self._kill_timers()
                play_sound(cfg.get('sound_end', 'Glass'))
                S['step'] = 0
                self._start_timer(DT, self.fadeOutTick_, repeats=True)

        # ── Fade out ──────────────────────────────────────────────────────────

        def fadeOutTick_(self, timer):
            S['step'] += 1
            a = max(OVERLAY_ALPHA * (1.0 - S['step'] / STEPS), 0.0)
            for win in S['wins']:
                win.setAlphaValue_(a)
            if S['step'] >= STEPS:
                self._kill_timers()
                if S['cancelled']:
                    os._exit(1)
                AppHelper.stopEventLoop()

        # ── Helpers ───────────────────────────────────────────────────────────

        def _start_timer(self, interval, method, repeats):
            t = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                interval, self, method, None, repeats,
            )
            S['timers'].append(t)

        def _kill_timers(self):
            for t in list(S['timers']):
                try:
                    t.invalidate()
                except Exception:
                    pass
            S['timers'].clear()

    ctrl = Ctrl.alloc().init()
    app.setDelegate_(ctrl)
    AppHelper.runEventLoop()

    sys.exit(1 if S['cancelled'] else 0)


def resource_path(name):
    """A file that ships with the app.
    py2app bundle: Contents/Resources/  |  dev: same dir as eyecare.py"""
    if getattr(sys, 'frozen', False):
        folder = os.path.join(
            os.path.dirname(os.path.dirname(sys.executable)), 'Resources'
        )
    else:
        folder = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(folder, name)


def menubar_icon_name(breaks_on):
    """Open eye while breaks are coming, closed eye while off or paused."""
    return 'menubar_on.png' if breaks_on else 'menubar_off.png'


# ──────────────────────────────────────────────────────────────────────────────
# SETTINGS AND ABOUT WINDOWS  (subprocesses: python3 eyecare.py settings|about)
# ──────────────────────────────────────────────────────────────────────────────

def local_server(handler):
    """A web server only this Mac can reach, for the app's own windows.
    HTTPServer looks up the computer's name when it starts, which makes macOS
    ask to find devices on the local network. This one skips that lookup."""
    import http.server
    import socketserver

    class LocalServer(http.server.HTTPServer):
        def server_bind(self):
            socketserver.TCPServer.server_bind(self)
            self.server_name = 'localhost'
            self.server_port = self.server_address[1]

    return LocalServer(('127.0.0.1', 0), handler)


def run_window_mode(page='settings.html', title='Restina Settings',
                    width=620, height=630):
    """
    Settings or About window — pywebview loads a URL served by a local HTTP server.

    Why HTTP instead of pywebview's js_api bridge?
    The bridge dispatches API calls on macOS's AppKit main thread, which blocks
    WKWebView's event loop → spinning beach ball on every click.  A background
    HTTPServer + fetch() is fully async and has none of that problem.
    """
    import webview
    import http.server
    import json as _json

    html_path = resource_path(page)

    _win = [None]   # filled in after webview.create_window()

    # ── HTTP request handler ──────────────────────────────────────────────────

    class Handler(http.server.BaseHTTPRequestHandler):

        def log_message(self, *_):
            pass    # silence request logs

        # ── helpers ──────────────────────────────────────────────────────────

        def _ok(self, data=None):
            body = _json.dumps(data or {'ok': True}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get('Content-Length', 0))
            return _json.loads(self.rfile.read(n)) if n else {}

        def _serve_html(self):
            with open(html_path, 'rb') as f:
                data = f.read()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        # ── routing ───────────────────────────────────────────────────────────

        def do_GET(self):
            if self.path in ('/', '/index.html'):
                self._serve_html()
            elif self.path == '/api/settings':
                self._ok(load_settings())
            elif self.path == '/api/lal':
                self._ok({'enabled': is_launch_at_login_enabled()})
            elif self.path == '/api/about':
                self._ok({'version': APP_VERSION, 'email': SUPPORT_EMAIL})
            else:
                self.send_response(404); self.end_headers()

        def do_POST(self):
            d = self._body()

            if self.path == '/api/settings':
                # The window sends only the key the user changed
                update_settings(**{k: v for k, v in d.items()
                                   if k in WINDOW_SETTINGS})
                self._ok()

            elif self.path == '/api/sound':
                play_sound(d.get('name', ''))
                self._ok()

            elif self.path == '/api/lal':
                if d.get('enabled'):
                    enable_launch_at_login()
                else:
                    disable_launch_at_login()
                self._ok()

            elif self.path == '/api/email':
                subprocess.Popen(['open', f'mailto:{SUPPORT_EMAIL}'])
                self._ok()

            elif self.path == '/api/quit':
                self._ok()
                # Destroy the webview window (must not block the HTTP response)
                threading.Thread(
                    target=lambda: _win[0].destroy() if _win[0] else None,
                    daemon=True,
                ).start()

            else:
                self.send_response(404); self.end_headers()

    # ── Start the HTTP server on an ephemeral port ────────────────────────────
    server = local_server(Handler)
    port   = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    # ── Open webview window ───────────────────────────────────────────────────
    _win[0] = webview.create_window(
        title,
        url=f'http://127.0.0.1:{port}/',
        width=width,
        height=height,
        resizable=False,
        min_size=(width, height),
    )
    webview.start()
    server.shutdown()


# ──────────────────────────────────────────────────────────────────────────────
# MAIN MENUBAR APP
# ──────────────────────────────────────────────────────────────────────────────

def _ensure_status_item_visible():
    """
    macOS 26 hides new menubar items by default. Allow only Restina's own
    item, so other apps' menubar settings are left alone.
    """
    print('[startup] _ensure_status_item_visible: start', flush=True)
    try:
        subprocess.run(
            ['defaults', 'write', 'com.apple.controlcenter',
             'NSStatusItem Visible Restina', '-bool', 'YES'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )
    except Exception as e:
        print(f'_ensure_status_item_visible error: {e}', file=sys.stderr)
    print('[startup] _ensure_status_item_visible: done', flush=True)


def _get_or_create_device_id():
    """Return the device UUID from settings, creating one if it doesn't exist yet."""
    import uuid as _uuid
    device_id = load_settings().get('device_id')
    if not device_id:
        device_id = str(_uuid.uuid4())
        update_settings(device_id=device_id)
    return device_id


def _google_post(data: dict) -> dict:
    """POST JSON to the Google Apps Script.

    Google Apps Script web apps work in two steps:
      1. POST to script.google.com  → triggers doPost, returns 302
      2. GET the redirect URL        → returns the JSON response
    """
    import http.client as _hc
    import urllib.parse as _up
    import json as _json
    import ssl

    if not REGISTRATION_URL:
        raise RuntimeError('no sign-up address: add signup_config.py')

    payload = _json.dumps(data).encode()
    # Use macOS system CA bundle (works in both dev and bundled .app)
    ctx = ssl.create_default_context(cafile='/etc/ssl/cert.pem')

    # Step 1: POST — triggers the Apps Script doPost handler
    p1   = _up.urlparse(REGISTRATION_URL)
    conn = _hc.HTTPSConnection(p1.netloc, context=ctx, timeout=15)
    conn.request('POST', p1.path, body=payload,
                 headers={'Content-Type': 'application/json'})
    resp = conn.getresponse()
    redirect_url = resp.getheader('Location')
    resp.read()   # drain response body

    if not redirect_url:
        # No redirect — response is inline (shouldn't happen with Apps Script)
        return _json.loads(resp.read())

    # Step 2: GET the redirect URL — retrieves the JSON response
    p2   = _up.urlparse(redirect_url)
    path = p2.path + ('?' + p2.query if p2.query else '')
    conn2 = _hc.HTTPSConnection(p2.netloc, context=ctx, timeout=15)
    conn2.request('GET', path)
    resp2 = conn2.getresponse()
    return _json.loads(resp2.read())


def send_daily_ping(device_id, breaks_today, timer_active):
    """POST one day's usage to Google Sheets. Runs in a background thread.
    A failed send is not retried."""
    import platform
    try:
        _google_post({
            'type':         'ping',
            'device_id':    device_id,
            'macos':        platform.mac_ver()[0],
            'version':      APP_VERSION,
            'breaks_today': breaks_today,
            'timer_active': timer_active,
        })
    except Exception as e:
        print(f'daily ping error: {e}', file=sys.stderr)


def roll_over_day(today):
    """Start a new day's counts if the stored counts are from an earlier day.

    Returns (device_id, breaks, timer_active) for the finished day when it
    should be reported, otherwise None. The counts are cleared in the same
    locked step, so a day is reported at most once."""
    with settings_lock():
        s = load_settings()
        if s.get('breaks_today_date') == today:
            return None
        report = None
        # 'timer_active_today' marks a day recorded in full by this version
        if (s.get('consent') and s.get('device_id')
                and 'timer_active_today' in s):
            report = (s['device_id'], s.get('breaks_today', 0),
                      s['timer_active_today'])
        s['breaks_today']       = 0
        s['breaks_today_date']  = today
        s['timer_active_today'] = False
        _keep_unreadable_file()
        save_settings(s)
    return report


def start_day_if_new():
    """Roll the counts over if needed, and report the finished day."""
    report = roll_over_day(datetime.date.today().isoformat())
    if report:
        threading.Thread(target=send_daily_ping, args=report,
                         daemon=True).start()


def record_break():
    """Count one completed break."""
    start_day_if_new()
    with settings_lock():
        s = load_settings()
        s['breaks_today'] = s.get('breaks_today', 0) + 1
        save_settings(s)


def show_registration():
    """Show a one-time welcome/email-collection window on first launch."""
    import webview
    import http.server
    import json as _json
    import platform

    device_id = _get_or_create_device_id()
    _win      = [None]

    REG_HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Welcome to Restina</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  html,body{height:100%;overflow:hidden;}
  body{
    font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
    background:linear-gradient(135deg,#f3eeff 0%,#ffffff 100%);
    height:100%;display:flex;align-items:center;justify-content:center;
    padding:16px;
  }
  .card{
    background:#fff;border-radius:24px;
    box-shadow:0 8px 40px rgba(124,58,237,.13);
    padding:28px 32px 24px;width:100%;max-width:420px;
  }
  h1{font-size:21px;font-weight:700;color:#1e1b4b;text-align:center;margin-bottom:6px;}
  .sub{font-size:13px;color:#6b7280;text-align:center;line-height:1.5;margin-bottom:20px;}
  label.field-label{display:block;font-size:11px;font-weight:600;color:#4b5563;
        letter-spacing:.05em;text-transform:uppercase;margin-bottom:5px;}
  input[type=text],input[type=email]{
    width:100%;padding:10px 13px;border:1.5px solid #e5e7eb;border-radius:12px;
    font-size:14px;color:#111;outline:none;transition:border-color .2s;
    margin-bottom:12px;background:#f9fafb;
  }
  input[type=text]:focus,input[type=email]:focus{border-color:#7c3aed;background:#fff;}
  input[type=email].err{border-color:#ef4444;}
  .consent-row{
    display:flex;align-items:flex-start;gap:10px;
    background:#f5f0ff;border-radius:12px;padding:12px;
    margin-bottom:16px;cursor:pointer;
  }
  .consent-row input[type=checkbox]{
    width:17px;height:17px;min-width:17px;margin-top:2px;
    accent-color:#7c3aed;cursor:pointer;
  }
  .consent-text{font-size:12px;color:#374151;line-height:1.5;}
  .consent-text a{color:#7c3aed;text-decoration:none;}
  .btn{
    width:100%;padding:12px;border:none;border-radius:14px;cursor:pointer;
    font-size:15px;font-weight:600;transition:opacity .15s;
  }
  .btn-primary{background:#7c3aed;color:#fff;}
  .btn-primary:hover:not(:disabled){opacity:.9;}
  .btn-primary:disabled{opacity:.4;cursor:default;}
  .errmsg{font-size:13px;color:#ef4444;margin-bottom:10px;display:none;}
  .spinner{display:none;text-align:center;font-size:13px;color:#7c3aed;margin-bottom:6px;}
</style>
</head>
<body>
<div class="card">
  <h1>👁 Welcome to Restina</h1>
  <p class="sub">Protect your eyes with the 20-20-20 rule.<br>
     You're part of our beta. Thank you! 🎉<br>
     Enter your email to get started.</p>

  <label class="field-label" for="inp-name">Name (optional)</label>
  <input type="text" id="inp-name" placeholder="Your name">

  <label class="field-label" for="inp-email">Email address</label>
  <input type="email" id="inp-email" placeholder="you@example.com">

  <div class="consent-row" onclick="toggleConsent()">
    <input type="checkbox" id="chk-consent" onchange="onConsent()" onclick="event.stopPropagation()">
    <span class="consent-text">
      I agree to receive product updates, tips, and occasional marketing emails
      as part of the Restina beta. I also consent to the app sending usage data
      (breaks taken per day, app and macOS version), linked to my email,
      to help improve Restina.
      You can opt out at any time by emailing
      <a href="mailto:hello@restina.app">hello@restina.app</a>.
    </span>
  </div>

  <div class="errmsg" id="errmsg"></div>
  <div class="spinner" id="spin">Saving…</div>

  <button class="btn btn-primary" id="btn" onclick="submit()" disabled>Get Started →</button>
</div>
<script>
  function toggleConsent(){
    var c=document.getElementById('chk-consent');
    c.checked=!c.checked;onConsent();
  }
  function onConsent(){
    document.getElementById('btn').disabled=!document.getElementById('chk-consent').checked;
  }
  function showErr(msg){
    var e=document.getElementById('errmsg');
    e.textContent=msg;e.style.display='block';
  }
  function submit(){
    var email=document.getElementById('inp-email').value.trim();
    var name =document.getElementById('inp-name').value.trim();
    if(!email||!/^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$/.test(email)){
      document.getElementById('inp-email').classList.add('err');
      showErr('Please enter a valid email address.');
      return;
    }
    document.getElementById('inp-email').classList.remove('err');
    document.getElementById('errmsg').style.display='none';
    document.getElementById('btn').disabled=true;
    document.getElementById('spin').style.display='block';
    fetch('/api/register',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({email:email,name:name,consent:true})
    })
    .then(r=>r.json())
    .then(d=>{
      if(d.ok) fetch('/api/done',{method:'POST'});
      else{
        showErr('Something went wrong. Please try again.');
        document.getElementById('btn').disabled=false;
      }
      document.getElementById('spin').style.display='none';
    })
    .catch(()=>{
      showErr('Network error. Please try again.');
      document.getElementById('btn').disabled=false;
      document.getElementById('spin').style.display='none';
    });
  }
  document.getElementById('inp-email').addEventListener('keydown',function(e){
    if(e.key==='Enter') submit();
  });
</script>
</body>
</html>"""

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_): pass

        def _ok(self, data=None):
            body = _json.dumps(data or {'ok': True}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get('Content-Length', 0))
            return _json.loads(self.rfile.read(n)) if n else {}

        def do_GET(self):
            if self.path in ('/', '/index.html'):
                data = REG_HTML.encode()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_response(404); self.end_headers()

        def do_POST(self):
            if self.path == '/api/register':
                d       = self._body()
                email   = d.get('email',   '').strip()
                name    = d.get('name',    '').strip()
                consent = d.get('consent', False)
                macos   = platform.mac_ver()[0]
                version = APP_VERSION
                ok = False
                try:
                    result = _google_post({
                        'type':      'register',
                        'email':     email,
                        'name':      name,
                        'macos':     macos,
                        'version':   version,
                        'device_id': device_id,
                        'consent':   consent,
                    })
                    ok = result.get('ok', False)
                except Exception as e:
                    print(f'registration POST error: {e}', file=sys.stderr)
                if ok:
                    update_settings(registered=True, consent=consent)
                self._ok({'ok': ok})

            elif self.path == '/api/done':
                self._ok()
                threading.Thread(
                    target=lambda: _win[0].destroy() if _win[0] else None,
                    daemon=True
                ).start()
            else:
                self.send_response(404); self.end_headers()

    server = local_server(Handler)
    port   = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    _win[0] = webview.create_window(
        'Welcome to Restina',
        url=f'http://127.0.0.1:{port}/',
        width=480, height=580,
        resizable=False,
        min_size=(400, 540),
    )
    webview.start()
    server.shutdown()


def _parse_version(v):
    """Turn '1.2.3' or 'v1.2.3' into (1, 2, 3) for comparison."""
    return tuple(int(x) for x in v.lstrip('v').split('.'))



def check_for_updates(silent=True, app=None):
    """Fetch restina.app/version.txt and compare to APP_VERSION.

    silent=True  → show nothing if up to date; only adds menu item if newer
    silent=False → always show a result dialog (manual "Check for Updates" click)
    app          → RestinaApp instance; used to show/hide the update menu item
    """
    import http.client as _hc
    import ssl

    try:
        import re as _re
        ctx  = ssl.create_default_context(cafile='/etc/ssl/cert.pem')
        conn = _hc.HTTPSConnection('restina.app', context=ctx, timeout=10)
        conn.request('GET', '/version',
                     headers={'User-Agent': f'Restina/{APP_VERSION}'})
        resp = conn.getresponse()
        if resp.status != 200:
            raise ValueError(f'bad response {resp.status}')
        raw = resp.read().decode('utf-8', errors='ignore')
        # Look for the version number inside any <p> tag first (most reliable)
        latest = None
        for m in _re.finditer(r'<p[^>]*>(.*?)</p>', raw, _re.DOTALL):
            txt = _re.sub(r'<[^>]+>', '', m.group(1)).strip()
            if _re.match(r'^\d+\.\d+', txt):
                latest = txt
                break
        # Fallback: scan all text nodes for anything that looks like a version
        if not latest:
            plain = _re.sub(r'<[^>]+>', ' ', raw)
            for token in _re.split(r'\s+', plain):
                if _re.match(r'^\d+\.\d+\.\d+$', token):
                    latest = token
                    break
        if not latest:
            raise ValueError('version number not found on page')
        _log(f'check_for_updates: found latest={latest!r}')
        is_newer = _parse_version(latest) > _parse_version(APP_VERSION)
    except Exception as e:
        print(f'update check error: {e}', file=sys.stderr)
        if not silent:
            send_notification('Check for Updates',
                              'Could not reach update server. Try again later.')
        return

    if app:
        # Menu changes must happen on the main thread
        from PyObjCTools import AppHelper
        AppHelper.callAfter(app._show_update_item if is_newer
                            else app._hide_update_item)

    if is_newer:
        if not silent:
            send_notification('Update Available',
                              f'Version {latest} is available. Click the menu to download.')
    else:
        if not silent:
            send_notification('Restina is up to date',
                              f'You\'re running the latest version ({APP_VERSION}).')


def _log(msg):
    """Timestamped startup log — always flushed so we can see where hangs occur."""
    ts = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
    print(f'[{ts}] {msg}', flush=True)


def run_main_app():
    _log('run_main_app: start')
    import rumps
    _log('run_main_app: rumps imported')

    if not acquire_single_instance():
        _log('run_main_app: Restina is already running, exiting')
        return

    # Move old EyeCare settings and login item before anything reads them.
    migrate_from_eyecare()

    # Show registration window on first launch (blocks until closed).
    _log('run_main_app: checking registration')
    # A copy built from the public code has no sign-up address, so skip sign-up
    if REGISTRATION_URL and not load_settings().get('registered'):
        _log('run_main_app: showing registration window')
        # Its own process, so it cannot interfere with the menubar's run loop
        subprocess.run([sys.executable, SCRIPT_PATH, 'register'])
        _log('run_main_app: registration window closed')

    _log('run_main_app: calling _ensure_status_item_visible')
    _ensure_status_item_visible()
    _log('run_main_app: _ensure_status_item_visible done')

    import objc
    from AppKit import (NSView, NSTextField, NSFont, NSColor, NSBezierPath,
                        NSViewWidthSizable, NSViewMinXMargin)
    from Foundation import NSMakeRect, NSPointInRect

    class ToggleView(NSView):
        """An on/off switch that draws itself: green on, gray off.

        macOS draws its own NSSwitch gray inside a menu even when it is on,
        which reads as off."""

        def initWithFrame_(self, frame):
            self = objc.super(ToggleView, self).initWithFrame_(frame)
            if self is not None:
                self._on = 0
                self.on_change = None
            return self

        def state(self):
            return self._on

        def setState_(self, value):
            if value != self._on:
                self._on = value
                self.setNeedsDisplay_(True)

        def drawRect_(self, _rect):
            size = self.bounds().size
            w, h = size.width, size.height
            color = (NSColor.systemGreenColor() if self._on
                     else NSColor.systemGrayColor())
            color.setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                NSMakeRect(0, 0, w, h), h / 2, h / 2).fill()
            knob = h - 4
            x = w - knob - 2 if self._on else 2
            NSColor.whiteColor().setFill()
            NSBezierPath.bezierPathWithOvalInRect_(
                NSMakeRect(x, 2, knob, knob)).fill()

        def acceptsFirstMouse_(self, _event):
            return True

        def mouseUp_(self, event):
            point = self.convertPoint_fromView_(event.locationInWindow(), None)
            if NSPointInRect(point, self.bounds()) and self.on_change:
                self.on_change(not self._on)

    class RestinaApp(rumps.App):

        def __init__(self):
            _log('RestinaApp.__init__: start')
            # template=True: macOS colors the icon to suit a light or dark bar.
            # If the icon files are missing, the app name shows instead.
            self._icon_name = 'menubar_on.png'
            icon = resource_path(self._icon_name)
            super().__init__('Restina', icon=icon if os.path.exists(icon) else None,
                             template=True, quit_button=None)
            _log('RestinaApp.__init__: super().__init__ done')

            self._settings         = load_settings()
            self._overlay_proc     = None
            self._paused_until     = 0.0
            self._in_break         = False
            self._break_lock       = threading.Lock()
            self._next_break       = time.time() + BREAK_INTERVAL_SECS
            self._gate             = BreakGate()
            self._timer_active     = should_timer_run(self._settings)
            _log('RestinaApp.__init__: instance vars set')

            self._mi_status        = rumps.MenuItem('Status',                              callback=lambda _: None)
            self._mi_pause         = rumps.MenuItem('Pause for 1 Hour',                  callback=self._on_pause)
            self._mi_override      = rumps.MenuItem('Turn Off',                          callback=self._on_override)
            self._mi_settings      = rumps.MenuItem('Settings…',                         callback=self._on_settings)
            self._mi_about         = rumps.MenuItem('About Restina',                     callback=self._on_about)
            self._mi_updates       = rumps.MenuItem('Check for Updates…',                callback=self._on_check_updates)
            self._mi_update_avail  = rumps.MenuItem('⬆ Update Available, Download Now', callback=self._on_download)
            self._mi_quit          = rumps.MenuItem('Quit',                              callback=self._on_quit)
            self._update_avail_shown = False
            self._add_switch()
            _log('RestinaApp.__init__: menu items created')

            self.menu = [
                self._mi_status,
                None,
                self._mi_pause,
                None,
                self._mi_override,
                None,
                self._mi_settings,
                self._mi_about,
                self._mi_updates,
                None,
                self._mi_quit,
            ]
            _log('RestinaApp.__init__: menu assigned')

            self._refresh_menu()
            _log('RestinaApp.__init__: _refresh_menu done')

            threading.Thread(target=self._timer_loop, daemon=True).start()
            _log('RestinaApp.__init__: timer thread started')

            threading.Thread(target=check_for_updates,
                             kwargs={'silent': True, 'app': self},
                             daemon=True).start()
            _log('RestinaApp.__init__: update check thread started')

            self._tick = rumps.Timer(self._refresh_menu, 1)
            self._tick.start()
            _log('RestinaApp.__init__: tick timer started')

            self._last_tick_time = time.time()

            self._vis_timer = rumps.Timer(self._force_visible, 0.4)
            self._vis_timer.start()
            _log('RestinaApp.__init__: complete — entering run loop')

        def _force_visible(self, _=None):
            self._vis_timer.stop()
            try:
                si = self._nsapp.nsstatusitem   # rumps stores it here
                # Give a stable autosave name so macOS remembers we want it shown
                si.setAutosaveName_('Restina')
                si.setVisible_(True)
                print('Restina status item forced visible', flush=True)
            except Exception as e:
                print(f'_force_visible error: {e}', file=sys.stderr)

        def _add_switch(self):
            """Show an on/off switch in place of the Turn On / Turn Off text.
            If it cannot be built, the text item stays."""
            self._switch = None
            try:
                view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 220, 30))
                view.setAutoresizingMask_(NSViewWidthSizable)

                label = NSTextField.labelWithString_('Eye breaks')
                label.setFont_(NSFont.menuFontOfSize_(0))
                label.setFrame_(NSMakeRect(14, 6, 130, 18))
                view.addSubview_(label)

                switch = ToggleView.alloc().initWithFrame_(
                    NSMakeRect(168, 5, 38, 20))
                switch.setAutoresizingMask_(NSViewMinXMargin)   # stay right
                switch.on_change = self._set_enabled
                view.addSubview_(switch)

                self._mi_override._menuitem.setView_(view)
                self._switch = switch
            except Exception as e:
                print(f'_add_switch error: {e}', file=sys.stderr)

        # ── Menu helpers ───────────────────────────────────────────────────────

        def _refresh_menu(self, _=None):
            # No file I/O here — purely reads in-memory state so the
            # AppKit main thread never blocks when the menu is open.
            t = time.time()

            def fmt_countdown(secs):
                s = max(0, int(secs))
                return f'{s // 60}m {s % 60:02d}s'

            if self._in_break:
                status = '👁  Break in progress…'
            elif t < self._paused_until:
                status = f'⏸  Paused, {fmt_countdown(self._paused_until - t)} remaining'
            elif self._timer_active and self._gate.waiting == 'camera':
                status = '📹  Break waiting until your camera is off'
            elif self._timer_active and self._gate.waiting:
                status = '📹  Break waiting until your call ends'
            elif self._timer_active:
                status = f'🟢  On, next break in {fmt_countdown(self._next_break - t)}'
            else:
                status = '⚫  Off'

            self._mi_status.title   = status
            self._show_icon(self._timer_active and t >= self._paused_until)
            self._mi_pause.title    = 'Resume' if t < self._paused_until else 'Pause for 1 Hour'
            if self._switch is not None:
                self._switch.setState_(1 if self._timer_active else 0)
            else:
                self._mi_override.title = (
                    'Turn Off' if self._timer_active else 'Turn On')

        def _show_icon(self, breaks_on):
            name = menubar_icon_name(breaks_on)
            if name == self._icon_name or self.icon is None:
                return
            try:
                self.icon = resource_path(name)
                self._icon_name = name
            except Exception as e:
                print(f'_show_icon error: {e}', file=sys.stderr)

        # ── Callbacks ─────────────────────────────────────────────────────────

        def _on_pause(self, _=None):
            if time.time() < self._paused_until:
                # Already paused — cancel the pause and resume immediately
                self._paused_until = 0.0
                self._next_break   = time.time() + BREAK_INTERVAL_SECS
            else:
                # Not paused — pause for 1 hour
                self._paused_until = time.time() + 3600
                self._next_break   = self._paused_until + BREAK_INTERVAL_SECS
            self._refresh_menu()

        def _on_override(self, _=None):
            # Only used by the text item, when there is no switch
            self._set_enabled(not should_timer_run(load_settings()))

        def _set_enabled(self, enabled):
            self._settings     = update_settings(manual_override=enabled)
            # Set the state now, without waiting for the background check
            self._timer_active = enabled
            self._next_break   = time.time() + BREAK_INTERVAL_SECS
            self._refresh_menu()

        def _on_settings(self, _=None):
            subprocess.Popen([sys.executable, SCRIPT_PATH, 'settings'])

        def _on_about(self, _=None):
            subprocess.Popen([sys.executable, SCRIPT_PATH, 'about'])

        def _on_check_updates(self, _=None):
            threading.Thread(
                target=check_for_updates, kwargs={'silent': False, 'app': self}, daemon=True
            ).start()

        def _on_download(self, _=None):
            subprocess.Popen(['open', DOWNLOAD_URL])

        def _show_update_item(self):
            if not self._update_avail_shown:
                try:
                    self.menu.insert_after('Check for Updates…', self._mi_update_avail)
                    self._update_avail_shown = True
                except Exception as e:
                    print(f'_show_update_item error: {e}', file=sys.stderr)

        def _hide_update_item(self):
            if self._update_avail_shown:
                try:
                    del self.menu['⬆ Update Available, Download Now']
                    self._update_avail_shown = False
                except Exception as e:
                    print(f'_hide_update_item error: {e}', file=sys.stderr)

        def _on_quit(self, _=None):
            if self._overlay_proc and self._overlay_proc.poll() is None:
                self._overlay_proc.terminate()
            rumps.quit_application()

        # ── Background timer loop ──────────────────────────────────────────────

        def _timer_loop(self):
            POLL = 5   # seconds between checks

            while True:
                time.sleep(POLL)
                try:
                    t   = time.time()

                    # New day: report the finished day and reset its counts
                    start_day_if_new()

                    # ── Wake-from-sleep detection ──────────────────────────────
                    gap = t - self._last_tick_time
                    if gap > POLL * 3:
                        print(f'Wake detected (gap={gap:.0f}s) — resetting break timer',
                              flush=True)
                        self._next_break = t + BREAK_INTERVAL_SECS
                        if self._overlay_proc and self._overlay_proc.poll() is None:
                            self._overlay_proc.terminate()
                        self._in_break = False
                    self._last_tick_time = t
                    # ─────────────────────────────────────────────────────────

                    # Read on/off first, so the menu switch follows the
                    # Settings window even while paused or in a break
                    self._settings     = load_settings()
                    self._timer_active = should_timer_run(self._settings)

                    # Skip if paused
                    if t < self._paused_until:
                        continue

                    # Skip if already in a break
                    if self._in_break:
                        continue

                    # Skip if overlay subprocess still alive
                    if self._overlay_proc and self._overlay_proc.poll() is None:
                        continue

                    # File I/O and slow checks are fine here — background thread
                    if (self._timer_active
                            and not self._settings.get('timer_active_today')):
                        self._settings = update_settings(timer_active_today=True)

                    if not self._timer_active:
                        # Reset timer so it fires BREAK_INTERVAL after turning back on
                        self._next_break = t + BREAK_INTERVAL_SECS
                        self._gate.reset()

                    if not self._timer_active:
                        continue

                    # A due break waits for the mic or camera. Checked here,
                    # not on the main thread.
                    if not self._gate.due(t, self._next_break, self._usage):
                        continue
                    self._gate.waiting = None

                    # Time for a break — run in its own thread so the loop keeps ticking
                    threading.Thread(target=self._do_break, daemon=True).start()
                    self._next_break = t + BREAK_INTERVAL_SECS

                except Exception as e:
                    print(f'_timer_loop error: {e}', file=sys.stderr)

        def _usage(self):
            if not self._settings.get('pause_during_calls', True):
                return None
            return active_video_call()

        def _do_break(self):
            with self._break_lock:
                if self._in_break:
                    return
                self._in_break = True

            try:
                self._settings = load_settings()

                # 1. Play start sound
                play_sound(self._settings.get('sound_start', 'Blow'))

                # 2. Check for fullscreen app — if found, notify and skip overlay
                if fullscreen_app_running():
                    send_notification(
                        '👁 Eye Break',
                        'Fullscreen app detected, overlay skipped. '
                        'Look 20 feet away for 20 seconds if you can.',
                    )
                    # Reset timer so next break fires in 20 minutes from now
                    self._next_break = time.time() + BREAK_INTERVAL_SECS
                    return

                # 3. Notification
                send_notification(
                    'Restina',
                    'Time to rest your eyes. Screen going dark in a few seconds…',
                )

                # 4. Wait 4 seconds
                time.sleep(4)

                # 5. Re-check: might have been paused during the sleep
                if time.time() < self._paused_until:
                    return
                latest = load_settings()
                if latest.get('manual_override') is False:
                    return
                self._settings = latest
                if not self._gate.allows(time.time(), self._usage()):
                    self._next_break = time.time()      # still due
                    return

                # 6. Detect screens and launch overlay subprocess
                screens      = get_screen_geometries()
                screens_json = json.dumps(screens)

                self._overlay_proc = subprocess.Popen(
                    [sys.executable, SCRIPT_PATH, 'overlay', screens_json]
                )
                try:
                    self._overlay_proc.wait(timeout=OVERLAY_MAX_SECS)
                except subprocess.TimeoutExpired:
                    print('overlay did not close in time, stopping it',
                          file=sys.stderr)
                    self._overlay_proc.kill()
                    self._overlay_proc.wait()
                # Cancelled (1), stopped or crashed breaks do not count
                if self._overlay_proc.returncode == 0:
                    record_break()

            except Exception as e:
                print(f'_do_break error: {e}', file=sys.stderr)
            finally:
                # The one second timer redraws the menu on the main thread
                self._in_break = False

    RestinaApp().run()


# ──────────────────────────────────────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) > 1:
        mode = sys.argv[1]
        if mode == 'overlay':
            screens_json = sys.argv[2] if len(sys.argv) > 2 else '[[0,0,1440,900]]'
            run_overlay_mode(screens_json)
        elif mode == 'callcheck':
            run_call_check()
        elif mode == 'register':
            show_registration()
        elif mode == 'settings':
            run_window_mode()
        elif mode == 'about':
            run_window_mode('about.html', 'About Restina', 400, 460)
        else:
            print(f'Unknown mode: {mode}', file=sys.stderr)
            sys.exit(1)
    else:
        run_main_app()


if __name__ == '__main__':
    main()
