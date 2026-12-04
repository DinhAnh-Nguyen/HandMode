"""Global panic hotkey (default Ctrl+Alt+G): always turns gesture mode off.

Uses Win32 RegisterHotKey on its own thread with a message loop, so it works
no matter which window has focus and whatever state the gesture engine is in.
"""

from __future__ import annotations

import ctypes
import sys
import threading
from collections.abc import Callable
from ctypes import wintypes

MOD = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8}
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
HOTKEY_ID = 0xBEEF


def parse(combo: str) -> tuple[int, int]:
    """'ctrl+alt+g' -> (modifier flags, virtual key code)."""
    mods, vk = MOD_NOREPEAT, 0
    for part in combo.lower().split("+"):
        part = part.strip()
        if part in MOD:
            mods |= MOD[part]
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        else:
            raise ValueError(f"Unsupported hotkey part: {part!r}")
    if not vk:
        raise ValueError(f"Hotkey needs a key: {combo!r}")
    return mods, vk


def start_panic_hotkey(combo: str, on_press: Callable[[], None]) -> threading.Thread | None:
    """Register the hotkey on a daemon thread. Returns None off Windows."""
    if sys.platform != "win32":
        return None
    mods, vk = parse(combo)
    ready = threading.Event()
    ok: list[bool] = []

    def loop() -> None:
        user32 = ctypes.windll.user32
        ok.append(bool(user32.RegisterHotKey(None, HOTKEY_ID, mods, vk)))
        ready.set()
        if not ok[0]:
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                on_press()

    thread = threading.Thread(target=loop, name="panic-hotkey", daemon=True)
    thread.start()
    ready.wait(2.0)
    if not ok or not ok[0]:
        print(f"WARNING: could not register panic hotkey {combo} (in use by another app?)")
    return thread
