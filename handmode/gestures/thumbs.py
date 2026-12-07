"""Thumb poses: thumbs up / down (scroll) and thumb left / right (scrub).

A thumb pose = the four fingers folded and the thumb sticking out, **away from the
index finger**. That last check is what keeps a pinch (thumb touching the index tip)
from ever being read as a thumb pose, even when the camera sees the pinching index
finger as folded.
"""

from __future__ import annotations

import math

from handmode.core.contracts import Hand
from handmode.vision.features import fingers_curled

WRIST, THUMB_MCP, THUMB_TIP, INDEX_MCP, INDEX_TIP, PINKY_MCP = 0, 2, 4, 5, 8, 17
INDEX_CURL = 1.0  # index tip / knuckle distance from the wrist must be below this
THUMB_AWAY = 0.75  # thumb tip to index tip, in palm widths (a pinch is about 0.3 or less)
MIN_THUMB_LEN = 0.45  # thumb MCP to tip, in palm widths
AXIS_RATIO = 1.2  # how much more vertical than horizontal (or the reverse) it must be


def _d(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def thumb_pose(hand: Hand, index_curl: float = INDEX_CURL) -> str | None:
    """ "up", "down", "left", "right" or None. Image coords: y grows downward."""
    lm = hand.landmarks
    width = _d(lm[INDEX_MCP], lm[PINKY_MCP]) or 1e-6
    if _d(lm[THUMB_TIP], lm[INDEX_TIP]) / width < THUMB_AWAY:
        return None  # thumb near the index tip: pinching, not a thumb pose
    if _d(lm[THUMB_TIP], lm[THUMB_MCP]) / width < MIN_THUMB_LEN:
        return None  # thumb tucked in
    if not all(fingers_curled(hand)):
        return None
    if _d(lm[INDEX_TIP], lm[0]) >= _d(lm[INDEX_MCP], lm[0]) * index_curl:
        return None  # index only half closed (a loose pinch): not a thumb pose
    dx = lm[THUMB_TIP][0] - lm[THUMB_MCP][0]
    dy = lm[THUMB_TIP][1] - lm[THUMB_MCP][1]
    if abs(dy) > abs(dx) * AXIS_RATIO:
        return "up" if dy < 0 else "down"
    if abs(dx) > abs(dy) * AXIS_RATIO:
        return "right" if dx > 0 else "left"
    return None  # diagonal: ambiguous, do nothing
