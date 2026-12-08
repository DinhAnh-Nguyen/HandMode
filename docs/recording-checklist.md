# Gesture recording checklist

Use this to capture real-world cases for tuning (spec #48). Recordings and logs stay on
your machine; nothing is sent anywhere.

## Setup

1. Set `"gesture_debug_log": true` in `%APPDATA%/HandMode/settings.json` (default is off).
2. Close HandMode (it holds the camera) and light your face. From the repo root run:

   ```
   python -m tools.record --phases punch peace_swipe thumbs nose_scratch chin_rest face_pinch pinch --out recordings
   ```

   Each phase counts down 3 s, then shows the prompt while recording. `q` or `Esc` stops;
   finished phases stay saved as `recordings/real_<phase>.jsonl` (replay with `FakeTracker`).
3. The log lines (event, mode, finger states, pinch, palm scale, thumb pose) are written to
   `%APPDATA%/HandMode/handmode.log`, logger `handmode.gesture_debug`.

## Cases to record (about 10 s each)

- [ ] Pinch clicks on small targets (icons, close buttons, links), 10 clicks
- [ ] Thumbs up and thumbs down scroll, each hand
- [ ] Punch to close (with and without cancelling), plus a double punch
- [ ] Peace sign swipe left and right (tab switch)
- [ ] Nose scratch (must not fire anything)
- [ ] Chin rest (must not fire anything)
- [ ] Pinch with the hand in front of your face, palm side to the camera (must click)
- [ ] Second person walking in and out of view (interference warning, nothing fires)

## After recording

Note any missed or false events next to the matching log lines and attach them to the issue.
Turn `gesture_debug_log` back off when done.
