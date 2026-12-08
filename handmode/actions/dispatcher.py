"""Dispatcher: turns bus GestureEvents into InputBackend calls.

It is the only place that drives the OS. Recognizers never call the backend.
Event payloads follow AGENTS.md section 5. Units:
- x, y: normalized 0..1 (already mirrored). Mapped to the active screen here.
- scroll.dy: wheel units, 120 = one notch, positive = up (Windows convention).
- zoom.delta: wheel units, positive = zoom in.
- scrub: one arrow key per event (the recognizer emits events at rate_hz).
- keyboard.toggle: shows / hides the Windows touch keyboard.
- voice.toggle: starts / stops Windows voice typing (Win+H).
- hover.rect {x, y, w, h} (physical px, from uia/hover.py): magnetic snap target.
- custom {gesture_id, action}: action string from actions/custom_actions.py
  (keys:, launch:, text:, macro:). Per-app profiles: the gesture's ``apps`` /
  ``app_actions`` in cfg["custom_gestures"] pick the action for the foreground app.
"""

from __future__ import annotations

import logging
import subprocess
import sys
from collections.abc import Callable

from handmode.actions.custom_actions import (
    Launcher,
    default_launcher,
    resolve_action,
    run_action,
    uses_apps,
)
from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent, InputBackend

log = logging.getLogger(__name__)

ScreenFn = Callable[[], tuple[int, int]]


_TABTIP = r"C:\Program Files\Common Files\microsoft shared\ink\TabTip.exe"
_CLSID_UIHOSTNOLAUNCH = "{4CE576FA-83DC-4F88-951C-9D0782B4E376}"
_IID_ITIPINVOCATION = "{37C994E7-432B-4834-A2F7-DCE1F13B834B}"


class OnScreenKeyboard:
    """Show / hide the Windows touch keyboard (TabTip).

    Uses the ITipInvocation::Toggle COM call, which works without admin rights.
    (osk.exe cannot be closed by a normal-privilege app, so we do not use it.)
    """

    def _guid(self, text: str):
        import ctypes

        class GUID(ctypes.Structure):
            _fields_ = [
                ("d1", ctypes.c_ulong),
                ("d2", ctypes.c_ushort),
                ("d3", ctypes.c_ushort),
                ("d4", ctypes.c_ubyte * 8),
            ]

        g = GUID()
        ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g))
        return g

    def toggle(self) -> None:
        if sys.platform != "win32":
            log.info("keyboard toggle ignored: not Windows")
            return
        import ctypes
        import os

        if not any("tabtip.exe" in line.lower() for line in _tasklist()):
            if os.path.exists(_TABTIP):
                os.startfile(_TABTIP)  # noqa: S606 (fixed system path)
                import time

                time.sleep(0.4)
        ole32 = ctypes.oledll.ole32
        ole32.CoInitialize(None)
        ptr = ctypes.c_void_p()
        clsid, iid = self._guid(_CLSID_UIHOSTNOLAUNCH), self._guid(_IID_ITIPINVOCATION)
        try:
            ole32.CoCreateInstance(
                ctypes.byref(clsid), None, 4, ctypes.byref(iid), ctypes.byref(ptr)
            )
        except OSError:
            log.exception("touch keyboard COM unavailable")
            return
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        toggle = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)(vtbl[3])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
        toggle(ptr, ctypes.windll.user32.GetDesktopWindow())
        release(ptr)


def _tasklist() -> list[str]:
    out = subprocess.run(
        ["tasklist", "/NH"],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout
    return out.splitlines()


MAGNET_MAX_PX = 320  # only snap to targets smaller than this (buttons, links)
MAGNET_MARGIN_PX = 12

SNAP_KEYS = {"left": "win+left", "right": "win+right", "up": "win+up", "down": "win+down"}
CLOSE_KEYS = {"tab": "ctrl+w", "window": "alt+f4"}


class Dispatcher:
    def __init__(
        self,
        bus: EventBus,
        backend: InputBackend,
        cfg: Config,
        screen: ScreenFn,
        osk: OnScreenKeyboard | None = None,
        launcher: Launcher = default_launcher,
        foreground: Callable[[], str | None] | None = None,
    ) -> None:
        self.bus = bus
        self.launcher = launcher
        self.foreground = foreground or _foreground_app
        self.backend = backend
        self.cfg = cfg
        self.screen = screen
        self.osk = osk or OnScreenKeyboard()
        self._held: set[str] = set()
        self._hover: tuple[int, int, int, int] | None = None
        self._unsubs: list[Callable[[], None]] = []
        self._handlers: dict[str, Callable[[GestureEvent], None]] = {
            "cursor.move": self._on_move,
            "click.down": self._on_click_down,
            "click.up": self._on_click_up,
            "click.right": self._on_click_right,
            "scroll": self._on_scroll,
            "scrub": self._on_scrub,
            "zoom": self._on_zoom,
            "close.confirm": self._on_close,
            "close.undo": self._on_undo,
            "tab.switch": self._on_tab,
            "snap": self._on_snap,
            "keyboard.toggle": self._on_keyboard,
            "voice.toggle": self._on_voice,
            "custom": self._on_custom,
            "hover.rect": self._on_hover,
        }

    # lifecycle ---------------------------------------------------------
    def attach(self) -> Dispatcher:
        self._unsubs.append(self.bus.subscribe("*", self.handle))
        self._unsubs.append(self.cfg.on_change(self._on_config))
        return self

    def detach(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self.release_all()

    def release_all(self) -> None:
        """Release any held mouse button. Called on disable / panic."""
        for button in list(self._held):
            self.backend.mouse_up(button)
        self._held.clear()
        release_modifiers = getattr(self.backend, "release_modifiers", None)
        if release_modifiers is not None:
            release_modifiers()

    def _on_config(self, key: str, value: object) -> None:
        if key == "enabled" and not value:
            self.release_all()

    # routing -----------------------------------------------------------
    def handle(self, event: GestureEvent) -> None:
        if not self.cfg.get("enabled", True):
            return
        handler = self._handlers.get(event.name)
        if handler is None:
            return
        try:
            handler(event)
        except Exception:
            log.exception("dispatch failed for %s", event.name)

    def to_px(self, x: float, y: float) -> tuple[int, int]:
        w, h = self.screen()
        x = min(max(x, 0.0), 1.0)
        y = min(max(y, 0.0), 1.0)
        return round(x * (w - 1)), round(y * (h - 1))

    def snap(self, px: int, py: int) -> tuple[int, int]:
        """Magnetic snap: pull the cursor toward the center of a small hovered target."""
        rect = self._hover
        if rect is None or not self.cfg.get("magnetic_snap_enabled", True):
            return px, py
        x, y, w, h = rect
        if w > MAGNET_MAX_PX or h > MAGNET_MAX_PX:
            return px, py
        m = MAGNET_MARGIN_PX
        if not (x - m <= px <= x + w + m and y - m <= py <= y + h + m):
            return px, py
        k = min(max(float(self.cfg.get("magnet_strength", 0.45)), 0.0), 1.0)
        cx, cy = x + w / 2, y + h / 2
        return round(px + (cx - px) * k), round(py + (cy - py) * k)

    def _move_to(self, data: dict) -> None:
        if "x" in data and "y" in data:
            self.backend.move_cursor(*self.snap(*self.to_px(data["x"], data["y"])))

    def _on_hover(self, e: GestureEvent) -> None:
        d = e.data
        self._hover = (int(d["x"]), int(d["y"]), int(d["w"]), int(d["h"])) if d else None

    def _on_move(self, e: GestureEvent) -> None:
        self._move_to(e.data)

    def _on_click_down(self, e: GestureEvent) -> None:
        self._move_to(e.data)
        if "left" not in self._held:
            self.backend.mouse_down("left")
            self._held.add("left")

    def _on_click_up(self, e: GestureEvent) -> None:
        self._move_to(e.data)
        if "left" in self._held:
            self.backend.mouse_up("left")
            self._held.discard("left")

    def _on_click_right(self, e: GestureEvent) -> None:
        self._move_to(e.data)
        self.backend.mouse_down("right")
        self.backend.mouse_up("right")

    def _on_scroll(self, e: GestureEvent) -> None:
        dy = int(e.data.get("dy", 0))
        dx = int(e.data.get("dx", 0))
        if dy or dx:
            self.backend.scroll(dy, dx)

    def _on_scrub(self, e: GestureEvent) -> None:
        direction = e.data.get("direction", 0)
        if direction:
            self.backend.keys("right" if direction > 0 else "left")

    def _on_zoom(self, e: GestureEvent) -> None:
        delta = int(e.data.get("delta", 0))
        if not delta:
            return
        ctrl_scroll = getattr(self.backend, "ctrl_scroll", None)
        if ctrl_scroll is not None:
            ctrl_scroll(delta)
        else:
            self.backend.keys("ctrl+=" if delta > 0 else "ctrl+-")

    def _on_undo(self, e: GestureEvent) -> None:
        self.backend.keys("ctrl+shift+t")  # reopen the last closed tab

    def _on_tab(self, e: GestureEvent) -> None:
        prev = e.data.get("direction") == "prev"
        self.backend.keys("ctrl+shift+tab" if prev else "ctrl+tab")

    def _on_close(self, e: GestureEvent) -> None:
        combo = CLOSE_KEYS.get(e.data.get("target", "tab"))
        if combo:
            self.backend.keys(combo)

    def _on_snap(self, e: GestureEvent) -> None:
        combo = SNAP_KEYS.get(e.data.get("direction", ""))
        if combo:
            self.backend.keys(combo)

    def _on_keyboard(self, e: GestureEvent) -> None:
        # rock_on_keyboard_enabled gates the gesture (in gestures/rock_on.py); the
        # typing bubble's Keyboard button must always work, so no gate here.
        self.osk.toggle()

    def _on_voice(self, e: GestureEvent) -> None:
        if self.cfg.get("voice_typing_enabled", True):
            self.backend.keys("win+h")  # Windows voice typing (starts / stops)

    def _on_custom(self, e: GestureEvent) -> None:
        fallback = e.data.get("action")
        fallback = fallback if isinstance(fallback, str) else ""
        gid = e.data.get("gesture_id")
        gesture = next(
            (g for g in self.cfg.get("custom_gestures", []) or [] if g.get("id") == gid), None
        )
        app = self.foreground() if gesture is not None and uses_apps(gesture) else None
        action = resolve_action(gesture, fallback, app)  # per-app profiles
        if action:
            run_action(action, self.backend, self.launcher)


def _foreground_app() -> str | None:
    from handmode.uia.foreground import foreground_app

    return foreground_app()


def default_backend(fake: bool = False) -> InputBackend:
    if fake or sys.platform != "win32":
        from handmode.actions.fake_input import FakeInput

        return FakeInput(echo=True)
    from handmode.actions.input_win import WinInput

    return WinInput()


def default_screen() -> tuple[int, int]:
    if sys.platform == "win32":
        from handmode.actions.input_win import screen_size

        return screen_size()
    return (1920, 1080)
