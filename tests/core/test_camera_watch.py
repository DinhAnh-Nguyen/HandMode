import threading

from handmode.core.camera_watch import supervise
from handmode.core.contracts import HandFrame


def frame(t):
    return HandFrame(t=t, hands=[])


class Harness:
    """Feeds scripted camera sessions; each item is a list of frames, or an exception."""

    def __init__(self, sessions, stop_after_frames):
        self.sessions = iter(sessions)
        self.stop = threading.Event()
        self.events, self.frames, self.lost = [], [], 0
        self.stop_after = stop_after_frames
        self.waits = []

    def open_frames(self):
        try:
            item = next(self.sessions)
        except StopIteration:
            self.stop.set()
            return iter(())
        if isinstance(item, Exception):
            raise item
        return iter(item)

    def on_frame(self, f):
        self.frames.append(f.t)
        if len(self.frames) >= self.stop_after:
            self.stop.set()

    def on_lost(self):
        self.lost += 1

    def run(self):
        orig_wait = self.stop.wait
        self.stop.wait = lambda s: (self.waits.append(s), orig_wait(0))[1]
        supervise(
            self.open_frames,
            self.on_frame,
            self.events.append,
            self.on_lost,
            self.stop,
            retry_s=lambda: 2.0,
        )
        return [e.data["connected"] for e in self.events if e.name == "camera.status"]


def test_healthy_camera_publishes_nothing():
    h = Harness([[frame(1), frame(2), frame(3)]], stop_after_frames=3)
    assert h.run() == []
    assert h.lost == 0


def test_unplug_then_replug_reports_once_each_way():
    # session 1 ends (unplugged), reopen fails twice, then works again
    h = Harness(
        [[frame(1), frame(2)], RuntimeError("no cam"), RuntimeError("no cam"), [frame(3)]],
        stop_after_frames=3,
    )
    assert h.run() == [False, True]
    assert h.lost == 1  # held buttons released once, not on every retry
    assert h.frames == [1, 2, 3]
    assert h.waits == [2.0, 2.0, 2.0]


def test_read_error_mid_session_counts_as_lost():
    def broken():
        yield frame(1)
        raise OSError("device gone")

    h = Harness([broken(), [frame(2)]], stop_after_frames=2)
    assert h.run() == [False, True]


def test_stop_during_frames_exits_without_reporting_loss():
    h = Harness([[frame(1), frame(2), frame(3)]], stop_after_frames=1)
    assert h.run() == []
    assert h.frames == [1]


def test_failures_are_logged_once_with_traceback(caplog):
    h = Harness(
        [[frame(1)], RuntimeError("tracker broke"), RuntimeError("tracker broke"), [frame(2)]],
        stop_after_frames=2,
    )
    with caplog.at_level("WARNING"):
        h.run()
    tracebacks = [r for r in caplog.records if r.exc_info]
    assert len(tracebacks) == 1  # not one per 2 s retry
    assert "tracker broke" in caplog.text
    assert "camera lost" in caplog.text and "camera reconnected" in caplog.text
