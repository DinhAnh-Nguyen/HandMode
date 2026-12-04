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
