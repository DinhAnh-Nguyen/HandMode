"""Dispatcher: turns bus GestureEvents into InputBackend calls.

It is the only place that drives the OS. Recognizers never call the backend.
Event payloads follow AGENTS.md section 5. Units:
- x, y: normalized 0..1 (already mirrored). Mapped to the active screen here.
- scroll.dy: wheel units, 120 = one notch, positive = up (Windows convention).
- zoom.delta: wheel units, positive = zoom in.
- scrub: one arrow key per event (the recognizer emits events at rate_hz).
"""

from __future__ import annotations

import logging
import subprocess
import sys
from collections.abc import Callable

from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent, InputBackend

log = logging.getLogger(__name__)

ScreenFn = Callable[[], tuple[int, int]]


class OnScreenKeyboard:
    """Toggle the Windows on-screen keyboard (osk.exe)."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None

    def is_running(self) -> bool:
        if sys.platform != "win32":
            return False
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq osk.exe", "/NH"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        return "osk.exe" in out.lower()

    def toggle(self) -> None:
        if sys.platform != "win32":
            log.info("osk toggle ignored: not Windows")
            return
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if self.is_running():
            subprocess.run(
                ["taskkill", "/IM", "osk.exe", "/F"], capture_output=True, creationflags=flags
            )
        else:
            # osk.exe lives in System32; "start" handles the WOW64 redirection case.
            subprocess.Popen(["cmd", "/c", "start", "", "osk.exe"], creationflags=flags)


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
    ) -> None:
        self.bus = bus
        self.backend = backend
        self.cfg = cfg
        self.screen = screen
        self.osk = osk or OnScreenKeyboard()
        self._held: set[str] = set()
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
            "snap": self._on_snap,
            "keyboard.toggle": self._on_keyboard,
            "custom": self._on_custom,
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

    def _move_to(self, data: dict) -> None:
        if "x" in data and "y" in data:
            self.backend.move_cursor(*self.to_px(data["x"], data["y"]))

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

    def _on_close(self, e: GestureEvent) -> None:
        combo = CLOSE_KEYS.get(e.data.get("target", "tab"))
        if combo:
            self.backend.keys(combo)

    def _on_snap(self, e: GestureEvent) -> None:
        combo = SNAP_KEYS.get(e.data.get("direction", ""))
        if combo:
            self.backend.keys(combo)

    def _on_keyboard(self, e: GestureEvent) -> None:
        if self.cfg.get("rock_on_keyboard_enabled", True):
            self.osk.toggle()

    def _on_custom(self, e: GestureEvent) -> None:
        action = e.data.get("action")
        if isinstance(action, str) and action:
            self.backend.keys(action)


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
