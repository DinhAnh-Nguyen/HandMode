# AGENTS.md: HandMode (webcam hand-gesture control for Windows)

This file is the source of truth for every AI agent (and human) working on this repo.
Read it fully before writing code. It is written so several Claude accounts can work
in parallel without stepping on each other.

---

## 1. What we are building

A Windows desktop app that uses a normal webcam to let you control the **whole OS**
(not just a browser) with hand gestures:

- Point with your index finger and the mouse follows.
- Pinch (thumb + index) **or** tap toward the screen (like a touchscreen) to click.
  The user switches between the two in settings so we can compare which works better.
- Make a fist and move up/down to scroll the page.
- Thumb left/right to scrub video (starts slow, speeds up the longer you hold).
- Two hands pulling apart / pushing together to zoom. Two hands in view = zoom only (no pointer), except two thumbs the same way = fast scroll.
- More than two hands, or two hands on the same side, = interference: nothing registers and the
  overlay asks the extra person to put their hand away.
- Punch to close a tab (with a cancel countdown).
- Swipe to snap windows (like Win + arrow keys).
- Two-finger swipe to switch tabs (like Ctrl+Tab / Ctrl+Shift+Tab).
- Control the Windows Camera app by hand: take a photo, start/stop a video, switch photo/video mode.
- A side menu docked to the screen edge: enable/disable, help, settings, keybinds.
- When a text box gets focus: offer the Windows touch keyboard or voice typing.
- Later: a keybind tab where users record their own gestures and map them to shortcuts.

Everything runs locally. No video is saved or sent anywhere.

---

## 2. Rules for all agents

1. **Stay in your workstream.** Only edit files in the directories your workstream owns
   (see section 7). If you need a change elsewhere, write it in the "Requests" list of
   the task board (section 9) instead of editing it yourself.
2. **Contracts are frozen.** `handmode/core/contracts.py` and the event names in
   section 5 are the shared interface. Do not change them without a PR titled
   `CONTRACT: ...` that only changes the contract, and a note in section 10.
3. **Build against mocks.** Do not wait for another workstream. Use `FakeTracker`
   (replays recorded landmark files) and `FakeInput` (logs actions instead of moving
   the mouse). See section 6.
4. **Branches:** `p<part>/<ws>-<short-name>`, for example `p1/ws2-pinch-click`.
   Small PRs, one feature each. Rebase on `main` before opening a PR.
5. **Before every PR:** `ruff check .`, `ruff format .`, `pytest -q` must pass.
6. **Every gesture threshold goes in settings**, never hard-coded. Default values live
   in `handmode/core/config.py`.
7. **Code style:** Python 3.11+, type hints everywhere, dataclasses for data,
   no global mutable state except the bus and config singletons.
8. **Never use em dashes (long dashes)** anywhere: code, comments, docs, UI text.
   Use a hyphen, colon or parentheses instead.
9. **Safety first:** the global panic hotkey (`Ctrl+Alt+G`) must always turn gesture
   mode off, no matter what state the app is in. Never ship a change that breaks it.

---

## 3. Tech stack

| Concern | Choice |
|---|---|
| Language | Python 3.11+ |
| Camera | OpenCV (`cv2.VideoCapture`) |
| Hand tracking | MediaPipe Hands (21 landmarks per hand, up to 2 hands) |
| Smoothing | One Euro filter (own implementation in `vision/filters.py`) |
| Mouse / keyboard output | Win32 `SendInput` via `ctypes` (fallback: `pynput`) |
| Hover / focus detection | Windows UI Automation via the `uiautomation` package |
| UI (side menu, overlay) | PySide6 (frameless, always-on-top, click-through overlay) |
| Global hotkeys | `keyboard` package or `RegisterHotKey` via ctypes |
| Config | JSON at `%APPDATA%/HandMode/settings.json` |
| Tests | pytest, recorded landmark fixtures in `tests/fixtures/` |
| Lint / format | ruff |

### Known Windows gotchas (read these)
- **DPI:** call `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)` at startup or
  cursor positions will be wrong on scaled displays.
- **UIPI:** `SendInput` cannot control windows running as admin unless HandMode is also
  elevated. Document it; do not auto-elevate.
- **Multi-monitor:** map the camera frame to the virtual desktop bounds
  (`GetSystemMetrics(SM_XVIRTUALSCREEN...)`). Part 1 may use the primary monitor only.
- MediaPipe landmarks are normalized 0..1 and the camera image is mirrored.
  Flip x once, in `vision/tracker.py`, and nowhere else.

---

## 4. Architecture

```
Camera -> Tracker -> Features -> Gesture recognizers -> Bus (events) -> Dispatcher -> SendInput
                         |                                  |
                    DepthProvider                      UI (sidebar, overlay, badge)
                                                       UIA (hover highlight, text focus)
```

- **Tracker** turns frames into `HandFrame` objects (landmarks, handedness, timestamp).
- **Features** adds smoothed cursor position, pinch distance, palm scale, finger states.
- **DepthProvider** gives a relative "closeness" value. Part 1 implementation: palm
  scale (pixel distance wrist(0) to middle MCP(9), averaged with index MCP(5) to
  pinky MCP(17)). Later: real depth camera or monocular depth model, same interface.
- **Recognizers** are small independent classes. Each gets every `HandFrame` and
  publishes `GestureEvent`s on the bus. They do not touch the OS.
- **ModeMachine** (in `core/state.py`) decides which recognizers are active.
- **Dispatcher** listens for events and calls the `InputBackend` (real or fake).
- **UI** only reads state and events, and writes settings. It never calls SendInput.

Threads: camera + tracker on a worker thread, Qt UI on the main thread, bus is a
thread-safe queue drained by the dispatcher thread. Target 30 fps end to end,
under 60 ms latency.

---

## 5. Shared contracts (frozen, see rule 2)

File: `handmode/core/contracts.py`

```python
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Protocol

Point = tuple[float, float]  # normalized 0..1, already mirrored
Point3 = tuple[float, float, float]


@dataclass(frozen=True)
class Hand:
    landmarks: list[Point3]  # 21 MediaPipe landmarks
    handedness: str  # "Left" | "Right" (after mirroring)
    score: float
    owner: int | None = None  # id of the Body this hand belongs to (v10), None = unknown


@dataclass(frozen=True)
class Body:
    """One tracked person (v10). All points normalized and mirrored like hands."""

    id: int
    wrist_left: Point | None = None
    wrist_right: Point | None = None
    shoulder_left: Point | None = None
    shoulder_right: Point | None = None
    face: Point | None = None


@dataclass(frozen=True)
class HandFrame:
    t: float  # seconds, monotonic
    hands: list[Hand]
    bodies: list[Body] = field(default_factory=list)  # v10, empty when pose is off


@dataclass(frozen=True)
class HandFeatures:
    t: float
    cursor: Point  # smoothed index tip, normalized
    pinch: float  # thumb-index tip distance / palm width
    palm_scale: float  # depth proxy, larger = closer
    fingers_up: tuple[bool, bool, bool, bool, bool]  # thumb..pinky
    is_fist: bool
    is_open_palm: bool
    velocity: Point  # normalized units per second


class Mode(Enum):
    OFF = auto()  # gesture mode disabled
    IDLE = auto()  # enabled, waiting for wake pose
    POINTER = auto()  # cursor follows index finger
    SCROLL = auto()  # fist held
    SCRUB = auto()  # thumb left/right held
    ZOOM = auto()  # two hands
    TYPING = auto()  # text box focused, keyboard prompt shown


@dataclass(frozen=True)
class GestureEvent:
    name: str  # see EVENT NAMES below
    t: float
    data: dict = field(default_factory=dict)


class InputBackend(Protocol):
    def move_cursor(self, x_px: int, y_px: int) -> None: ...
    def mouse_down(self, button: str = "left") -> None: ...
    def mouse_up(self, button: str = "left") -> None: ...
    def scroll(self, dy: int, dx: int = 0) -> None: ...
    def keys(self, combo: str) -> None: ...  # e.g. "ctrl+w", "win+left", "right"


class DepthProvider(Protocol):
    def closeness(self, hand: Hand, frame_t: float) -> float: ...
```

### Event names
| Event | data | Published by |
|---|---|---|
| `cursor.move` | `{x, y}` normalized | pointer |
| `click.down` / `click.up` | `{x, y, method: "pinch"\|"tap"}` | pinch_click / tap_click |
| `click.right` | `{x, y}` | pinch_click (thumb + middle) |
| `scroll` | `{dy}` | scroll |
| `scrub` | `{direction: -1\|1, rate_hz}` | scrub |
| `zoom` | `{delta}` | zoom |
| `close.pending` / `close.cancel` / `close.confirm` | `{target: "tab"\|"window"}` | punch |
| `snap` | `{direction: "left"\|"right"\|"up"\|"down"}` | snap |
| `mode.changed` | `{old, new}` | ModeMachine |
| `text.focus` / `text.blur` | `{rect: [x, y, w, h]}` physical px / `{}` | uia/focus |
| `voice.toggle` | `{}` | typing bubble (Voice button) -> dispatcher presses `win+h` |
| `custom` | `{gesture_id, action}` | custom (Part 3) |
| `keyboard.toggle` | `{}` | rock_on (index + pinky up) |
| `hand.frame` | `{hands: [{landmarks: [[x, y], ...21], handedness}]}` raw normalized + mirrored (not mapped to the screen); `hands: []` when none. Max 30/s | gestures engine (every processed frame) |
| `close.undo` | `{}` | punch (fist pulled back fast): dispatcher sends `ctrl+shift+t` |
| `tab.switch` | `{direction: "next"\|"prev"}` | tab_swipe (two-finger swipe): dispatcher sends `ctrl+tab` / `ctrl+shift+tab` |
| `hands.interference` | `{active: bool, count: int, reason: "too_many"\|"same_side"}` on change only | gestures engine: overlay shows "Too many hands" while active |
| `update.available` | `{version: "v0.2.0", url}` at most once per launch | core/update (packaged app only, setting `check_for_updates`): sidebar shows a download link |
| `camera.status` | `{connected: bool}` on change only (never for `--replay`) | `__main__` camera supervisor: on `connected: false` any held mouse button is released and the overlay shows "Camera disconnected: reconnecting"; it retries every `camera_retry_ms` |
| `person.lock` | `{locked: bool, body: int \| None}` on change only | gestures engine (person lock): overlay shows a "locked" badge while `locked` |
| `person.ignored` | `{}` when a hand of another person is dropped while locked | gestures engine: overlay shows a short "ignoring other hand" hint (once per session) |

---

## 6. Mocks and fixtures (so nobody waits)

- `tools/record.py`: records live `HandFrame`s to `tests/fixtures/<name>.jsonl`.
- `vision/fake_tracker.py`: `FakeTracker(path)` replays a `.jsonl` at real speed or as fast as possible.
- `actions/fake_input.py`: `FakeInput` implements `InputBackend` and stores a list of calls.
- Run the whole app with no camera and no OS input:
  `python -m handmode --replay tests/fixtures/pinch_basic.jsonl --fake-input`

WS1 must ship `contracts.py`, `bus.py`, `fake_tracker.py`, `fake_input.py` and at least
three fixtures (`point_move`, `pinch_basic`, `fist_scroll`) **first**, ideally in the
first 30 to 45 minutes. Until fixtures exist, other workstreams can hand-write tiny
synthetic `HandFrame`s in their tests.

---

## 7. Repo layout and ownership

```
handmode/
  __main__.py              WS1
  core/                    WS1   contracts.py, bus.py, config.py, state.py
  vision/                  WS1   camera.py, tracker.py, filters.py, depth.py, fake_tracker.py
  gestures/                WS2   one file per recognizer
  actions/                 WS3   input_win.py, fake_input.py*, dispatcher.py, keymap.py
  uia/                     WS3   hover.py, focus.py, keyboard_launch.py
  ui/                      WS4   sidebar.py, overlay.py, help.py, settings_panel.py, keybinds_tab.py
tools/                     shared (add files, do not edit others' files)
tests/                     each workstream owns tests/<its-dir>/
```
`*` `fake_input.py` is written by WS1 at the start, then owned by WS3.

---

## 8. Gesture spec

Defaults and detection rules for every gesture: `docs/gesture-spec.md`. Read it before changing a recognizer or the help page.

## 9. Task board

Who owns what, open tasks and cross-workstream requests: `docs/task-board.md`. Claim or update only your own row.

## 10. Contract change log
- v1: initial contracts (section 5).
- v2: added `keyboard.toggle` event (rock-on gesture toggles the on-screen keyboard). Agreed in PR #2.
- v3: added `close.undo` event (undo close = reopen tab). Proposed in PR #9.
- v4: added `hand.frame` event so the overlay can draw the tracked hand (setting `show_hand`). Proposed in PR #11.
- v5: added `voice.toggle` (typing bubble Voice button); `text.focus` rect is `[x, y, w, h]` in physical px. Claude A, lead.
- v6: added `tab.switch` `{direction: "next" | "prev"}` (two-finger swipe switches tabs). Proposed by Claude B in PR #21, accepted by Claude A.
- v7: added `hands.interference` `{active: bool, count: int, reason: "too_many" | "same_side"}` (published on change). Proposed by Claude B in PR #24, accepted by Claude A.
- v8: added `update.available` `{version, url}` (startup check against the latest GitHub Release; never downloads). Requested by DinhAnh-Nguyen.
- v9: added `camera.status` `{connected: bool}` (webcam unplugged, taken by another app or stalled mid-session; HandMode reconnects on its own). Requested by DinhAnh-Nguyen.
- v10: `HandFrame.bodies: list[Body]` (default empty) and `Hand.owner: int | None` (default None), so the engine can lock onto one person. New `Body` dataclass (id, wrists, shoulders, face). Old recordings load unchanged. Spec #48, ticket #54. Also adds events `person.lock` and `person.ignored`.

---

## 11. Settings schema

The settings file shape: `docs/settings-schema.md`. Defaults live in `core/config.py`; new keys need a default there.

## 12. Definition of done (per task)
- Works in replay mode with `FakeInput` and has a pytest that checks the events.
- Thresholds read from config.
- Panic hotkey still works.
- Help page entry updated if a gesture was added or changed.
- No em dashes anywhere in the diff.
