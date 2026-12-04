"""Thumb scroll: thumbs up scrolls up, thumbs down scrolls down.

Works with either hand; two thumbs pointing the same way scroll twice as fast.
Scrolls one notch at once when the pose starts, then keeps scrolling while held,
speeding up from ``scroll_min_notches_s`` to ``scroll_max_notches_s`` over
``scroll_ramp_s`` (times ``scroll_speed``).

``scroll`` data ``dy`` is in Windows wheel units (120 = one notch), positive = up.
"""

from __future__ import annotations

from typing import Any

from handmode.core.contracts import GestureEvent

NOTCH = 120


class ThumbScroll:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._dir = 0
        self._start_t = 0.0
        self._last_t = 0.0
        self._acc = 0.0

    def reset(self) -> list[GestureEvent]:
        self._dir = 0
        self._acc = 0.0
        return []

    def rate(self, held_s: float) -> float:
        """Notches per second after holding for ``held_s``."""
        lo = float(self.cfg.get("scroll_min_notches_s", 3.0))
        hi = float(self.cfg.get("scroll_max_notches_s", 18.0))
        ramp = max(float(self.cfg.get("scroll_ramp_s", 1.5)), 1e-3)
        speed = float(self.cfg.get("scroll_speed", 1.0))
        return (lo + (hi - lo) * min(held_s / ramp, 1.0)) * speed

    def update(self, direction: str | None, t: float, hands: int = 1) -> list[GestureEvent]:
        """``hands``: how many hands show the thumb (2 = double speed)."""
        sign = {"up": 1, "down": -1}.get(direction or "", 0)
        if sign == 0:
            self.reset()
            return []
        if sign != self._dir:  # new pose: one notch right away, restart the ramp
            self._dir, self._start_t, self._last_t, self._acc = sign, t, t, 0.0
            return [GestureEvent("scroll", t, {"dy": sign * NOTCH})]
        dt = max(t - self._last_t, 0.0)
        self._last_t = t
        self._acc += self.rate(t - self._start_t) * NOTCH * dt * max(1, min(hands, 2))
        whole = int(self._acc)
        if whole <= 0:
            return []
        self._acc -= whole
        return [GestureEvent("scroll", t, {"dy": sign * whole})]
