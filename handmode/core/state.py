"""ModeMachine: picks the current Mode from the hands in view. No wake pose, no delays."""

from __future__ import annotations

from handmode.core.contracts import GestureEvent, HandFeatures, Mode


class ModeMachine:
    def __init__(self) -> None:
        self.mode = Mode.OFF

    def update(
        self,
        enabled: bool,
        right: HandFeatures | None,
        left: HandFeatures | None,
        t: float,
    ) -> GestureEvent | None:
        """Returns a mode.changed event when the mode changes, else None."""
        new = self._pick(enabled, right, left)
        if new is self.mode:
            return None
        old, self.mode = self.mode, new
        return GestureEvent("mode.changed", t, {"old": old.name, "new": new.name})

    def _pick(self, enabled: bool, right: HandFeatures | None, left: HandFeatures | None) -> Mode:
        if not enabled:
            return Mode.OFF
        if right and left and right.is_open_palm and left.is_open_palm:
            return Mode.ZOOM
        if right is None:
            return Mode.IDLE
        if right.fingers_up == (True, False, False, False, False):
            return Mode.SCRUB  # thumb out, rest curled (checked before fist)
        if right.is_fist:
            return Mode.SCROLL
        return Mode.POINTER
