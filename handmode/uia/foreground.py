"""Which app is in front? (per-app profiles, Part 3 WS3)

Plain ctypes, no UI Automation: GetForegroundWindow -> process id -> exe name.
App names are lower-case exe names like ``chrome.exe``, so profiles stay simple to type.
"""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _exe_of_pid(pid: int) -> str | None:
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return None
        return normalize_app(buf.value)
    finally:
        kernel32.CloseHandle(handle)


def _exe_of_window(hwnd: int) -> str | None:
    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return _exe_of_pid(pid.value) if pid.value else None


def normalize_app(name: str) -> str:
    """'C:\\...\\Chrome.EXE' or 'chrome' -> 'chrome.exe'."""
    base = os.path.basename(name.strip().replace("/", "\\").split("\\")[-1]).lower()
    if base and "." not in base:
        base += ".exe"
    return base


def foreground_app() -> str | None:
    """Exe name of the foreground window's process, or None when unknown."""
    if sys.platform != "win32":
        return None
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    return _exe_of_window(hwnd) if hwnd else None


SKIP_APPS = (
    "python.exe",
    "pythonw.exe",
    "applicationframehost.exe",  # hosts store apps, not an app itself
    "textinputhost.exe",
    "shellexperiencehost.exe",
    "searchhost.exe",
    "startmenuexperiencehost.exe",
)


def running_apps(skip: tuple[str, ...] = SKIP_APPS) -> list[str]:
    """Exe names of apps with a visible, titled top-level window (for the app picker)."""
    if sys.platform != "win32":
        return []
    user32 = ctypes.windll.user32
    found: set[str] = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            exe = _exe_of_window(hwnd)
            if exe and exe not in skip:
                found.add(exe)
        return True

    user32.EnumWindows(visit, 0)
    return sorted(found)
