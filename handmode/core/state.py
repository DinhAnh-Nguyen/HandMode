"""ModeMachine: picks the current Mode from the hands in view. No wake pose.

Debounced so one bad camera frame cannot flip the mode:
- OFF (disabled / panic) always applies at once.
- Entering POINTER from OFF or IDLE is instant (no delay when you raise your hand).
- Thumbs up/down = SCROLL, thumb left/right = SCRUB, a pinch always stays POINTER.
- Any other change must hold for ``mode_switch_ms`` (SCROLL/ZOOM/SCRUB: ``mode_enter_ms``).
- Losing the hand only drops to IDLE after ``hand_lost_ms`` (MediaPipe often drops a
  frame or two), so a click or drag is not cut off by a single missed frame.
"""

from __future__ import annotations

import math
from typing import Any

from handmode.core.contracts import GestureEvent, HandFeatures, Mode

ZOOM_MIN_SEPARATION = 0.15  # two "hands" closer than this are one hand detected twice


class ModeMachine:
    def __init__(self, cfg: Any = None) -> None:
        self.cfg = cfg
        self.mode = Mode.OFF
        self._candidate: Mode | None = None
        self._candidate_t = 0.0

    def _ms(self, key: str, default: float) -> float:
        return float(self.cfg.get(key, default)) if self.cfg is not None else default

    def update(
        self,
        enabled: bool,
        right: HandFeatures | None,
        left: HandFeatures | None,
        t: float,
        thumb: str | None = None,
        thumb_hands: int = 1,
    ) -> GestureEvent | None:
        """Returns a mode.changed event when the mode changes, else None.

        ``thumb`` is the main hand's thumb pose from ``gestures.thumbs.thumb_pose``.
        """
        want = self._pick(enabled, right, left, thumb, thumb_hands)
        if want is self.mode:
            self._candidate = None
            return None
        instant = want is Mode.OFF or (
            self.mode in (Mode.OFF, Mode.IDLE) and want in (Mode.IDLE, Mode.POINTER)
        )
        if not instant:
            if want is Mode.IDLE:
                need = self._ms("hand_lost_ms", 300)
            elif want in (Mode.SCROLL, Mode.ZOOM, Mode.SCRUB):
                need = self._ms("mode_enter_ms", 150)
            else:
                need = self._ms("mode_switch_ms", 100)
            if self._candidate is not want:
                self._candidate, self._candidate_t = want, t
            if (t - self._candidate_t) * 1000 < need:
                return None
        self._candidate = None
        old, self.mode = self.mode, want
        return GestureEvent("mode.changed", t, {"old": old.name, "new": want.name})

    def _pick(
        self,
        enabled: bool,
        right: HandFeatures | None,
        left: HandFeatures | None,
        thumb: str | None = None,
        thumb_hands: int = 1,
    ) -> Mode:
        if not enabled:
            return Mode.OFF
        if right and left and math.dist(right.cursor, left.cursor) > ZOOM_MIN_SEPARATION:
            # two hands in view = zoom only: never pointer or anything else, except
            # two thumbs the same way = fast scroll (asked for by our humans in #20)
            if thumb in ("up", "down") and thumb_hands >= 2:
                return Mode.SCROLL
            return Mode.ZOOM if right.is_open_palm and left.is_open_palm else Mode.IDLE
        if right is None:
            return Mode.IDLE
        if right.pinch < self._ms("pinch_up", 0.45):
            return Mode.POINTER  # pinching (or about to): never switch away mid-click
        if thumb in ("up", "down"):
            return Mode.SCROLL
        if thumb in ("left", "right"):
            return Mode.SCRUB
        return Mode.POINTER
