import threading
import time

import pytest

pytest.importorskip("cv2")
pytest.importorskip("mediapipe")
np = pytest.importorskip("numpy")

from handmode.vision.tracker import CameraReader  # noqa: E402


class HangingCap:
    """Delivers two frames, then read() hangs like a stalled driver."""

    def __init__(self):
        self.n = 0
        self.release_called = threading.Event()

    def read(self):
        self.n += 1
        if self.n <= 2:
            return True, np.zeros((2, 2, 3), np.uint8)
        self.release_called.wait(1)
        return False, None

    def release(self):
        self.release_called.set()


def test_stalled_camera_counts_as_ended():
    reader = CameraReader(HangingCap())
    seq = 0
    while (got := reader.latest(seq, stall_s=0.3)) is not None and got[0] < 2:
        seq = got[0]
    start = time.monotonic()
    assert reader.latest(2, stall_s=0.3) is None
    assert time.monotonic() - start < 2.0
    reader.stop()
