"""Fist scroll: move the fist up/down, the page scrolls with it.

``scroll`` data ``dy`` is in Windows wheel units (120 = one notch), positive = up.
"""

from __future__ import annotations

from typing import Any

from handmode.core.contracts import GestureEvent, HandFeatures

WHEEL_UNITS_PER_FRAME_HEIGHT = 2400  # moving the fist the full frame height = 20 notches


class FistScroll:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._prev_y: float | None = None
        self._acc = 0.0

    def reset(self) -> list[GestureEvent]:
        self._prev_y = None
        self._acc = 0.0
        return []

    def update(self, f: HandFeatures) -> list[GestureEvent]:
        y = f.cursor[1]
        if self._prev_y is None:
            self._prev_y = y
            return []
        self._acc += self._prev_y - y  # hand moving up (y shrinking) scrolls up
        self._prev_y = y
        if abs(self._acc) < self.cfg.get("scroll_dead_zone", 0.02):
            return []
        dy = int(self._acc * WHEEL_UNITS_PER_FRAME_HEIGHT * self.cfg.get("scroll_speed", 1.0))
        self._acc = 0.0
        return [GestureEvent("scroll", f.t, {"dy": dy})] if dy else []
