"""Helpers for running as a packaged app (PyInstaller) as well as from source."""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """True when running from the packaged HandMode.exe."""
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> Path | None:
    """Folder holding files bundled into the app, or None when running from source."""
    if not is_frozen():
        return None
    return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))


def bundled_model() -> Path | None:
    """The hand model shipped inside the app, if there is one."""
    base = bundle_dir()
    if base is None:
        return None
    path = base / "handmode" / "models" / "hand_landmarker.task"
    return path if path.exists() else None


def autostart_command() -> str:
    """Command line Windows runs at sign-in to start HandMode without a console."""
    if is_frozen():
        return f'"{sys.executable}"'
    exe = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{exe}" -m handmode'


def ensure_std_streams() -> None:
    """A windowed exe has no console, so sys.stdout is None and print() would crash."""
    import os

    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115
