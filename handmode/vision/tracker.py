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
from mediapipe.tasks.python.vision import (
    HandLandmarker,
    HandLandmarkerOptions,
    PoseLandmarker,
    PoseLandmarkerOptions,
    RunningMode,
)

from handmode.core.contracts import Body, Hand, HandFrame
from handmode.core.frozen import bundled_model
from handmode.vision.bodies import assign_owners, body_from_pose, match_ids

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)
MODEL_PATH = Path.home() / ".cache" / "handmode" / "hand_landmarker.task"
POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
)
POSE_MODEL_PATH = Path.home() / ".cache" / "handmode" / "pose_landmarker_lite.task"
MAX_BODIES = 3


def ensure_pose_model(path: Path = POSE_MODEL_PATH) -> Path:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(POSE_MODEL_URL, tmp)
        tmp.replace(path)
    return path


def create_pose_landmarker() -> PoseLandmarker:
    """Multi-person body tracker (contract v10). Raises if the model cannot be loaded."""
    return PoseLandmarker.create_from_options(
        PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(ensure_pose_model())),
            running_mode=RunningMode.VIDEO,
            num_poses=MAX_BODIES,
        )
    )


def ensure_model(path: Path = MODEL_PATH) -> Path:
    bundled = bundled_model()  # the packaged app ships the model: works offline
    if bundled is not None:
        return bundled
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URL, tmp)
        tmp.replace(path)
    return path


class CameraUnavailable(RuntimeError):
    """The webcam could not be opened (missing, busy, or blocked by privacy settings)."""


def create_landmarker(num_hands: int) -> HandLandmarker:
    """MediaPipe hand landmarker in video mode. Raises if MediaPipe or the model is broken."""
    return HandLandmarker.create_from_options(
        HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(ensure_model())),
            running_mode=RunningMode.VIDEO,
            num_hands=num_hands,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
    )


def self_test() -> None:
    """Load MediaPipe and run one detection on a blank image. Raises on any failure."""
    lm = create_landmarker(1)
    try:
        blank = np.zeros((480, 640, 3), np.uint8)
        lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=blank), 0)
    finally:
        lm.close()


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

    def latest(
        self, after_seq: int, stall_s: float | None = None
    ) -> tuple[int, float, np.ndarray] | None:
        """Block until a frame newer than ``after_seq`` exists. None when the camera ended.

        A slow camera start (MJPG over DSHOW can take seconds) just waits. Once frames
        have arrived, ``stall_s`` seconds with no new one also counts as ended (a
        driver that hangs instead of failing).
        """
        with self._cond:
            while self._seq <= after_seq and self._running:
                if stall_s is not None and self._seq > 0 and time.monotonic() - self._t > stall_s:
                    return None
                self._cond.wait(0.5)
            if self._seq <= after_seq or self._frame is None:
                return None
            return self._seq, self._t, self._frame

    def stop(self) -> None:
        """Ask the thread to stop; it releases the camera after its current read."""
        self._running = False
        self._thread.join(timeout=3.0)


TWO_HAND_PROBE_EVERY = 6  # frames between checks for a second hand
TWO_HAND_LINGER = 10  # frames without a 2nd hand before going back to the fast path


class Tracker:
    """Iterate over it to get one HandFrame per camera frame.

    Speed: MediaPipe set to find 2 hands re-runs its (slow) palm detector on every
    frame while only 1 hand is in view, which roughly halved the frame rate in live
    use. So a 1-hand landmarker (detector only until it locks on, then cheap tracking)
    runs on every frame, and a 2-hand landmarker only checks every few frames. Once it
    sees two hands (zoom) it takes over until the second hand has been gone a while.
    """

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
        max_hands: int = 3,
        stall_s: float | None = None,
        pose_every_n: int = 0,
        owner_max_dist: float = 0.25,
        body_match_dist: float = 0.3,
    ) -> None:
        self._stall_s = stall_s
        self._pose_every_n = pose_every_n
        self._owner_max_dist = owner_max_dist
        self._body_match_dist = body_match_dist
        self._pose: PoseLandmarker | None = None
        self._bodies: list[Body] = []
        self._cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        mjpg = cv2.VideoWriter_fourcc(*"MJPG")  # type: ignore[attr-defined]
        self._cap.set(cv2.CAP_PROP_FOURCC, mjpg)
        self._cap.set(cv2.CAP_PROP_FPS, 30)
        if not self._cap.isOpened():
            self._cap.release()
            raise CameraUnavailable(f"Cannot open camera {camera_index}")

        self._landmarker = create_landmarker(1)
        # the multi-hand path looks for up to 3 so a third hand (interference) is seen
        self._two = create_landmarker(max_hands) if max_hands >= 2 else None
        self._two_active = False
        self._two_misses = 0
        self._n = 0
        self._t0 = time.monotonic()
        self._last_ms = -1
        # newest mirrored BGR frame, for tools/debug_view.py
        self.last_image: np.ndarray | None = None
        self._seq = 0
        self._reader = CameraReader(self._cap)
        if pose_every_n > 0:
            try:
                self._pose = create_pose_landmarker()
            except Exception:  # noqa: BLE001 (no pose model: run without person lock)
                self._pose = None

    def read(self) -> HandFrame | None:
        got = self._reader.latest(self._seq, self._stall_s)
        if got is None:
            return None
        self._seq, t, frame = got
        frame = cv2.flip(frame, 1)
        self.last_image = frame
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ts_ms = max(int((t - self._t0) * 1000), self._last_ms + 1)
        self._last_ms = ts_ms
        result = self._detect(image, ts_ms)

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
        if self._pose is not None:
            if self._n % self._pose_every_n == 0:
                self._bodies = self._run_pose(image, ts_ms)
            hands = assign_owners(hands, self._bodies, self._owner_max_dist)
        return HandFrame(t=t, hands=hands, bodies=list(self._bodies))

    def _run_pose(self, image: mp.Image, ts_ms: int) -> list[Body]:
        assert self._pose is not None
        result = self._pose.detect_for_video(image, ts_ms)
        new = [body_from_pose(0, [(p.x, p.y) for p in lms[:17]]) for lms in result.pose_landmarks]
        return match_ids(self._bodies, new, self._body_match_dist)

    def _detect(self, image: mp.Image, ts_ms: int):  # noqa: ANN202 (MediaPipe result)
        self._n += 1
        two = self._two
        if two is None or not (self._two_active or self._n % TWO_HAND_PROBE_EVERY == 0):
            return self._landmarker.detect_for_video(image, ts_ms)
        result = two.detect_for_video(image, ts_ms)
        if len(result.hand_landmarks) >= 2:
            self._two_active, self._two_misses = True, 0
            return result
        if self._two_active:
            self._two_misses += 1
            if self._two_misses < TWO_HAND_LINGER:
                return result
            self._two_active = False
        return self._landmarker.detect_for_video(image, ts_ms)  # keep the fast one warm

    def __iter__(self) -> Iterator[HandFrame]:
        while True:
            frame = self.read()
            if frame is None:
                return
            yield frame

    def close(self) -> None:
        self._reader.stop()
        self._landmarker.close()
        if self._two is not None:
            self._two.close()
        if self._pose is not None:
            self._pose.close()
