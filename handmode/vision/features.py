"""Turns a raw Hand into HandFeatures (smoothed cursor, pinch, finger states...)."""

from __future__ import annotations

import math

from handmode.core.contracts import Hand, HandFeatures, Point
from handmode.vision.depth import INDEX_MCP, PINKY_MCP, WRIST, palm_scale
from handmode.vision.filters import OneEuroFilter2D

THUMB_IP, THUMB_TIP = 3, 4
INDEX_TIP = 8
# (tip, pip, mcp) for index, middle, ring, pinky
FINGER_JOINTS = ((8, 6, 5), (12, 10, 9), (16, 14, 13), (20, 18, 17))
# Margins keep "up" and "curled" apart, so a half-bent finger is neither.
# A pinch bends the index but its tip stays well past the knuckle: not curled.
UP_MARGIN = 1.10  # up: tip farther from the wrist than 1.10 x the middle joint
CURL_MARGIN = 1.15  # curled: tip closer to the wrist than 1.15 x the knuckle


def _dist(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def fingers_up(hand: Hand) -> tuple[bool, bool, bool, bool, bool]:
    """A finger is up when its tip is clearly farther from the wrist than its middle joint."""
    lm = hand.landmarks
    wrist = lm[WRIST]
    # Thumb: tip farther from the pinky base than the thumb's IP joint.
    thumb = _dist(lm[THUMB_TIP], lm[PINKY_MCP]) > _dist(lm[THUMB_IP], lm[PINKY_MCP]) * 1.1
    others = tuple(
        _dist(lm[tip], wrist) > _dist(lm[pip], wrist) * UP_MARGIN for tip, pip, _ in FINGER_JOINTS
    )
    return (thumb, others[0], others[1], others[2], others[3])


def back_facing(hand: Hand) -> float:
    """How much the back of the hand faces the camera, -1..1 (positive = back,
    negative = palm or side on). Sign of the wrist/index-knuckle/pinky-knuckle
    triangle, flipped for the other hand. A hand on the face (nose scratch, chin
    rest) scores about +0.6 to +0.85; pointing and pinching score about -0.5."""
    lm = hand.landmarks
    w, i, p = lm[WRIST], lm[INDEX_MCP], lm[PINKY_MCP]
    ax, ay, bx, by = i[0] - w[0], i[1] - w[1], p[0] - w[0], p[1] - w[1]
    norm = math.hypot(ax, ay) * math.hypot(bx, by)
    if norm == 0:
        return 0.0
    v = (ax * by - ay * bx) / norm
    return v if hand.handedness == "Right" else -v


def fingers_curled(hand: Hand) -> tuple[bool, bool, bool, bool]:
    """Index..pinky folded into the palm (tip pulled back to about the knuckle)."""
    lm = hand.landmarks
    wrist = lm[WRIST]
    c = tuple(
        _dist(lm[tip], wrist) < _dist(lm[mcp], wrist) * CURL_MARGIN for tip, _, mcp in FINGER_JOINTS
    )
    return (c[0], c[1], c[2], c[3])


def pinch_ratio(hand: Hand) -> float:
    """Thumb tip to index tip distance divided by palm width (scale invariant)."""
    lm = hand.landmarks
    width = _dist(lm[INDEX_MCP], lm[PINKY_MCP]) or 1e-6
    return _dist(lm[THUMB_TIP], lm[INDEX_TIP]) / width


class FeatureExtractor:
    """Stateful: keeps the cursor filter and previous position for velocity."""

    def __init__(
        self, min_cutoff: float = 1.0, beta: float = 0.01, cursor_anchor: str = "knuckle"
    ) -> None:
        self.cursor_anchor = cursor_anchor  # "knuckle" (index MCP) or "tip"; may change live
        self._filter = OneEuroFilter2D(min_cutoff, beta)
        self._prev: tuple[float, Point] | None = None

    def reset(self) -> None:
        self._filter.reset()
        self._prev = None

    def __call__(self, hand: Hand, t: float) -> HandFeatures:
        tip = hand.landmarks[INDEX_TIP]
        raw: Point = (tip[0], tip[1])
        anchor = hand.landmarks[INDEX_MCP] if self.cursor_anchor == "knuckle" else tip
        cursor = self._filter((anchor[0], anchor[1]), t)
        # velocity from the raw tip: the smoothed cursor lags, and swipes need real speed
        velocity: Point = (0.0, 0.0)
        if self._prev is not None and t > self._prev[0]:
            dt = t - self._prev[0]
            velocity = ((raw[0] - self._prev[1][0]) / dt, (raw[1] - self._prev[1][1]) / dt)
        self._prev = (t, raw)

        up = fingers_up(hand)
        return HandFeatures(
            t=t,
            cursor=cursor,
            pinch=pinch_ratio(hand),
            palm_scale=palm_scale(hand),
            fingers_up=up,
            is_fist=all(fingers_curled(hand)),
            is_open_palm=all(up),
            velocity=velocity,
        )
