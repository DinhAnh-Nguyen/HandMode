"""Punch to close: a fist whose palm scale jumps fast (hand moving at the camera).

Single punch = close a tab (or the window, setting ``punch_target``); a second punch
while one is pending = close the window.
Fist pulled back fast (palm scale drops) within ``UNDO_WINDOW_S`` of a close =
``close.undo`` (reopen the tab). Outside that window pulling back does nothing,
so moving a fist around while scrolling never reopens tabs.
An open palm during the ``punch_cancel_ms`` window cancels.
"""

from __future__ import annotations

from collections import deque
from typing import Any

from handmode.core.contracts import GestureEvent, HandFeatures

COOLDOWN_S = 0.25  # one physical punch must not count twice
UNDO_BLOCK_S = 1.5  # pulling the fist back right after a punch is not an undo
UNDO_WINDOW_S = 10.0  # undo is only offered for this long after a close


class Punch:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._scales: deque[tuple[float, float]] = deque(maxlen=30)
        self._pending: str | None = None
        self._pending_t = 0.0
        self._last_punch_t = -1e9
        self._last_close_t = -1e9

    def reset(self) -> list[GestureEvent]:
        self._scales.clear()
        return []  # a pending close survives losing the hand for a moment

    def cancel(self, t: float) -> list[GestureEvent]:
        """Drop a pending close (used when gesture mode turns OFF)."""
        if not self._pending:
            return []
        target, self._pending = self._pending, None
        return [GestureEvent("close.cancel", t, {"target": target})]

    def tick(self, t: float) -> list[GestureEvent]:
        """Call every frame, even with no hand, so a pending close confirms on time."""
        if self._pending and (t - self._pending_t) * 1000 >= self.cfg.get("punch_cancel_ms", 500):
            target, self._pending = self._pending, None
            self._last_close_t = t
            return [GestureEvent("close.confirm", t, {"target": target})]
        return []

    def update(self, f: HandFeatures) -> list[GestureEvent]:
        if not self.cfg.get("punch_close_enabled", True):
            return []
        if self._pending and f.is_open_palm:
            target, self._pending = self._pending, None
            return [GestureEvent("close.cancel", f.t, {"target": target})]

        window = self.cfg.get("punch_window_ms", 200) / 1000
        self._scales.append((f.t, f.palm_scale))
        while self._scales and f.t - self._scales[0][0] > window:
            self._scales.popleft()
        if not f.is_fist or f.t - self._last_punch_t < COOLDOWN_S:
            return []
        jump = self.cfg.get("punch_scale_jump", 0.25)
        high = max(s for _, s in self._scales)
        undo_ok = (
            not self._pending
            and f.t - self._last_punch_t >= UNDO_BLOCK_S
            and f.t - self._last_close_t <= UNDO_WINDOW_S
        )
        if undo_ok and high > 0 and 1.0 - f.palm_scale / high >= jump / (1 + jump):
            self._last_punch_t = f.t  # reuse the cooldown so one pull = one undo
            self._last_close_t = -1e9  # one close, one undo
            self._scales.clear()
            return [GestureEvent("close.undo", f.t, {})]
        low = min(s for _, s in self._scales)
        if low <= 0 or f.palm_scale / low - 1.0 < jump:
            return []

        self._last_punch_t = f.t
        self._scales.clear()
        first = "window" if self.cfg.get("punch_target", "tab") == "window" else "tab"
        target = "window" if self._pending else first
        self._pending, self._pending_t = target, f.t
        return [GestureEvent("close.pending", f.t, {"target": target})]
