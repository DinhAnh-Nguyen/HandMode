<!-- Moved from AGENTS.md section 9. AGENTS.md keeps a pointer here. -->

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
