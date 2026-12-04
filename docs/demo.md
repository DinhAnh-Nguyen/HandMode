# HandMode demo script

## Setup (once per laptop)

```
pip install -e .[dev]
python -m handmode --fake-input --print   # first run downloads the hand model (about 8 MB)
```

Use a well-lit room with the webcam at face height, and keep your hand 40 to 70 cm from the camera.

## Safety

- **`Ctrl+Alt+G` turns gesture mode off at any time.** It also cancels a pending punch close.
- Do a dry run with `--fake-input --print` first: gestures print events and nothing moves.
- Punch-to-close is **off by default**. Turn it on in the sidebar only after the dry run.

## Gestures (right hand unless noted)

| Gesture | What it does |
|---|---|
| Index finger up, move it | Move the cursor (the middle 70% of the camera view covers the whole screen) |
| Pinch thumb + index | Left click. Keep holding more than 0.3 s to drag |
| Push your pointing hand toward the screen (tap) | Left click, like a touchscreen (sidebar: click method `tap` or `both`) |
| Thumbs up / thumbs down, either hand (other fingers folded) | Scroll up / down while held, speeding up. Two thumbs the same way = 2x speed |
| Both hands open, move apart / together | Zoom in / out (Ctrl + wheel) |
| Punch at the camera | Close tab (`Ctrl+W`). Punch twice = close window (`Alt+F4`). Open your hand within 0.3 s to cancel |
| Rock on (index + pinky up) | Show / hide the touch keyboard |
| Thumb pointing left / right, other fingers curled | Scrub video (left / right arrow, speeds up from 2 to 10 per second over 2 s) |
| Open palm, fast swipe left / right / up / down | Snap the window (Win + arrow) |
| Fist pulled back fast toward you | Reopen the last closed tab (`Ctrl+Shift+T`). Not counted within 1.5 s after a punch |

## 3-minute demo

1. `python -m handmode` and show the sidebar docked on the right.
2. Point and move the cursor around. Pinch to open a browser tab.
3. Pinch-and-hold to drag a window.
4. Thumbs up / thumbs down: scroll a long web page up and down.
5. Two open hands: zoom the page in and out.
6. Click a search box, make the rock-on sign, then type a word with pinch on the touch keyboard. Rock on again to hide it.
7. Switch the click method to `tap` in the sidebar and tap a link.
8. Turn on punch-to-close in the sidebar, then punch to close the tab. Open your hand mid-punch once to show the cancel.
9. Play a YouTube video: thumb right to scrub forward, thumb left to go back.
10. Swipe an open palm left to snap the window to half the screen.
11. Pull your fist back to reopen the tab closed in step 8.
12. Press `Ctrl+Alt+G` and show that everything stops.

## Live tuning (Settings panel, saved to `%APPDATA%/HandMode/settings.json`)

| Symptom | Setting | Direction |
|---|---|---|
| Cursor shaky when still | `one_euro_min_cutoff` | lower (0.5) |
| Cursor lags fast moves | `one_euro_beta` | higher (0.05) |
| Pinch fires too easily / misses | `pinch_down` / `pinch_up` | lower / raise |
| Tap fires while just pointing | `tap_scale_jump` | higher (0.18) |
| Punch misses | `punch_scale_jump` | lower (0.18) |
| Snap fires while just moving the cursor | `snap_velocity` | higher (3.5) |
| Scroll too fast | `scroll_speed` | lower |
| Can't reach the screen edges | `frame_active_area` | lower (0.6) |
