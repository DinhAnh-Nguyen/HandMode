"""Debug camera window for tuning thresholds against real hands.

    python -m tools.debug_view          # q or Esc quits

Shows the mirrored camera feed, the 21 landmarks per hand and, per hand: the
MediaPipe Left/Right label + score, pinch ratio, palm_scale, fingers_up,
is_fist, is_open_palm. Also the mode the GestureEngine would pick (with fake
input, so nothing on the desktop moves) and the fps.
"""

from __future__ import annotations

import time

import cv2
import numpy as np

from handmode.core.config import config
from handmode.core.contracts import GestureEvent, Hand, HandFeatures, HandFrame
from handmode.gestures.engine import GestureEngine
from handmode.vision.features import FeatureExtractor
from handmode.vision.tracker import Tracker

# MediaPipe hand skeleton (landmark index pairs)
CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),  # thumb
    (0, 5), (5, 6), (6, 7), (7, 8),  # index
    (5, 9), (9, 10), (10, 11), (11, 12),  # middle
    (9, 13), (13, 14), (14, 15), (15, 16),  # ring
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),  # pinky + palm
)  # fmt: skip
COLORS = {"Right": (80, 220, 80), "Left": (80, 160, 255)}
FONT = cv2.FONT_HERSHEY_SIMPLEX
WINDOW = "HandMode debug"


def draw_hand(img: np.ndarray, hand: Hand) -> None:
    h, w = img.shape[:2]
    pts = [(int(x * w), int(y * h)) for x, y, _z in hand.landmarks]
    color = COLORS.get(hand.handedness, (200, 200, 200))
    for a, b in CONNECTIONS:
        cv2.line(img, pts[a], pts[b], color, 2, cv2.LINE_AA)
    for i, p in enumerate(pts):
        cv2.circle(img, p, 5 if i in (4, 8) else 3, (255, 255, 255), -1, cv2.LINE_AA)


def text(img: np.ndarray, line: str, row: int, x: int = 10, color=(255, 255, 255)) -> None:
    y = 24 + row * 22
    cv2.putText(img, line, (x, y), FONT, 0.55, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(img, line, (x, y), FONT, 0.55, color, 1, cv2.LINE_AA)


def feature_lines(hand: Hand, f: HandFeatures) -> list[str]:
    fingers = "".join("1" if up else "0" for up in f.fingers_up)
    return [
        f"{hand.handedness} score={hand.score:.2f}",
        f"  pinch={f.pinch:.2f} palm_scale={f.palm_scale:.3f}",
        f"  fingers(T I M R P)={fingers} fist={f.is_fist} open={f.is_open_palm}",
    ]


class DebugView:
    """Draws one annotated frame. Reused by tools/record.py for prompts."""

    def __init__(self) -> None:
        self.engine = GestureEngine(config, self._ignore)
        self._fx: dict[str, FeatureExtractor] = {}
        self._times: list[float] = []

    @staticmethod
    def _ignore(_e: GestureEvent) -> None:
        pass

    def fps(self) -> float:
        now = time.monotonic()
        self._times = [t for t in self._times if now - t < 1.0] + [now]
        return float(len(self._times))

    def render(self, img: np.ndarray, frame: HandFrame, prompt: str = "") -> np.ndarray:
        out = img.copy()
        self.engine.process(frame)
        rows = [
            f"fps={self.fps():.0f}  hands={len(frame.hands)}  "
            f"mode={self.engine.modes.mode.name}  enabled={config.get('enabled', True)}"
        ]
        seen = set()
        for hand in frame.hands:
            draw_hand(out, hand)
            fx = self._fx.setdefault(hand.handedness, FeatureExtractor())
            seen.add(hand.handedness)
            rows += feature_lines(hand, fx(hand, frame.t))
        for side in set(self._fx) - seen:
            self._fx[side].reset()
        for i, line in enumerate(rows):
            text(out, line, i)
        if prompt:
            h = out.shape[0]
            cv2.putText(out, prompt, (10, h - 20), FONT, 0.9, (0, 0, 0), 6, cv2.LINE_AA)
            cv2.putText(out, prompt, (10, h - 20), FONT, 0.9, (0, 255, 255), 2, cv2.LINE_AA)
        return out


def main() -> int:
    config.load()
    tracker = Tracker(camera_index=int(config.get("camera_index", 0)))
    view = DebugView()
    try:
        for frame in tracker:
            if tracker.last_image is None:
                continue
            cv2.imshow(WINDOW, view.render(tracker.last_image, frame))
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
    finally:
        tracker.close()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
