"""Gesture list shown on the Gestures page. Keep in sync with AGENTS.md section 8
(and the Part 1 decisions in PR #2). Plain data, no Qt, so it is easy to test.

pose: open | point | peace | fist | thumb | thumbs_up | rock | pinch | pinch_mid | keys
motion: none | follow | updown | toward | apart | leftright | swipe | double | release
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GestureInfo:
    name: str
    how: str
    does: str
    part: int
    available: bool = True
    pose: str = "open"
    motion: str = "none"
    hands: int = 1


GESTURES: list[GestureInfo] = [
    GestureInfo(
        "On / off",
        "Sidebar toggle, or press Ctrl+Alt+G at any time",
        "Turns gesture mode on or off. Ctrl+Alt+G always works as a panic key",
        1,
        pose="keys",
    ),
    GestureInfo(
        "Point",
        "Index finger up, other fingers curled",
        "The mouse cursor follows your fingertip",
        1,
        pose="point",
        motion="follow",
    ),
    GestureInfo(
        "Pinch click",
        "Touch thumb and index tips together, then let go",
        "Left click where you are pointing (a click unless you hold 0.6 s and move)",
        1,
        pose="pinch",
        motion="release",
    ),
    GestureInfo(
        "Pinch drag",
        "Hold the pinch for more than 0.6 s, then move",
        "Click and drag (move windows, select text)",
        1,
        pose="pinch",
        motion="follow",
    ),
    GestureInfo(
        "Typing helper",
        "Pinch on any text box",
        "A bubble offers the touch Keyboard or Voice typing (Win+H) right next to it",
        2,
        pose="pinch",
    ),
    GestureInfo(
        "Tap click",
        "Push your pointing finger toward the screen and back, like tapping a touchscreen",
        "Left click. Pick Pinch, Tap or Both in the sidebar",
        1,
        pose="point",
        motion="toward",
    ),
    GestureInfo(
        "Right click",
        "Touch thumb and middle finger tips",
        "Right click (context menu)",
        1,
        pose="pinch_mid",
    ),
    GestureInfo(
        "Scroll",
        "Thumbs up to scroll up, thumbs down to scroll down (either hand, index curled)",
        "Scrolls while held and speeds up. Both thumbs the same way = twice as fast",
        1,
        pose="thumbs_up",
        motion="updown",
    ),
    GestureInfo(
        "Punch",
        "Push a fist quickly toward the screen",
        "Closes the tab (Ctrl+W) or the window (Alt+F4), pick in the sidebar. "
        "Open your hand within 0.3 s to cancel",
        1,
        pose="fist",
        motion="toward",
    ),
    GestureInfo(
        "Double punch",
        "Two quick punches in a row",
        "Closes the window (Alt+F4)",
        1,
        pose="fist",
        motion="double",
    ),
    GestureInfo(
        "Zoom",
        "Two open hands: move them apart or together",
        "Zoom in / out (Ctrl + mouse wheel)",
        1,
        pose="open",
        motion="apart",
        hands=2,
    ),
    GestureInfo(
        "Rock on",
        "Index and pinky up (right hand)",
        "Shows or hides the on-screen touch keyboard",
        1,
        pose="rock",
    ),
    GestureInfo(
        "Scrub",
        "Thumb out, pointing left or right",
        "Seek video, speeds up while held",
        2,
        pose="thumb",
        motion="leftright",
    ),
    GestureInfo(
        "Snap window",
        "Fast open-palm swipe",
        "Snap the window (Win + arrow)",
        2,
        pose="open",
        motion="swipe",
    ),
    GestureInfo(
        "Switch tab (browser tabs, not windows)",
        "Index and middle finger up, swipe left or right",
        "Next or previous tab inside the current app (Ctrl+Tab / Ctrl+Shift+Tab). "
        "Does not switch between apps or windows (that is Alt+Tab)",
        2,
        available=True,
        pose="peace",
        motion="swipe",
    ),
    GestureInfo(
        "Custom gestures",
        "Record your own in the Keybinds tab",
        "Any shortcut you choose",
        3,
        available=False,
        pose="open",
    ),
]
