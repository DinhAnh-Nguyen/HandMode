import ctypes
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def test_input_struct_size_matches_win32():
    from handmode.actions.input_win import INPUT

    assert ctypes.sizeof(INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_screen_size_positive():
    from handmode.actions.input_win import screen_size

    w, h = screen_size()
    assert w > 0 and h > 0


def test_ctrl_scroll_releases_ctrl_even_when_wheel_send_fails():
    from handmode.actions.input_win import INPUT_KEYBOARD, WinInput

    sent = []

    def fake_send(*inputs):
        sent.append(inputs)
        if len(inputs) == 2:
            raise OSError("boom")

    w = WinInput.__new__(WinInput)
    w._send = fake_send
    try:
        w.ctrl_scroll(120)
    except OSError:
        pass
    last = sent[-1]
    assert len(last) == 1 and last[0].type == INPUT_KEYBOARD
    assert last[0].ki.dwFlags & 0x0002  # KEYEVENTF_KEYUP
