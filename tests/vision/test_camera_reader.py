import time

import numpy as np

from handmode.vision.tracker import CameraReader


class FakeCap:
    """Delivers numbered frames every 5 ms, then ends after ``count``."""

    def __init__(self, count: int) -> None:
        self.n = 0
        self.count = count
        self.released = False
        self.delay_first = 0.0

    def release(self) -> None:
        self.released = True

    def read(self) -> tuple[bool, np.ndarray | None]:
        time.sleep(self.delay_first if self.n == 0 else 0.005)
        if self.n >= self.count:
            return False, None
        self.n += 1
        return True, np.full((2, 2, 3), self.n, np.uint8)


def test_slow_consumer_gets_newest_frame_not_a_backlog() -> None:
    reader = CameraReader(FakeCap(count=1000))
    seq, _, _ = reader.latest(0)
    time.sleep(0.1)  # slow consumer: about 20 frames arrive meanwhile
    seq2, _, frame = reader.latest(seq)
    assert seq2 - seq >= 10  # skipped stale frames
    assert int(frame[0, 0, 0]) == seq2 % 256
    reader.stop()


def test_ended_camera_returns_none() -> None:
    reader = CameraReader(FakeCap(count=3))
    seq = 0
    while (got := reader.latest(seq)) is not None:
        seq = got[0]
    assert seq == 3
    reader.stop()


def test_slow_camera_start_waits_instead_of_ending() -> None:
    cap = FakeCap(count=5)
    cap.delay_first = 2.5  # longer than the old 2 s timeout
    reader = CameraReader(cap)
    got = reader.latest(0)
    assert got is not None and got[0] == 1
    reader.stop()


def test_reader_thread_releases_camera_on_stop() -> None:
    cap = FakeCap(count=1000)
    reader = CameraReader(cap)
    reader.latest(0)
    reader.stop()
    assert cap.released
