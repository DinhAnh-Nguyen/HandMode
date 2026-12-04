"""Pointer + pinch click: cursor follows the index tip, pinch = left button.

On pinch start the cursor freezes at where it was ``click_freeze_ms`` ago (the
pinch itself drags the fingertip). Holding the pinch past ``drag_hold_ms``
unfreezes it so you can drag.
"""

from __future__ import annotations

from collections import deque
from typing import Any

from handmode.core.contracts import GestureEvent, HandFeatures, Point


def map_to_screen(p: Point, active_area: float) -> Point:
    """Map the center ``active_area`` fraction of the frame onto the full 0..1 range."""
    margin = (1.0 - active_area) / 2.0
    x = (p[0] - margin) / active_area
    y = (p[1] - margin) / active_area
    return (min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))


class PointerClick:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._history: deque[tuple[float, Point]] = deque(maxlen=60)
        self._down = False
        self._down_t = 0.0
        self._frozen: Point | None = None
        self._last_up_t = -1e9

    def reset(self) -> list[GestureEvent]:
        """Call when the hand is lost or the mode changes: never leave the button held."""
        events: list[GestureEvent] = []
        if self._down:
            pos = self._frozen or (self._history[-1][1] if self._history else (0.5, 0.5))
            events.append(
                GestureEvent(
                    "click.up", self._down_t, {"x": pos[0], "y": pos[1], "method": "pinch"}
                )
            )
        self._down = False
        self._frozen = None
        self._history.clear()
        return events

    def _past_position(self, t: float, age_s: float) -> Point:
        target = t - age_s
        for ts, pos in reversed(self._history):
            if ts <= target:
                return pos
        return self._history[0][1]

    def update(self, f: HandFeatures) -> list[GestureEvent]:
        cfg = self.cfg
        pos = map_to_screen(f.cursor, cfg.get("frame_active_area", 0.7))
        self._history.append((f.t, pos))
        events: list[GestureEvent] = []
        method = cfg.get("click_method", "pinch")
        pinch_enabled = method in ("pinch", "both")

        if pinch_enabled and not self._down and f.pinch < cfg.get("pinch_down", 0.25):
            if (f.t - self._last_up_t) * 1000 >= cfg.get("click_debounce_ms", 150):
                self._down = True
                self._down_t = f.t
                self._frozen = self._past_position(f.t, cfg.get("click_freeze_ms", 120) / 1000)
                fx, fy = self._frozen
                events.append(GestureEvent("cursor.move", f.t, {"x": fx, "y": fy}))
                events.append(
                    GestureEvent("click.down", f.t, {"x": fx, "y": fy, "method": "pinch"})
                )
                return events
        elif self._down and f.pinch > cfg.get("pinch_up", 0.40):
            up = self._frozen or pos
            self._down = False
            self._frozen = None
            self._last_up_t = f.t
            events.append(
                GestureEvent("click.up", f.t, {"x": up[0], "y": up[1], "method": "pinch"})
            )
            return events

        if self._down and self._frozen is not None:
            if (f.t - self._down_t) * 1000 < cfg.get("drag_hold_ms", 300):
                return events  # still frozen: a click, not a drag yet
            self._frozen = None  # drag: cursor follows again
        events.append(GestureEvent("cursor.move", f.t, {"x": pos[0], "y": pos[1]}))
        return events
