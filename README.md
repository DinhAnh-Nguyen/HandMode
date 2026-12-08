# HandMode

[![CI](https://github.com/DinhAnh-Nguyen/HandMode/actions/workflows/ci.yml/badge.svg)](https://github.com/DinhAnh-Nguyen/HandMode/actions/workflows/ci.yml)

**Control your whole Windows PC with hand gestures and a normal webcam.** Point to move the
mouse, pinch or tap to click, thumbs up or down to scroll, use two hands to zoom. Everything runs
locally: no video is saved or sent anywhere.

Built at a hackathon by two people and two Claude Code agents working in parallel through
GitHub pull requests (see [AGENTS.md](AGENTS.md) for the plan and the task split).

## Gestures

| Gesture | What it does |
|---|---|
| Index finger up, move it | Moves the cursor (the middle 70% of the camera view covers the screen) |
| Pinch thumb + index | Left click. Hold more than 0.6 s and move to drag |
| Tap toward the screen | Left click like a touchscreen (choose Pinch / Tap / Both in the sidebar) |
| Thumbs up / thumbs down, either hand (other fingers folded) | Scroll up / down while held, speeding up. Two thumbs the same way = 2x speed |
| Two open hands, apart / together | Zoom in / out |
| Thumb out, pointing left / right | Scrub a video back / forward, speeding up while held |
| Punch at the camera | Close tab (`Ctrl+W`), punch twice to close the window. Open your hand within 0.5 s to cancel. On by default (switch in the sidebar) |
| Peace sign (index + middle up), swipe left / right | Previous / next **tab inside the current app** (browser, VS Code, Explorer: `Ctrl+Shift+Tab` / `Ctrl+Tab`). It does **not** switch between apps or windows (`Alt+Tab`) |
| **`Ctrl+Alt+G`** | **Panic key: turns gesture mode off, always** |

The sidebar's **Gestures** button opens a page with a drawing of every gesture.

While you point, buttons and links under the cursor **glow**, and the cursor is gently
**pulled to their center** (magnetic snap), so small targets are easy to hit.

## Download (no Python needed)

1. Go to the [latest release](https://github.com/DinhAnh-Nguyen/HandMode/releases/latest) and download `HandMode-<version>-windows-x64.zip`.
2. Unzip it anywhere and double-click `HandMode.exe`. You need Windows 10/11 and a webcam.
3. The app isn't code-signed yet, so Windows SmartScreen may say "Windows protected your PC". Click **More info → Run anyway**.

If your webcam is missing, busy in another app (Zoom, Teams, Camera) or blocked by Windows privacy settings, HandMode tells you what to fix and lets you try again.

Panic key: **Ctrl+Alt+G** turns gesture control off at any time.

## Install from source (for development)

Needs Windows 10/11, Python 3.11+ and a webcam.

```
git clone https://github.com/DinhAnh-Nguyen/HandMode.git
cd HandMode
pip install -e .[dev]
```

The first run downloads the MediaPipe hand model (about 8 MB) to `~/.cache/handmode/`.

## Run

```
python -m handmode                         # webcam + real mouse/keyboard + sidebar/overlay
python -m handmode --fake-input --print    # dry run: prints actions, nothing moves
python -m handmode --replay tests/fixtures/pinch_basic.jsonl --fake-input --print --no-ui
python -m handmode.ui.app --demo           # UI only, with fake events (no camera)
```

Do a dry run with `--fake-input --print` first. Tips: good light, webcam at face height, hand
40 to 70 cm from the camera.

**Demo walkthrough and tuning table:** [docs/demo.md](docs/demo.md).

## The sidebar

Docked to the right edge of the screen (click the handle to open it):

- **Gestures ON / OFF**
- **Click method:** Pinch, Tap or Both
- **Punch to close tab**, **Rock on = keyboard**, **Show my hand** and **Typing helper** switches
- **Gestures** (visual cheat sheet), **Keybinds** (your own gestures, below), **Settings**
  (every threshold, applied live, saved to `%APPDATA%/HandMode/settings.json`), **Quit**

### Keybinds (custom gestures)

Press **+ New gesture**, name it, pick an action, then **Record pose**: after a 3 s countdown
it takes 5 samples of your hand (gesture mode is paused while recording, so nothing gets
clicked). Action types:

| Type | Example | Does |
|---|---|---|
| Key combo | `ctrl+shift+t` | presses the keys |
| Open app | `notepad`, a file, a folder or an `https://` link | opens it |
| Type text | `Thanks, talk soon!` | types it (any language) |
| Macro | `keys:ctrl+l; text:github.com; keys:enter; wait:300` | runs the steps in order |

Each row has an on/off switch, **Test** (runs the action now), **Edit** and **Delete**.
**Export / Import** share your bindings as a JSON file.

**Per-app** (in the editor): limit a gesture to some apps ("Only works in: chrome.exe"), or
give it a different action in one app ("vlc.exe: space"), so the same pose can mean
"new tab" in the browser and "play / pause" in the video player. The app picker lists the
apps that are open right now.

A click-through overlay shows the current mode, a ring at the cursor, click ripples, the
hover glow and the "Closing tab..." countdown.

## Engineering highlights

- **Real recordings as regression tests.** `tools/record.py` captures live hand landmarks to `.jsonl`; the clips replay through the gesture engine in pytest, so tuning is checked against real hands, not guesses (`tests/gestures/test_real_recordings.py`).
- **Distance, not speed, for swipes.** Webcams here run at about 16 fps and drop blurred frames during a fast swipe, so a per-frame velocity rule missed almost every live swipe. The tab swipe now measures fingertip travel inside a time window ([`tab_swipe.py`](handmode/gestures/tab_swipe.py)).
- **Locking onto one person.** Hand tracking alone cannot tell whose hand is whose, so MediaPipe pose tracking assigns hands to bodies and the engine ignores other people ([ADR 0002](docs/adr/0002-lock-onto-one-person-using-body-tracking.md)).
- **Frozen, versioned contracts.** Every module talks through `core/contracts.py` and named bus events (v1 to v10, change log in `AGENTS.md`), so the OS input layer is swappable and the whole app runs with a fake camera and fake input.
- **Checks on every PR:** ruff, mypy, pytest (about 270 tests, 83% coverage) and a headless self-test on Windows CI; tagged releases build and publish `HandMode.exe` automatically.

## How it works

```
Webcam -> MediaPipe tracker -> features (One Euro smoothing, pinch, fingers, palm scale)
       -> gesture recognizers -> event bus -> dispatcher -> Windows SendInput
                                     |
                                     +-> sidebar + overlay (PySide6)
                                     +-> UI Automation hover (glow + magnetic snap)
```

| Folder | What |
|---|---|
| `handmode/core/` | shared contracts, event bus, settings, mode machine, panic hotkey |
| `handmode/vision/` | camera + MediaPipe tracker, One Euro filter, hand features, replay tracker |
| `handmode/gestures/` | one recognizer per gesture (pointer/click, scroll, zoom, punch, rock on) |
| `handmode/actions/` | SendInput backend, key combo parser, event dispatcher, touch keyboard |
| `handmode/uia/` | UI Automation hover detection |
| `handmode/ui/` | sidebar, overlay, gestures page, settings panel |
| `tests/` | pytest suite with recorded hand-landmark fixtures (no camera needed) |

## Develop

```
ruff check . && ruff format . && pytest -q
```

Every gesture threshold lives in `handmode/core/config.py` and is editable in Settings.

## Known limits

- Windows running as administrator ignore input from a non-admin HandMode (Windows UIPI). Run
  HandMode as admin if you need to control them.
- Primary monitor only for now.
