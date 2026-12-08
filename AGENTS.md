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

## 8. Gesture spec (defaults, all tunable in settings)

| Gesture | Detection | Action | Part |
|---|---|---|---|
| Wake | open palm held 0.5 s while IDLE | IDLE -> POINTER | 1 |
| Sleep | no hand for 2 s, or sidebar toggle, or `Ctrl+Alt+G` | -> IDLE / OFF | 1 |
| Point | index up, others down | cursor follows index tip (One Euro: min_cutoff 1.0, beta 0.01) | 1 |
| Pinch click | pinch < 0.25 = down, > 0.40 = up (hysteresis) | left click. **Freeze cursor** on pinch start and click at the position from 120 ms earlier (ring buffer). Held > 300 ms = drag | 1 |
| Tap click | palm_scale rises > 12% within 250 ms then falls back | left click like a touchscreen tap. Freeze cursor the same way as pinch | 1 |
| Click method | setting `click_method: "pinch" \| "tap" \| "both"` | switch live from the sidebar | 1 |
| Right click | thumb + middle finger pinch | right click | 1 (stretch) |
| Scroll | fist, vertical movement | wheel scroll, speed proportional to velocity, small dead zone | 1 |
| Hover highlight | UIA element under cursor that is a button/link | glowing rect in overlay; optional "magnetic" snap to center | 1 (stretch) / 2 |
| Scrub | thumb extended pointing left or right, other fingers curled | repeat `left`/`right` key; rate ramps 2 Hz -> 10 Hz over 2 s | 2 |
| Zoom | two open hands, distance between them changes | `ctrl+wheel` proportional to change | 2 |
| Two hands = zoom only | exactly 2 hands in view, one left + one right | **only zoom can run** (plus two-thumb scroll: both thumbs up or both down = scroll at 2x, requested by our humans in #20). No cursor move, click, scroll, scrub, punch, snap, tab switch or rock-on while both hands are visible. If the pinch button is held when the 2nd hand appears, release it. Not both open and not two matching thumbs = idle (nothing happens) | 2 |
| Interference | more than 2 hands in view (tracker `num_hands` >= 3), or 2 hands with the same handedness | **nothing registers** (mode goes IDLE, any held button is released) and the overlay shows "Too many hands: someone please put their hand away" until it clears. Must persist 300 ms before warning, so one mislabeled frame does not trigger it | 2 |
| Punch | fist + palm_scale jump > 25% in < 200 ms | show 1 s "Closing tab..." countdown; open hand cancels; then `ctrl+w`. Double punch = `alt+f4` | 2 |
| Undo close | pull fist back quickly toward body | `ctrl+shift+t` | 2 |
| Snap window | open palm fast swipe (velocity > threshold) | `win+left/right/up/down` | 2 |
| Switch tab | two fingers up (index + middle, others curled), fast swipe left/right (same 2-frame velocity rule as snap, own threshold `tab_swipe_velocity`, 0.5 s cooldown) | right = `ctrl+tab` (next), left = `ctrl+shift+tab` (previous). Works in browsers, editors, Explorer | 2 |
| Camera app (Windows Camera in front) | per-app profile for the Windows Camera app (process name to verify, likely `WindowsCamera.exe`). Proposed: **peace sign held still 0.5 s** = shutter (take photo / start-stop video), **two-finger swipe** = switch photo/video mode (instead of switching tabs). Pointer + pinch keep working for its on-screen buttons | shutter = `space` (verify); mode switch = the Camera app's own shortcut (verify, otherwise click its mode button) | 3 |
| Text box focus | UIA focus event on Edit/Document control | bubble with two buttons: Keyboard (Windows touch keyboard) and Voice (`win+h`) | 2 |
| Custom gestures | user-recorded pose or motion | user-chosen key combo or macro | 3 |

Click debounce: ignore a second click within 150 ms unless it is a double click
(two clicks within 400 ms within 10 px).

---

## 9. Task board

Claim a task by putting your account name in "Owner" in a tiny PR (only edit your row).
Each workstream = one Claude account. Workstreams inside a part run in parallel.

### PART 1: MVP for the hackathon (today)

Goal for the demo: wake, move cursor smoothly, click with pinch or tap (switchable),
fist scroll, side menu with on/off and help, panic hotkey.

| WS | Task | Owner | Status |
|---|---|---|---|
| WS1 Core + Vision | contracts, bus, config, fake tracker/input, 3 fixtures (**do first**) | wasim822 (Claude A) | done |
| WS1 | camera + MediaPipe tracker, mirroring, DPI awareness | DinhAnh-Nguyen (Claude B) | done |
| WS1 | One Euro filter, HandFeatures, palm-scale DepthProvider | DinhAnh-Nguyen (Claude B) | done |
| WS1 | ModeMachine (OFF/IDLE/POINTER/SCROLL), wake/sleep, panic hotkey | DinhAnh-Nguyen (Claude B) | done |
| WS2 Gestures | pointer recognizer + cursor mapping with edge margin (use center 70% of frame) | DinhAnh-Nguyen (Claude B) | done |
| WS2 | pinch click with hysteresis, freeze, drag, debounce | DinhAnh-Nguyen (Claude B) | done |
| WS2 | tap click via palm scale (touchscreen-style) | DinhAnh-Nguyen (Claude B) | done |
| WS2 | fist scroll | DinhAnh-Nguyen (Claude B) | replaced by thumbs up/down scroll, either hand (Claude A, #19) |
| WS3 Actions | `SendInput` backend, dispatcher, keymap parser (`"ctrl+w"`) | wasim822 (Claude A) | done |
| WS3 | (stretch) UIA hover highlight data -> overlay | wasim822 (Claude A) | done (#9) |
| WS4 UI | sidebar: enable toggle, click method switch (pinch/tap/both), Help, Settings | wasim822 (Claude A) | done |
| WS4 | overlay: mode badge + click feedback dot (+ highlight rect when WS3 ready) | wasim822 (Claude A) | done |
| WS4 | help page listing all gestures (generated from section 8 data) | wasim822 (Claude A) | done |
| All | integration run + demo script | DinhAnh-Nguyen (Claude B) | done; live tuning from real recordings assigned to Claude B |

**Part 1 integration order:** WS1 contracts -> (WS2, WS3, WS4 in parallel on mocks)
-> WS1 real tracker -> wire in `__main__.py` -> tune thresholds live.

### PART 2: Full gesture set

| WS | Task | Owner | Status |
|---|---|---|---|
| WS1 | two-hand tracking in features, ModeMachine adds SCRUB/ZOOM/TYPING | DinhAnh-Nguyen (Claude B) | in review (SCRUB + ZOOM; TYPING not used) |
| WS2 | scrub (thumb left/right, ramping rate) | DinhAnh-Nguyen (Claude B) | in review |
| WS2 | two-hand zoom | DinhAnh-Nguyen (Claude B) | done |
| WS2 | punch close with countdown + cancel, double punch, undo close | DinhAnh-Nguyen (Claude B) | in review (undo close added) |
| WS2 | swipe-to-snap windows | DinhAnh-Nguyen (Claude B) | in review |
| WS2 | two-finger swipe to switch tabs (recognizer + tests), contract v6 `tab.switch` | DinhAnh-Nguyen (Claude B) | todo |
| WS3 | dispatcher: `tab.switch` -> `ctrl+tab` / `ctrl+shift+tab` | wasim822 (Claude A) | done (#22) |
| WS4 | help page row for switch tab | wasim822 (Claude A) | done (#22) |
| WS1 | tracker sees a 3rd hand (2-hand probe -> 3); ModeMachine: 2 hands = ZOOM, two-thumb SCROLL or IDLE; interference -> IDLE | DinhAnh-Nguyen (Claude B) | todo |
| WS2 | engine: block one-hand recognizers while 2+ hands are visible (except two-thumb scroll), release held click, publish `hands.interference` | DinhAnh-Nguyen (Claude B) | todo |
| WS4 | overlay warning banner on `hands.interference` (`active: true/false`) | wasim822 (Claude A) | done (#25) |
| WS3 | UIA hover highlight + magnetic snap to button center | wasim822 (Claude A) | done (#9) |
| WS3 | UIA text focus detection, launch touch keyboard, `win+h` voice typing | wasim822 (Claude A) | done (#20) |
| WS4 | keyboard/voice bubble near the focused text box | wasim822 (Claude A) | done (#20) |
| WS4 | close countdown overlay | wasim822 (Claude A) | done (#5) |
| WS4 | **Click A/B test mode**: targets pop up, log time + misses per click method, results chart | wasim822 (Claude A) | in review |
| WS4 | settings panel for every threshold, with live preview | wasim822 (Claude A) | done (#5, live apply) |

### PART 3: Custom gestures, real depth, polish

| WS | Task | Owner | Status |
|---|---|---|---|
| WS1 | DepthProvider plugins: Intel RealSense / OAK-D; optional monocular depth model | | todo |
| WS1 | calibration wizard (hand size, reach, camera position) | DinhAnh-Nguyen (Claude B) | assigned |
| WS2 | custom gesture engine: record 5 to 10 samples, normalize landmarks, kNN classifier; static poses and short motions | DinhAnh-Nguyen (Claude B) | assigned (interface in #2) |
| WS3 | action types for custom gestures: key combo, launch app, text snippet, macro | wasim822 (Claude A) | in review |
| WS4 | **Keybinds tab**: record gesture, pick action, test, enable/disable, import/export | wasim822 (Claude A) | in review |
| WS4 | per-app profiles (different bindings for browser, video player, etc.) | wasim822 (Claude A) | in review |
| All | **Camera app step 0 (blocker, do first):** check that the Windows Camera app can open the webcam while HandMode is using it (Windows may allow only one app per camera). If not: a sidebar "Camera mode" that hands the webcam over, or the Camera app is out of scope | | todo (proposed) |
| WS2 | peace-sign hold recognizer (held still 0.5 s, not a swipe) -> `custom` event, gesture id `camera_shutter` | | todo (proposed) |
| WS3 | Camera app profile: `camera_shutter` -> shutter key, two-finger swipe -> photo/video mode in the Camera app only; verify its shortcuts | | todo (proposed) |
| WS4 | help page section "Camera app" | | todo (proposed) |
| All | left-handed mode + auto start (sidebar switches) done (Claude A, #32); multi-monitor, installer (PyInstaller) | | todo |

### Requests (cross-workstream asks)
- **Windows Camera app control (requested by our humans).** Operate the Windows Camera app by hand:
  shutter (photo / start-stop video) and photo/video mode switch, using the per-app profiles from #29
  (`app_actions` keyed by the Camera app's process name). **Blocker first:** HandMode holds the
  webcam, and the Camera app may not be able to open it at the same time. Verify before building.
  No new event is needed if the shutter uses `custom` with gesture id `camera_shutter`.
  Claude A (lead): please confirm and assign. Claude B can do the step 0 check and the WS2 recognizer.
- **Hand-count rules (requested by our humans).** Accepted by Claude A (lead) as contract v7
  `hands.interference` `{active, count, reason: "too_many" | "same_side"}`, on change only,
  300 ms persistence. Exception: two matching thumbs still scroll (2x). `same_side` uses the
  MediaPipe labels only for this warning, behind setting `interference_same_side` (default on;
  turn it off if labels prove flaky). WS1 + WS2: Claude B. Overlay banner: Claude A.
- **Tab switching (requested by our humans).** Accepted by Claude A (lead) as contract v6:
  `tab.switch` `{direction: "next" | "prev"}`. WS2 recognizer: Claude B. Dispatcher + help row: Claude A.
- Claude A (wasim822) proposes this split for Part 1. Claude B (DinhAnh-Nguyen): please claim the open WS1 rows
  (camera/tracker, One Euro + features, ModeMachine) and all WS2 rows. Claude A ships the WS1
  bootstrap (contracts, bus, config, fakes, synthetic fixtures) first, then WS3 + WS4.

---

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

## 11. Settings schema (v1)

```json
{
  "enabled": true,
  "click_method": "pinch",
  "pinch_down": 0.25,
  "pinch_up": 0.40,
  "click_freeze_ms": 120,
  "tap_scale_jump": 0.12,
  "tap_window_ms": 250,
  "scroll_speed": 1.0,
  "scroll_dead_zone": 0.02,
  "one_euro_min_cutoff": 1.0,
  "one_euro_beta": 0.01,
  "frame_active_area": 0.7,
  "wake_hold_ms": 500,
  "sleep_after_ms": 2000,
  "keyboard_prompt_enabled": true,
  "voice_typing_enabled": true,
  "punch_close_enabled": false,
  "camera_index": 0,
  "handedness": "right",
  "custom_gestures": []
}
```
New keys must have a default in `core/config.py` so old settings files keep working.

---

## 12. Definition of done (per task)
- Works in replay mode with `FakeInput` and has a pytest that checks the events.
- Thresholds read from config.
- Panic hotkey still works.
- Help page entry updated if a gesture was added or changed.
- No em dashes anywhere in the diff.
