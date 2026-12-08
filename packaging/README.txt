HandMode: control your Windows PC with hand gestures
====================================================

QUICK START
-----------
1. Double-click HandMode.exe.
2. If Windows says "Windows protected your PC", click "More info", then
   "Run anyway". (The app is not code-signed yet, so Windows does not know
   the publisher.)
3. Sit 40 to 70 cm from your webcam in good light.
4. Hold up an open palm for half a second to wake it, then point with your
   index finger to move the mouse.

PANIC KEY: Ctrl+Alt+G turns gesture control off (or back on) at any time.

Requirements: Windows 10 or 11, and a webcam. Nothing else to install.
Keep HandMode.exe next to the _internal folder: the app needs both.


GESTURES
--------
On / off        Sidebar toggle, or Ctrl+Alt+G at any time
Point           Index finger up, others curled: the cursor follows your fingertip
Pinch click     Touch thumb and index tips together, then let go: left click
Pinch drag      Hold the pinch over 0.3 s and move: drag windows, select text
Tap click       Push your pointing finger toward the screen and back: left click
                (choose Pinch, Tap or Both in the sidebar)
Right click     Touch thumb and middle finger tips
Scroll          Thumbs up / thumbs down (both thumbs = twice as fast)
Zoom            Two open hands, move them apart or together
Scrub           Thumb out, pointing left or right: seek a video
Snap window     Fast open-palm swipe: like Win + arrow keys
Switch tab (browser tabs, not windows)
                Index + middle finger up, swipe left or right: next / previous
                tab inside the current app (Ctrl+Tab). Does not switch between
                apps or windows (that is Alt+Tab)
Punch           Push a fist quickly toward the screen: close the tab (open your
                hand within 0.5 s to cancel)
Double punch    Two quick punches: close the window
Rock on         Index and pinky up: show or hide the touch keyboard
Typing helper   Pinch on a text box: offers the touch keyboard or voice typing

The sidebar on the right edge of the screen has Gestures (this list with
pictures), Keybinds, Settings and Quit.


TROUBLESHOOTING
---------------
"Can't use your webcam"
  - Plug in a webcam, or turn on the built-in one.
  - Close other apps using it (Zoom, Teams, the Camera app), then click
    "Try again".
  - Windows Settings > Privacy & security > Camera > turn on
    "Let desktop apps access your camera".

"Camera disconnected: reconnecting..."
  The webcam was unplugged or taken by another app. HandMode reconnects on
  its own once it is available again.

Clicks do nothing in some windows
  Windows blocks input to apps running as administrator. Run HandMode as
  administrator too if you need to control those windows.

Only the main monitor is supported for now.


UPDATING
--------
When a new version is out, the sidebar shows "vX.Y.Z available: Download".
Download the new zip, delete this folder, and unzip the new one. Your
settings are kept (they live in %APPDATA%\HandMode). If you turned on
"Start with Windows", put the new version in the same place, or turn that
switch off and on once.

To turn off the update check: Settings > check_for_updates.


UNINSTALL
---------
1. In the sidebar, turn off "Start with Windows" if you turned it on.
2. Delete this folder.
3. Optional: delete %APPDATA%\HandMode to remove your settings.


PRIVACY
-------
Everything runs on your PC. No video is saved or sent anywhere. The only
network request is the update check, which asks GitHub for the latest
version number.


More: https://github.com/DinhAnh-Nguyen/HandMode
Report a problem: https://github.com/DinhAnh-Nguyen/HandMode/issues
