"""Gesture list shown in the Help page. Keep in sync with AGENTS.md section 8
(and the Part 1 decisions in PR #2). Plain data, no Qt, so it is easy to test."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GestureInfo:
    name: str
    how: str
    does: str
    part: int
    available: bool = True


GESTURES: list[GestureInfo] = [
    GestureInfo(
        "Enable / disable",
        "Sidebar toggle or Ctrl+Alt+G (panic key)",
        "Turns gesture mode on or off",
        1,
    ),
    GestureInfo(
        "Point", "Index finger up, other fingers curled", "Mouse cursor follows your fingertip", 1
    ),
    GestureInfo("Pinch click", "Touch thumb and index tips, then release", "Left click", 1),
    GestureInfo("Pinch drag", "Hold the pinch for longer than 0.3 s and move", "Click and drag", 1),
    GestureInfo("Right click", "Touch thumb and middle finger tips", "Right click", 1),
    GestureInfo("Scroll", "Make a fist and move it up or down", "Scrolls the page", 1),
    GestureInfo(
        "Punch",
        "Push a fist quickly toward the screen",
        "Closes the tab (Ctrl+W). Open your hand within 0.3 s to cancel",
        1,
    ),
    GestureInfo("Double punch", "Two punches in a row", "Closes the window (Alt+F4)", 1),
    GestureInfo(
        "Zoom", "Two open hands, move them apart or together", "Zoom in / out (Ctrl+wheel)", 1
    ),
    GestureInfo(
        "Rock on", "Index and pinky up (right hand)", "Shows / hides the on-screen keyboard", 1
    ),
    GestureInfo(
        "Tap click", "Tap toward the screen like a touchscreen", "Left click", 2, available=False
    ),
    GestureInfo(
        "Scrub",
        "Thumb out pointing left or right",
        "Seek video (speeds up while held)",
        2,
        available=False,
    ),
    GestureInfo("Snap window", "Fast open-palm swipe", "Win+Arrow window snap", 2, available=False),
    GestureInfo(
        "Custom gestures",
        "Record your own in the Keybinds tab",
        "Any shortcut you choose",
        3,
        available=False,
    ),
]
