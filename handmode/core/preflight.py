"""Startup checks: can this PC run HandMode? Turns silent failures into clear messages.

Checked before the camera thread starts, so a missing or busy webcam shows a dialog
instead of a sidebar that quietly does nothing.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass

MIN_WINDOWS_BUILD = 10240  # Windows 10 RTM


@dataclass(frozen=True)
class Problem:
    title: str
    detail: str
    retryable: bool  # True: the user can fix it and try again without restarting


def check_windows(platform: str | None = None, build: int | None = None) -> Problem | None:
    platform = sys.platform if platform is None else platform
    if platform != "win32":
        return Problem(
            "Windows required",
            "HandMode only runs on Windows 10 or 11.",
            retryable=False,
        )
    if build is None:
        build = sys.getwindowsversion().build  # type: ignore[attr-defined]
    if build < MIN_WINDOWS_BUILD:
        return Problem(
            "Windows 10 or later required",
            f"This PC runs an older Windows (build {build}). HandMode needs Windows 10 or 11.",
            retryable=False,
        )
    return None


def open_camera(index: int) -> bool:
    """True if the webcam opens and delivers a frame. Releases it right away."""
    import cv2

    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    try:
        if not cap.isOpened():
            return False
        ok, _frame = cap.read()  # a busy camera can open but never deliver frames
        return bool(ok)
    finally:
        cap.release()


def check_camera(index: int, opener: Callable[[int], bool] = open_camera) -> Problem | None:
    try:
        ok = opener(index)
    except Exception:  # noqa: BLE001 - a broken driver should still get a message
        ok = False
    if ok:
        return None
    return Problem(
        "Can't use your webcam",
        "HandMode couldn't get a picture from your camera. Check that:\n"
        "- a webcam is plugged in (or the built-in one is turned on)\n"
        "- no other app is using it (close Zoom, Teams, the Camera app, ...)\n"
        "- Windows allows desktop apps to use the camera: Settings > Privacy & security "
        "> Camera > Let desktop apps access your camera"
        + (f"\n- the right camera is selected (camera_index is {index})" if index else ""),
        retryable=True,
    )


def run_checks(
    camera_index: int,
    *,
    check_cam: bool = True,
    opener: Callable[[int], bool] = open_camera,
    windows: Callable[[], Problem | None] = check_windows,
) -> list[Problem]:
    """All problems found. A Windows problem stops further checks (the camera code needs it)."""
    problem = windows()
    if problem is not None:
        return [problem]
    if check_cam:
        cam = check_camera(camera_index, opener)
        if cam is not None:
            return [cam]
    return []


def resolve(
    check: Callable[[], list[Problem]],
    ask_retry: Callable[[Problem], bool],
) -> bool:
    """Run the checks until they pass (True) or the user gives up (False).

    ``ask_retry`` shows the problem and returns True for "Try again". Problems that
    can't be fixed by retrying are shown once and end the loop.
    """
    while True:
        problems = check()
        if not problems:
            return True
        problem = problems[0]
        if not ask_retry(problem) or not problem.retryable:
            return False
