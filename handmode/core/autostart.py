"""Start HandMode with Windows: a value under HKCU\...\Run (no admin needed)."""

from __future__ import annotations

import sys

from handmode.core.frozen import autostart_command

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "HandMode"


def command() -> str:
    return autostart_command()  # no console window, from source or the packaged exe


def is_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, NAME)
            return True
    except OSError:
        return False


def set_enabled(on: bool) -> None:
    if sys.platform != "win32":
        return
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass
