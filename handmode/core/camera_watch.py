"""Keeps the live camera running: notices when it drops out and reconnects.

The webcam can disappear mid-session (unplugged, taken by another app, driver
stall). Without this the camera thread just ended and gestures silently stopped,
with any held mouse button still pressed. Contract v9 ``camera.status``.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable

from handmode.core.contracts import GestureEvent, HandFrame

OpenFrames = Callable[[], Iterable[HandFrame]]


def supervise(
    open_frames: OpenFrames,
    on_frame: Callable[[HandFrame], None],
    publish: Callable[[GestureEvent], None],
    on_lost: Callable[[], None],
    stop: threading.Event,
    retry_s: Callable[[], float],
) -> None:
    """Run ``open_frames`` until ``stop``; reopen it whenever it ends or fails.

    ``open_frames`` raising means "could not open"; its iterator ending or raising
    means "lost". Publishes ``camera.status`` only on change, and calls ``on_lost``
    (release held buttons) once per loss. Waits ``retry_s()`` seconds between tries.
    """
    connected = True  # the startup checks already confirmed the camera

    def set_connected(value: bool) -> None:
        nonlocal connected
        if value == connected:
            return
        connected = value
        if not value:
            on_lost()
        publish(GestureEvent("camera.status", time.monotonic(), {"connected": value}))

    while not stop.is_set():
        try:
            for frame in open_frames():
                if stop.is_set():
                    return
                set_connected(True)
                on_frame(frame)
        except Exception:  # noqa: BLE001 - camera open/read failure: treat as lost
            pass
        if stop.is_set():
            return
        set_connected(False)
        stop.wait(max(0.1, retry_s()))
