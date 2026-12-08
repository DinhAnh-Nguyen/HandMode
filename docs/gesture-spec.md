<!-- Moved from AGENTS.md section 8. AGENTS.md keeps a pointer here. -->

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
| Switch tab | two fingers up (index + middle, others curled), swipe left/right: fingertips travel `tab_swipe_distance` (0.12 frame widths) sideways within `tab_swipe_window_ms` (300 ms), 0.5 s cooldown; also works at face height | right = `ctrl+tab` (next), left = `ctrl+shift+tab` (previous). Works in browsers, editors, Explorer. Tabs inside the focused app only, never app/window switching (`alt+tab`) | 2 |
| Camera app (Windows Camera in front) | per-app profile for the Windows Camera app (process name to verify, likely `WindowsCamera.exe`). Proposed: **peace sign held still 0.5 s** = shutter (take photo / start-stop video), **two-finger swipe** = switch photo/video mode (instead of switching tabs). Pointer + pinch keep working for its on-screen buttons | shutter = `space` (verify); mode switch = the Camera app's own shortcut (verify, otherwise click its mode button) | 3 |
| Text box focus | UIA focus event on Edit/Document control | bubble with two buttons: Keyboard (Windows touch keyboard) and Voice (`win+h`) | 2 |
| Custom gestures | user-recorded pose or motion | user-chosen key combo or macro | 3 |

Click debounce: ignore a second click within 150 ms unless it is a double click
(two clicks within 400 ms within 10 px). No pinch click within `pinch_after_fist_ms`
(250 ms) of a fist: a fist flickers open for a frame mid-punch.

Face zone: a hand within `face_zone_radius` (0.17) of the face with the back of the hand
toward the camera (`face_zone_back_facing` 0.2) only moves the cursor, so a nose scratch or
chin rest fires nothing. Pinching in front of the face shows the palm side and still clicks,
so buttons at the top of the screen work. Thumbs and the peace sign are always allowed.

---
