"""Real InputBackend for Windows using SendInput via ctypes.

Note (UIPI): windows running as admin ignore input from a non-elevated HandMode.
We document this and never auto-elevate.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from handmode.actions.keymap import EXTENDED, parse_combo

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_RETURN = 0x0D
VK_CONTROL = 0x11

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


_BUTTONS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


def _mouse(flags: int, data: int = 0) -> INPUT:
    inp = INPUT(type=INPUT_MOUSE)
    inp.mi = MOUSEINPUT(0, 0, ctypes.c_uint32(data).value, flags, 0, 0)
    return inp


def _key(vk: int, up: bool) -> INPUT:
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED else 0)
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(vk, 0, flags, 0, 0)
    return inp


def _unicode(unit: int, up: bool) -> INPUT:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0), 0, 0)
    return inp


def text_inputs(text: str) -> list[INPUT]:
    """Key events that type ``text`` (any language, emoji as UTF-16 surrogate pairs)."""
    out: list[INPUT] = []
    for ch in text.replace("\r\n", "\n"):
        if ch == "\n":
            out += [_key(VK_RETURN, False), _key(VK_RETURN, True)]
            continue
        data = ch.encode("utf-16-le")
        for i in range(0, len(data), 2):
            unit = int.from_bytes(data[i : i + 2], "little")
            out += [_unicode(unit, False), _unicode(unit, True)]
    return out


def screen_size() -> tuple[int, int]:
    """Primary monitor size in physical pixels (call after DPI awareness is set)."""
    user32 = ctypes.windll.user32
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


class WinInput:
    """InputBackend implementation. Construct only on Windows."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("WinInput only works on Windows")
        self._user32 = ctypes.windll.user32
        self._user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
        self._user32.SendInput.restype = wintypes.UINT

    def _send(self, *inputs: INPUT) -> None:
        arr = (INPUT * len(inputs))(*inputs)
        self._user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def move_cursor(self, x_px: int, y_px: int) -> None:
        self._user32.SetCursorPos(int(x_px), int(y_px))

    def mouse_down(self, button: str = "left") -> None:
        self._send(_mouse(_BUTTONS[button][0]))

    def mouse_up(self, button: str = "left") -> None:
        self._send(_mouse(_BUTTONS[button][1]))

    def scroll(self, dy: int, dx: int = 0) -> None:
        """dy/dx in wheel units: 120 = one notch. Positive dy scrolls up."""
        if dy:
            self._send(_mouse(MOUSEEVENTF_WHEEL, int(dy)))
        if dx:
            self._send(_mouse(MOUSEEVENTF_HWHEEL, int(dx)))

    def keys(self, combo: str) -> None:
        codes = parse_combo(combo)
        downs = [_key(vk, up=False) for vk in codes]
        ups = [_key(vk, up=True) for vk in reversed(codes)]
        self._send(*downs, *ups)

    def type_text(self, text: str) -> None:
        """Type text (custom gesture "text:" action). Not part of InputBackend."""
        events = text_inputs(text)
        if events:
            self._send(*events)

    def ctrl_scroll(self, dy: int) -> None:
        """Ctrl + wheel (zoom). Ctrl is always released, even if the wheel send fails."""
        try:
            self._send(_key(VK_CONTROL, False), _mouse(MOUSEEVENTF_WHEEL, int(dy)))
        finally:
            self._send(_key(VK_CONTROL, True))

    def release_modifiers(self) -> None:
        """Safety net: make sure Ctrl is not left held by an injected key-down."""
        self._send(_key(VK_CONTROL, True))
