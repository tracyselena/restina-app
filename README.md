# Restina

Every 20 minutes, look away.

Restina is a free Mac app. No sign-up. You forget to look away from your screen. This app remembers. Every 20 minutes, your screen goes dark for 20 seconds. Then you get back to work. You can cancel a break when you need to.

## What it does

- Lives in your menu bar as a small eye
- Gives you a 20-second break every 20 minutes
- Lets you pause for 1 hour or turn breaks off
- Waits until your video call ends
- Lets you pick the sounds
- Can start when you log in

## What you need

- A Mac with an Apple chip or an Intel chip
- macOS 14 or newer

## How to install it

[Download Restina.dmg](https://github.com/tracyselena/restina-app/releases/latest/download/Restina.dmg). It is free.

1. Open Restina.dmg.
2. In the window that pops up, drag Restina onto the Applications folder.
3. Open your Applications folder and open Restina.
4. Look for the eye in your menu bar.

## Your Mac will block it the first time

Apple has not checked Restina, so your Mac warns you once. Only continue if you got the app from this page.

1. The warning says "Restina" Not Opened. Click Done. Do not click Move to Trash.
2. Open System Settings, then Privacy & Security.
3. Scroll down and click Open Anyway.
4. Confirm that you want to open it. Your Mac may ask for your password.

Apple explains this in [its own guide](https://support.apple.com/en-us/102445).

macOS may also ask if Restina can control your browser. It reads your browser tab addresses on your Mac to spot a video call. It does not send them anywhere.

## Run it from the code

You need [Python 3.13](https://www.python.org/downloads/).

1. On this page, click the green Code button, then Download ZIP.
2. Open the ZIP file in your Downloads folder.
3. Open the Terminal app.
4. Paste these lines one at a time and press Return after each.

```bash
cd ~/Downloads/restina-app-main
python3.13 -m pip install rumps pywebview pyobjc-framework-Cocoa pyobjc-framework-Quartz
python3.13 eyecare.py
```

Keep the Terminal window open while you use Restina.

## Your privacy

You do not need an account or an email to use Restina.

To check for a new version, the app reads restina.app/version.

## Your eyes

Restina is a reminder. It does not prevent or treat any eye problem. If you have pain or changes in your vision, see an eye doctor.

## For developers

Build the app with `python3.13 -m pip install py2app` and then `python3.13 setup.py py2app`. Run the tests with `python3.13 -m unittest discover tests`.
