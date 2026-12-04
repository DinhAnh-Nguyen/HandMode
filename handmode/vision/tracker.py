"""Webcam -> MediaPipe HandLandmarker -> HandFrame.

The frame is mirrored here, once, so x grows to the user's right and the
"Left"/"Right" labels match the user's real hands. Nothing else mirrors.
"""

from __future__ import annotations

import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python.vision import HandLandmarker, HandLandmarkerOptions, RunningMode

from handmode.core.contracts import Hand, HandFrame

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)
MODEL_PATH = Path.home() / ".cache" / "handmode" / "hand_landmarker.task"


def ensure_model(path: Path = MODEL_PATH) -> Path:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URL, tmp)
        tmp.replace(path)
    return path


class Tracker:
    """Iterate over it to get one HandFrame per camera frame."""

    def __init__(self, camera_index: int = 0, width: int = 640, height: int = 480) -> None:
        self._cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if not self._cap.isOpened():
            raise RuntimeError(f"Cannot open camera {camera_index}")
        options = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(ensure_model())),
            running_mode=RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._landmarker = HandLandmarker.create_from_options(options)
        self._t0 = time.monotonic()
        self._last_ms = -1
        self.last_image = None  # newest mirrored BGR frame, for tools/debug_view.py

    def read(self) -> HandFrame | None:
        ok, frame = self._cap.read()
        if not ok:
            return None
        t = time.monotonic()
        frame = cv2.flip(frame, 1)
        self.last_image = frame
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ts_ms = max(int((t - self._t0) * 1000), self._last_ms + 1)
        self._last_ms = ts_ms
        result = self._landmarker.detect_for_video(image, ts_ms)

        hands: list[Hand] = []
        for lms, handed in zip(result.hand_landmarks, result.handedness, strict=False):
            cat = handed[0]
            hands.append(
                Hand(
                    landmarks=[(p.x, p.y, p.z) for p in lms],
                    handedness=cat.category_name,
                    score=cat.score,
                )
            )
        return HandFrame(t=t, hands=hands)

    def __iter__(self) -> Iterator[HandFrame]:
        while True:
            frame = self.read()
            if frame is None:
                return
            yield frame

    def close(self) -> None:
        self._cap.release()
        self._landmarker.close()
