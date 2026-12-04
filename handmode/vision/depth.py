"""Depth proxy for a plain webcam: the hand looks bigger as it gets closer."""

from __future__ import annotations

import math

from handmode.core.contracts import Hand

WRIST, INDEX_MCP, MIDDLE_MCP, PINKY_MCP = 0, 5, 9, 17


def _dist(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def palm_scale(hand: Hand) -> float:
    """Average of wrist->middle MCP and index MCP->pinky MCP (normalized units)."""
    lm = hand.landmarks
    return (_dist(lm[WRIST], lm[MIDDLE_MCP]) + _dist(lm[INDEX_MCP], lm[PINKY_MCP])) / 2.0


class PalmScaleDepth:
    """DepthProvider for Part 1. Larger value = hand closer to the screen."""

    def closeness(self, hand: Hand, frame_t: float) -> float:
        return palm_scale(hand)
