"""Two-finger tab swipe: index + middle up, ring + pinky curled, swipe left/right.

Right = next tab, left = previous tab (``tab.switch``, contract v6).

Measured as **distance**, not speed: the two fingertips must travel
``tab_swipe_distance`` (frame widths) sideways within ``tab_swipe_window_ms``.
At webcam frame rates a fast swipe blurs and drops frames, and a wrist flick barely
moves the knuckle, so a per-frame speed rule missed almost every live swipe
(real_peace_swipe_face recording). Short dropouts do not clear the history; old
samples age out. After a swipe the history is cleared and ``COOLDOWN_S`` blocks the
flick's recoil back the other way.
A pointing hand (index only) or an open palm (snap) never matches the pose.
"""

from __future__ import annotations

from collections import deque
from typing import Any

from handmode.core.config import DEFAULTS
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
        self._tips: deque[tuple[float, float, float]] = deque()  # t, x, y

    def reset(self) -> list[GestureEvent]:
        """Pose lost for a frame (blur): keep the history, it ages out on its own."""
        return []

    def update(self, f: HandFeatures, hand: Hand) -> list[GestureEvent]:
        if not is_two_finger_pose(f, hand):
            return []
        lm = hand.landmarks
        x, y = (lm[8][0] + lm[12][0]) / 2, (lm[8][1] + lm[12][1]) / 2  # index + middle tips
        window = float(self.cfg.get("tab_swipe_window_ms", DEFAULTS["tab_swipe_window_ms"]))
        tips = self._tips
        tips.append((f.t, x, y))
        while tips and f.t - tips[0][0] > window / 1000:
            tips.popleft()
        if f.t - self._last_t < COOLDOWN_S:
            tips.clear()  # the recoil after a swipe is not a swipe back
            tips.append((f.t, x, y))
            return []
        need = float(self.cfg.get("tab_swipe_distance", DEFAULTS["tab_swipe_distance"]))
        for _, x0, y0 in tips:
            dx, dy = x - x0, y - y0
            if abs(dx) >= need and abs(dx) >= abs(dy):  # mostly sideways
                self._last_t = f.t
                tips.clear()
                direction = "next" if dx > 0 else "prev"
                return [GestureEvent("tab.switch", f.t, {"direction": direction})]
        return []
