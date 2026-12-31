# Restina

Every 20 minutes, look away.

Restina is a free Mac app. You forget to look away from your screen. This app remembers. Every 20 minutes, your screen goes dark for 20 seconds. Then you get back to work. You can cancel a break when you need to.

## What it does

- Lives in your menu bar as a small eye
- Gives you a 20-second break every 20 minutes
- Lets you pause for 1 hour or turn breaks off
- Waits until your video call ends
- Lets you pick the sounds
- Can start when you log in

## What you need

- A Mac with macOS 14 or newer
- Python 3.13 from [python.org](https://www.python.org/downloads/)

## How to run it

There is no ready-made app to download yet. For now you run it from the code.

1. On this page, click the green Code button, then Download ZIP.
2. Open the ZIP file in your Downloads folder.
3. Open the Terminal app.
4. Paste these lines one at a time and press Return after each.

```bash
cd ~/Downloads/restina-app-main
python3.13 -m pip install rumps pywebview pyobjc-framework-Cocoa pyobjc-framework-Quartz
python3.13 eyecare.py
```

Look for the eye in your menu bar. Keep the Terminal window open while you use Restina.

macOS may ask if Restina can control your browser. It uses this to spot a video call.

## If macOS blocks the app

This applies to a built copy of Restina.app. Apple has not notarized it, so macOS warns you the first time. Only continue if you got the app from this page.

1. Open Restina.app. When the warning shows, close it.
2. Open System Settings, then Privacy & Security.
3. Scroll down and click Open Anyway.
4. Click Open.

Apple explains this in [its own guide](https://support.apple.com/en-us/102445).

## Your privacy

If you run Restina from this code, it does not ask for your email and it sends no usage report.

A built copy from the maker asks for your email the first time. If you agree, it sends a daily count of your breaks. That count is linked to your email.

To check for a new version, the app reads restina.app/version.

## Your eyes

Restina is a reminder. It does not prevent or treat any eye problem. If you have pain or changes in your vision, see an eye doctor.

## Help

Email hello@restina.app.

## For developers

Build the app with `python3.13 -m pip install py2app` and then `python3.13 setup.py py2app`. Run the tests with `python3.13 -m unittest discover tests`.
