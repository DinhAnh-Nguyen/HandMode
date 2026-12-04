"""Scrub: thumb pointing left/right (other fingers curled) repeats left/right keys.

Fires at once when the pose starts (no delay), then repeats with a rate that
ramps from ``scrub_min_hz`` to ``scrub_max_hz`` over ``scrub_ramp_s``.
"""

from __future__ import annotations

from typing import Any

from handmode.core.contracts import GestureEvent, Hand

WRIST, THUMB_MCP, THUMB_TIP = 0, 2, 4


def thumb_direction(hand: Hand, min_reach: float = 0.06) -> int:
    """+1 thumb points right, -1 left, 0 neither (thumbs-up or too short)."""
    lm = hand.landmarks
    dx = lm[THUMB_TIP][0] - lm[THUMB_MCP][0]
    dy = lm[THUMB_TIP][1] - lm[THUMB_MCP][1]
    if abs(dx) < abs(dy) * 1.2:  # mostly vertical: a thumbs-up, not a scrub
        return 0
    reach = lm[THUMB_TIP][0] - lm[WRIST][0]
    if abs(reach) < min_reach:
        return 0
    return 1 if reach > 0 else -1


class Scrub:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._dir = 0
        self._start_t = 0.0
        self._next_t = 0.0

    def reset(self) -> list[GestureEvent]:
        self._dir = 0
        return []

    def rate_hz(self, held_s: float) -> float:
        lo = self.cfg.get("scrub_min_hz", 2.0)
        hi = self.cfg.get("scrub_max_hz", 10.0)
        ramp = max(self.cfg.get("scrub_ramp_s", 2.0), 1e-3)
        return lo + (hi - lo) * min(held_s / ramp, 1.0)

    def update(self, hand: Hand, t: float) -> list[GestureEvent]:
        direction = thumb_direction(hand)
        if direction == 0:
            self._dir = 0
            return []
        if direction != self._dir:  # new pose or flipped: fire now, restart the ramp
            self._dir, self._start_t, self._next_t = direction, t, t
        if t < self._next_t:
            return []
        rate = self.rate_hz(t - self._start_t)
        self._next_t = max(self._next_t + 1.0 / rate, t)
        return [GestureEvent("scrub", t, {"direction": direction, "rate_hz": round(rate, 2)})]
