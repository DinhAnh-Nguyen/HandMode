"""Run HandMode.

python -m handmode                      # webcam + real mouse/keyboard + sidebar/overlay
python -m handmode --fake-input --print # webcam, log actions instead of doing them
python -m handmode --replay tests/fixtures/pinch_basic.jsonl --fake-input --print --no-ui
"""

from __future__ import annotations

import argparse
import ctypes
import sys
import threading
import time
from collections.abc import Callable, Iterator
from typing import cast

from handmode.actions.dispatcher import Dispatcher, default_backend, default_screen
from handmode.core.bus import bus
from handmode.core.camera_watch import supervise
from handmode.core.config import config
from handmode.core.contracts import GestureEvent, HandFrame
from handmode.core.frozen import ensure_std_streams, is_frozen
from handmode.core.hotkey import start_panic_hotkey
from handmode.core.logs import setup as setup_logging
from handmode.core.preflight import Problem, resolve, run_checks
from handmode.core.update import start_update_check
from handmode.gestures.engine import GestureEngine
from handmode.uia.focus import start_focus
from handmode.uia.hover import start_hover


def set_dpi_aware() -> None:
    if sys.platform == "win32":
        try:  # PER_MONITOR_AWARE_V2
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            pass


def frames(args: argparse.Namespace) -> Iterator[HandFrame]:
    if args.replay:
        from handmode.vision.fake_tracker import FakeTracker

        yield from FakeTracker(args.replay, realtime=True, rebase_time=True)
        return
    from handmode.vision.tracker import Tracker

    tracker = Tracker(
        camera_index=int(config.get("camera_index", 0)),
        stall_s=float(config.get("camera_stall_ms", 3000)) / 1000,
        pose_every_n=int(config.get("pose_every_n_frames")),
        owner_max_dist=float(config.get("pose_owner_max_dist", 0.25)),
        body_match_dist=float(config.get("body_match_dist", 0.3)),
    )
    try:
        yield from tracker
    finally:
        tracker.close()


def hand_frame_event(frame: HandFrame) -> GestureEvent:
    """Contract v4 ``hand.frame``: raw mirrored landmarks for the ghost-hand overlay."""
    hands = [
        {"landmarks": [[x, y] for x, y, _z in h.landmarks], "handedness": h.handedness}
        for h in frame.hands
    ]
    return GestureEvent("hand.frame", frame.t, {"hands": hands})


def run_engine(
    args: argparse.Namespace, stop: threading.Event, on_lost: Callable[[], None] = lambda: None
) -> None:
    """Camera -> gestures -> bus. Runs on a worker thread when the UI is up.

    A live camera is supervised: if it drops out, ``on_lost`` runs (release held
    buttons), ``camera.status`` tells the UI, and it reconnects on its own.
    """
    engine = GestureEngine(config, bus.publish)
    last, count = time.monotonic(), 0

    def on_frame(frame: HandFrame) -> None:
        nonlocal last, count
        # always published: the ghost hand checks show_hand itself, and the Keybinds
        # tab records poses from it even when the ghost hand is off
        bus.publish(hand_frame_event(frame))
        engine.process(frame)
        count += 1
        if args.print and time.monotonic() - last > 5:
            print(f"  ~{count / (time.monotonic() - last):.0f} fps")
            last, count = time.monotonic(), 0

    if args.replay:  # a recording just ends: nothing to reconnect
        for frame in frames(args):
            if stop.is_set():
                break
            on_frame(frame)
        return
    supervise(
        lambda: frames(args),
        on_frame,
        bus.publish,
        on_lost,
        stop,
        retry_s=lambda: float(config.get("camera_retry_ms", 2000)) / 1000,
    )


def self_test() -> int:
    """Exercise what a packaged build can get wrong: MediaPipe + model, OpenCV, Qt."""
    import logging
    import os

    log = logging.getLogger("handmode.selftest")
    try:
        import cv2  # noqa: F401

        from handmode.vision.tracker import self_test as tracking_self_test

        tracking_self_test()
        log.info("hand tracking OK")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        from handmode.ui.app import build_ui

        app = cast(QApplication, QApplication.instance() or QApplication(sys.argv))
        build_ui(bus, config, app)
        log.info("UI OK")
    except Exception:  # noqa: BLE001 - report and fail the smoke test
        log.exception("self-test FAILED")
        return 1
    log.info("self-test passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="handmode")
    p.add_argument("--replay", help="replay a recorded .jsonl instead of the webcam")
    p.add_argument("--fake-input", action="store_true", help="log actions, do not move the mouse")
    p.add_argument("--print", action="store_true", help="print every gesture event")
    p.add_argument("--no-ui", action="store_true", help="no sidebar/overlay (console only)")
    p.add_argument(
        "--self-test",
        action="store_true",
        help="load hand tracking and the UI toolkit, then exit 0 (CI smoke test of the build)",
    )
    ensure_std_streams()  # before argparse, which may print
    args = p.parse_args(argv)
    setup_logging()
    if args.self_test:
        return self_test()

    set_dpi_aware()
    config.load()
    hover = start_hover(bus, config, default_screen)  # noqa: F841 - keep alive
    focus = start_focus(bus, config)  # noqa: F841 - typing bubble (Part 2)
    combo = str(config.get("panic_hotkey", "ctrl+alt+g"))

    def panic() -> None:
        # Always turns gesture mode OFF when it is on (safety rule 9). When it is
        # already off, the same key turns it back on, so turning gestures off with
        # your hand (sidebar) never leaves you stuck without a mouse.
        on = not config.get("enabled", True)
        config.set("enabled", on)
        print(f"[{combo}] gesture mode {'ON' if on else 'OFF'}")

    start_panic_hotkey(combo, panic)

    dispatcher = Dispatcher(bus, default_backend(fake=args.fake_input), config, default_screen)
    dispatcher.attach()
    if args.print:
        bus.subscribe(
            "*",
            lambda e: (
                None if e.name == "hand.frame" else print(f"{e.t:9.3f}  {e.name:15} {e.data}")
            ),
        )
    bus.start()
    print(f"HandMode running. Panic hotkey: {combo}.")

    def checks() -> list[Problem]:
        if args.replay:  # recorded frames: no camera, and runs anywhere for development
            return []
        return run_checks(int(config.get("camera_index", 0)))

    stop = threading.Event()
    try:
        if args.no_ui:
            for problem in checks():
                print(f"{problem.title}\n{problem.detail}")
                return 1
            run_engine(args, stop, dispatcher.release_all)
        else:
            from PySide6.QtWidgets import QApplication

            from handmode.ui.app import build_ui
            from handmode.ui.preflight_dialog import ask_retry

            app = cast(QApplication, QApplication.instance() or QApplication(sys.argv))
            if not resolve(checks, ask_retry):  # missing/busy webcam, old Windows
                return 1
            ui = build_ui(bus, config, app)  # noqa: F841 - keep windows alive
            if is_frozen() and config.get("check_for_updates", True):
                start_update_check(bus.publish)  # after the UI subscribes; silent on failure
            worker = threading.Thread(
                target=run_engine, args=(args, stop, dispatcher.release_all), daemon=True
            )
            worker.start()
            app.exec()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        bus.publish(GestureEvent("mode.changed", time.monotonic(), {"old": "?", "new": "OFF"}))
        dispatcher.release_all()
        dispatcher.detach()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
