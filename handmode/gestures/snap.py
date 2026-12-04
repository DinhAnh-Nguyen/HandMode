"""Swipe-to-snap: a fast open-palm swipe snaps the window (Win + arrow)."""

from __future__ import annotations

from typing import Any

from handmode.core.contracts import GestureEvent, HandFeatures

COOLDOWN_S = 0.6  # one swipe = one snap, even if the hand slows down unevenly


class SwipeSnap:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._last_t = -1e9
        self._fast_frames = 0
        self._last_dir = ""

    def reset(self) -> list[GestureEvent]:
        self._fast_frames = 0
        self._last_dir = ""
        return []

    def update(self, f: HandFeatures) -> list[GestureEvent]:
        vx, vy = f.velocity
        direction = ""
        if f.is_open_palm and max(abs(vx), abs(vy)) >= self.cfg.get("snap_velocity", 2.5):
            if abs(vx) >= abs(vy):
                direction = "right" if vx > 0 else "left"
            else:
                direction = "down" if vy > 0 else "up"
        same = direction and direction == self._last_dir
        self._fast_frames = self._fast_frames + 1 if same else (1 if direction else 0)
        self._last_dir = direction
        # two fast frames in the same direction: a tracking glitch (out and back) is not a swipe
        if self._fast_frames < 2 or f.t - self._last_t < COOLDOWN_S:
            return []
        self._last_t = f.t
        return [GestureEvent("snap", f.t, {"direction": direction})]
