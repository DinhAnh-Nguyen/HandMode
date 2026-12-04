"""Two-hand zoom: open hands move apart = zoom in, together = zoom out.

``zoom`` data ``delta`` is in wheel units (120 = one ctrl+wheel notch), positive = in.
"""

from __future__ import annotations

import math
from typing import Any

from handmode.core.contracts import GestureEvent, HandFeatures

NOTCH_DISTANCE = 0.04  # change in hand distance (normalized) per zoom notch


class TwoHandZoom:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._anchor: float | None = None

    def reset(self) -> list[GestureEvent]:
        self._anchor = None
        return []

    def update(self, right: HandFeatures, left: HandFeatures) -> list[GestureEvent]:
        d = math.dist(right.cursor, left.cursor)
        if self._anchor is None:
            self._anchor = d
            return []
        change = d - self._anchor
        step = NOTCH_DISTANCE / max(self.cfg.get("zoom_speed", 1.0), 0.1)
        if abs(change) < max(step, self.cfg.get("zoom_dead_zone", 0.02)):
            return []
        notches = int(change / step)
        self._anchor += notches * step
        return [GestureEvent("zoom", right.t, {"delta": notches * 120})]
