
from setuptools import setup

APP = ['eyecare.py']

OPTIONS = {
    'argv_emulation': False,
    'semi_standalone': False,
    'site_packages': True,
    'iconfile': 'Restina.icns',
    'plist': {
        'CFBundleName':             'Restina',
        'CFBundleDisplayName':      'Restina',
        'CFBundleIdentifier':       'com.restina.menubar',
        'CFBundleVersion':          '0.0.1',
        'CFBundleShortVersionString': '0.0.1',
        'CFBundleIconFile':         'Restina',
        'NSAppleEventsUsageDescription':
            'Restina checks your browser tabs for a video call, '
            'so a break does not interrupt one.',
        'LSUIElement':              True,       # hides Dock icon — menubar-only app
        'NSHighResolutionCapable':  True,
        'LSMinimumSystemVersion':   '14.0',
    },
    'packages': [
        'rumps',
        'AppKit',
        'Foundation',
        'Quartz',
        'objc',
        'CoreFoundation',
        'webview',
        'bottle',
        'proxy_tools',
    ],
    'frameworks': [],
    'includes': [
        'tkinter',
        'tkinter.ttk',
        'tkinter.messagebox',
    ],
    # Files the app reads from inside the .app
    'resources': ['settings.html', 'about.html', 'menubar_on.png', 'menubar_off.png'],
}

setup(
    name='Restina',
    app=APP,
    options={'py2app': OPTIONS},
    setup_requires=['py2app'],
)
