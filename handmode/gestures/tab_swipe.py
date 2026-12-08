"""Two-finger tab swipe: index + middle up, ring + pinky curled, fast swipe left/right.

Right = next tab, left = previous tab (``tab.switch``, contract v6). Same guard as
snap: two fast frames in the same direction, so a tracking glitch is not a swipe.
A pointing hand (index only) or an open palm (snap) never matches the pose.
"""

from __future__ import annotations

from typing import Any

from handmode.core.contracts import GestureEvent, Hand, HandFeatures
from handmode.vision.features import fingers_curled

COOLDOWN_S = 0.5


def is_two_finger_pose(f: HandFeatures, hand: Hand) -> bool:
    _, index, middle, _, _ = f.fingers_up
    _, _, ring_curled, pinky_curled = fingers_curled(hand)
    return index and middle and ring_curled and pinky_curled


class TabSwipe:
    def __init__(self, cfg: Any) -> None:
        self.cfg = cfg
        self._last_t = -1e9
        self._fast_frames = 0
        self._last_dir = ""

    def reset(self) -> list[GestureEvent]:
        self._fast_frames = 0
        self._last_dir = ""
        return []

    def update(self, f: HandFeatures, hand: Hand) -> list[GestureEvent]:
        vx, vy = f.velocity
        direction = ""
        if (
            is_two_finger_pose(f, hand)
            and abs(vx) >= abs(vy)  # horizontal swipes only
            and abs(vx) >= self.cfg.get("tab_swipe_velocity", 0.8)
        ):
            direction = "next" if vx > 0 else "prev"
        same = direction and direction == self._last_dir
        self._fast_frames = self._fast_frames + 1 if same else (1 if direction else 0)
        self._last_dir = direction
        if self._fast_frames < 2 or f.t - self._last_t < COOLDOWN_S:
            return []
        self._last_t = f.t
        return [GestureEvent("tab.switch", f.t, {"direction": direction})]
