"""Text box focus detection (Part 2 typing helper).

Polls Windows UI Automation for the focused element a few times per second and
publishes ``text.focus {rect: [x, y, w, h]}`` (physical pixels) when a text box gets
focus, and ``text.blur {}`` when it loses it. The UI shows a Keyboard / Voice bubble
next to the box. Polling (instead of UIA focus-changed events) keeps it simple and
robust; 4 Hz is plenty for a prompt.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent

log = logging.getLogger(__name__)

POLL_S = 0.25
TEXT_TYPES = {"EditControl"}


@dataclass(frozen=True)
class Focused:
    key: tuple  # identifies the element (runtime id), so we only publish on change
    rect: tuple[int, int, int, int]  # x, y, w, h in physical pixels
    is_text: bool


Probe = Callable[[], Focused | None]


def uia_probe(ignore_own_process: bool = True) -> Probe:
    """Real probe using the ``uiautomation`` package (Windows only)."""
    import uiautomation as auto

    own_pid = os.getpid()

    def probe() -> Focused | None:
        try:
            c = auto.GetFocusedControl()
            if c is None:
                return None
            if ignore_own_process and c.ProcessId == own_pid:
                return None  # our own settings boxes do not need a keyboard prompt
            is_text = c.ControlTypeName in TEXT_TYPES
            if is_text:
                try:
                    vp = c.GetValuePattern()  # type: ignore[attr-defined]
                    if vp is not None and vp.IsReadOnly:
                        is_text = False
                except Exception:  # no ValuePattern: assume editable
                    pass
            r = c.BoundingRectangle
            rect = (r.left, r.top, r.right - r.left, r.bottom - r.top)
            if rect[2] <= 0 or rect[3] <= 0:
                is_text = False
            return Focused(tuple(c.GetRuntimeId() or ()) or (id(c),), rect, is_text)
        except Exception:  # UIA throws on elevated or closing windows
            return None

    return probe


class FocusWatcher:
    def __init__(self, bus: EventBus, cfg: Config, probe: Probe | None = None) -> None:
        self.bus = bus
        self.cfg = cfg
        self._probe = probe
        self._current: Focused | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def wanted(self) -> bool:
        c = self.cfg
        prompt = c.get("keyboard_prompt_enabled", True) or c.get("voice_typing_enabled", True)
        return bool(c.get("enabled", True) and prompt)

    def poll_once(self) -> None:
        found = self._probe() if (self._probe and self.wanted()) else None
        if found is not None and not found.is_text:
            found = None
        cur = self._current
        if found is None:
            if cur is not None:
                self._current = None
                self.bus.publish(GestureEvent("text.blur", time.monotonic(), {}))
            return
        if cur is None or cur.key != found.key or cur.rect != found.rect:
            self._current = found
            self.bus.publish(
                GestureEvent("text.focus", time.monotonic(), {"rect": list(found.rect)})
            )

    def start(self) -> FocusWatcher:
        self._thread = threading.Thread(target=self._run, name="uia-focus", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(1.0)

    def _run(self) -> None:
        init = None
        if self._probe is None and sys.platform == "win32":
            import uiautomation as auto

            init = auto.UIAutomationInitializerInThread()
            self._probe = uia_probe()
        try:
            while not self._stop.wait(POLL_S):
                try:
                    self.poll_once()
                except Exception:
                    log.exception("focus probe failed")
        finally:
            if init is not None:
                del init


def start_focus(bus: EventBus, cfg: Config) -> FocusWatcher | None:
    """Start text-focus detection on Windows. Returns None elsewhere."""
    if sys.platform != "win32":
        return None
    return FocusWatcher(bus, cfg).start()
