"""Rock-on (index + pinky up, middle + ring down) toggles the on-screen keyboard."""

from __future__ import annotations

from typing import Any

from handmode.core.contracts import GestureEvent, HandFeatures

LOCKOUT_S = 1.0
HOLD_S = 0.25  # must hold the pose this long (stops accidental toggles)


def is_rock_on(f: HandFeatures) -> bool:
    _, index, middle, ring, pinky = f.fingers_up
    return index and pinky and not middle and not ring


class RockOn:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._armed = True
        self._last_t = -1e9
        self._since: float | None = None

    def reset(self) -> list[GestureEvent]:
        self._armed = True
        self._since = None
        return []

    def update(self, f: HandFeatures) -> list[GestureEvent]:
        if not self.cfg.get("rock_on_keyboard_enabled", True):
            return []
        if not is_rock_on(f):
            self._armed = True
            self._since = None
            return []
        if self._since is None:
            self._since = f.t
        if f.t - self._since < HOLD_S:
            return []
        if not self._armed or f.t - self._last_t < LOCKOUT_S:
            return []
        self._armed = False
        self._last_t = f.t
        return [GestureEvent("keyboard.toggle", f.t, {})]
