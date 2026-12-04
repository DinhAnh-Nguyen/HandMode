"""Webcam -> MediaPipe HandLandmarker -> HandFrame.

The frame is mirrored here, once, so x grows to the user's right and the
"Left"/"Right" labels match the user's real hands. Nothing else mirrors.
"""

from __future__ import annotations

import threading
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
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


class CameraReader:
    """Reads the camera on its own thread and keeps only the newest frame.

    A slow consumer (MediaPipe, the UI) then always gets the latest image
    instead of working through a queue of stale ones.
    """

    def __init__(self, cap: cv2.VideoCapture) -> None:
        self._cap = cap
        self._cond = threading.Condition()
        self._frame: np.ndarray | None = None
        self._t = 0.0
        self._seq = 0
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="camera", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        try:
            self._read_until_stopped()
        finally:
            self._cap.release()  # only this thread touches the camera
            with self._cond:
                self._running = False
                self._cond.notify_all()

    def _read_until_stopped(self) -> None:
        while self._running:
            ok, frame = self._cap.read()
            t = time.monotonic()
            with self._cond:
                if not ok:
                    self._running = False
                else:
                    self._frame, self._t, self._seq = frame, t, self._seq + 1
                self._cond.notify_all()

    def latest(self, after_seq: int) -> tuple[int, float, np.ndarray] | None:
        """Block until a frame newer than ``after_seq`` exists. None only when the camera ended.

        A slow camera start (MJPG over DSHOW can take seconds) just waits.
        """
        with self._cond:
            while self._seq <= after_seq and self._running:
                self._cond.wait(0.5)
            if self._seq <= after_seq or self._frame is None:
                return None
            return self._seq, self._t, self._frame

    def stop(self) -> None:
        """Ask the thread to stop; it releases the camera after its current read."""
        self._running = False
        self._thread.join(timeout=3.0)


class Tracker:
    """Iterate over it to get one HandFrame per camera frame."""

    def __init__(self, camera_index: int = 0, width: int = 640, height: int = 480) -> None:
        self._cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self._cap.set(cv2.CAP_PROP_FPS, 30)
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
        self._seq = 0
        self._reader = CameraReader(self._cap)

    def read(self) -> HandFrame | None:
        got = self._reader.latest(self._seq)
        if got is None:
            return None
        self._seq, t, frame = got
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
        self._reader.stop()
        self._landmarker.close()
