"""Pointer + click: cursor follows the index tip; pinch or tap = left button.

Pinch: thumb + index together. On pinch start the cursor freezes where it was
``click_freeze_ms`` ago (the pinch itself drags the fingertip). Holding the
pinch is always a click until ``click_max_hold_ms``; after that it becomes a drag
only once the hand moved more than ``drag_move_threshold`` (fraction of the frame).

Tap: push the pointing hand toward the screen, like touching a touchscreen.
Palm scale rising more than ``tap_scale_jump`` within ``tap_window_ms`` presses;
pulling back releases. The click lands where the cursor was before the push.
``click_method`` picks "pinch", "tap" or "both".
"""

from __future__ import annotations

from collections import deque
from typing import Any

from handmode.core.config import DEFAULTS
from handmode.core.contracts import GestureEvent, HandFeatures, Point

TAP_MAX_HOLD_S = 0.8  # a tap that never pulls back still releases


def map_to_screen(p: Point, active_area: float) -> Point:
    """Map the center ``active_area`` fraction of the frame onto the full 0..1 range."""
    margin = (1.0 - active_area) / 2.0
    x = (p[0] - margin) / active_area
    y = (p[1] - margin) / active_area
    return (min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))


class PointerClick:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._history: deque[tuple[float, Point, float]] = deque(maxlen=60)  # t, pos, scale
        self._method: str | None = None  # "pinch" | "tap" while the button is held
        self._down_t = 0.0
        self._down_scale = 0.0  # tap: palm scale before the push
        self._frozen: Point | None = None
        self._last_pos: Point | None = None  # last cursor we sent (for steadying)
        self._last_up_t = -1e9
        self._last_fist_t = -1e9

    # helpers -----------------------------------------------------------
    def _event(self, name: str, t: float, pos: Point) -> GestureEvent:
        return GestureEvent(name, t, {"x": pos[0], "y": pos[1], "method": self._method})

    def _press(self, method: str, t: float, pos: Point, scale: float) -> list[GestureEvent]:
        self._method, self._down_t, self._down_scale, self._frozen = method, t, scale, pos
        return [
            GestureEvent("cursor.move", t, {"x": pos[0], "y": pos[1]}),
            self._event("click.down", t, pos),
        ]

    def _release(self, t: float, pos: Point) -> list[GestureEvent]:
        up = self._frozen or pos
        events = [self._event("click.up", t, up)]
        self._method, self._frozen, self._last_up_t = None, None, t
        return events

    def _past(self, t: float, age_s: float) -> tuple[float, Point, float]:
        target = t - age_s
        for item in reversed(self._history):
            if item[0] <= target:
                return item
        return self._history[0]

    def _debounced(self, t: float) -> bool:
        return (t - self._last_up_t) * 1000 < self.cfg.get("click_debounce_ms", 150)

    # api ---------------------------------------------------------------
    @property
    def pressed(self) -> bool:
        """True while the left button is held (pinch or tap in progress)."""
        return self._method is not None

    def reset(self) -> list[GestureEvent]:
        """Call when the hand is lost or the mode changes: never leave the button held."""
        events: list[GestureEvent] = []
        if self._method:
            last = self._history[-1][1] if self._history else (0.5, 0.5)
            events = self._release(self._down_t, last)
        self._frozen = None
        self._last_pos = None
        self._history.clear()
        return events

    def move(self, f: HandFeatures) -> list[GestureEvent]:
        """Cursor only: no press, no release (hand is in the face zone)."""
        pos = map_to_screen(f.cursor, self.cfg.get("frame_active_area", 0.7))
        self._last_pos = pos
        self._history.append((f.t, pos, f.palm_scale))
        return [GestureEvent("cursor.move", f.t, {"x": pos[0], "y": pos[1]})]

    def update(self, f: HandFeatures) -> list[GestureEvent]:
        cfg = self.cfg
        pos = map_to_screen(f.cursor, cfg.get("frame_active_area", 0.7))
        # Steady aim: as thumb and index close in on a pinch, the cursor slows down
        # (``pinch_steady_gain`` of normal speed), so the target does not slide away
        # while you pinch. The press then uses the position from just before.
        approach = float(cfg.get("pinch_steady_from", 0.7))
        if self._method is None and self._last_pos is not None and f.pinch < approach:
            gain = float(cfg.get("pinch_steady_gain", 0.3))
            lx, ly = self._last_pos
            pos = (lx + (pos[0] - lx) * gain, ly + (pos[1] - ly) * gain)
        self._last_pos = pos
        self._history.append((f.t, pos, f.palm_scale))
        method = cfg.get("click_method", "pinch")
        if f.is_fist:
            self._last_fist_t = f.t

        # release ----------------------------------------------------------
        if self._method == "pinch" and f.pinch > cfg.get("pinch_up", DEFAULTS["pinch_up"]):
            return self._release(f.t, pos)
        if self._method == "tap":
            jump = cfg.get("tap_scale_jump", 0.12)
            pulled_back = f.palm_scale < self._down_scale * (1 + jump / 2)
            if pulled_back or f.t - self._down_t > TAP_MAX_HOLD_S:
                return self._release(f.t, pos)
            return []  # tap holds the cursor still until release

        # press --------------------------------------------------------------
        if self._method is None and not self._debounced(f.t):
            # a fist also brings thumb and index close (real_punch recording): not a
            # pinch, nor is a fist flickering open for a frame mid-punch
            after_fist = (f.t - self._last_fist_t) * 1000 < cfg.get("pinch_after_fist_ms", 250)
            if (
                method in ("pinch", "both")
                and not f.is_fist
                and not after_fist
                and f.pinch < cfg.get("pinch_down", DEFAULTS["pinch_down"])
            ):
                _, frozen, _ = self._past(f.t, cfg.get("click_freeze_ms", 120) / 1000)
                return self._press("pinch", f.t, frozen, 0.0)
            if method in ("tap", "both"):
                window = cfg.get("tap_window_ms", 250) / 1000
                recent = [h for h in self._history if f.t - h[0] <= window]
                base = min(recent, key=lambda h: h[2])
                if base[2] > 0 and f.palm_scale / base[2] - 1 >= cfg.get("tap_scale_jump", 0.12):
                    self._history.clear()
                    return self._press("tap", f.t, base[1], base[2])

        # move ---------------------------------------------------------------
        if self._method == "pinch" and self._frozen is not None:
            if (f.t - self._down_t) * 1000 < cfg.get("click_max_hold_ms", 600):
                return []  # still frozen: a click, not a drag yet
            fx, fy = self._frozen
            moved = ((pos[0] - fx) ** 2 + (pos[1] - fy) ** 2) ** 0.5
            if moved <= cfg.get("drag_move_threshold", 0.02):
                return []  # held long but the hand did not move: still a click
            self._frozen = None  # drag: cursor follows again
        return [GestureEvent("cursor.move", f.t, {"x": pos[0], "y": pos[1]})]
