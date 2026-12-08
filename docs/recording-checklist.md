# Gesture recording checklist

Use this to capture real-world cases for tuning (spec #48). Recordings and logs stay on
your machine; nothing is sent anywhere.

## Setup

1. Set `"gesture_debug_log": true` in `%APPDATA%/HandMode/settings.json` (default is off).
2. Record with `python tools/record.py <name>` so each case can be replayed later.
3. The log lines (event, mode, finger states, pinch, palm scale, thumb pose) are written to
   `%APPDATA%/HandMode/handmode.log`, logger `handmode.gesture_debug`.

## Cases to record (about 10 s each)

- [ ] Pinch clicks on small targets (icons, close buttons, links), 10 clicks
- [ ] Thumbs up and thumbs down scroll, each hand
- [ ] Punch to close (with and without cancelling), plus a double punch
- [ ] Peace sign swipe left and right (tab switch)
- [ ] Nose scratch (must not fire anything)
- [ ] Chin rest (must not fire anything)
- [ ] Second person walking in and out of view (interference warning, nothing fires)

## After recording

Note any missed or false events next to the matching log lines and attach them to the issue.
Turn `gesture_debug_log` back off when done.
