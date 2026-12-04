"""Hover highlight: find the clickable UI element under the gesture cursor.

Listens to ``cursor.move`` and publishes ``hover.rect`` with the element's bounding
box in physical screen pixels ``{x, y, w, h}``, or ``{}`` when there is nothing
clickable. The overlay draws it; the dispatcher can use it for magnetic snap.

UI Automation calls can take tens of milliseconds, so they run on a worker thread
that only ever looks at the latest cursor position (old positions are dropped).
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable

from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent

log = logging.getLogger(__name__)

Rect = tuple[int, int, int, int]  # x, y, w, h in physical pixels
Probe = Callable[[int, int], Rect | None]
ScreenFn = Callable[[], tuple[int, int]]

CLICKABLE = {
    "ButtonControl",
    "HyperlinkControl",
    "MenuItemControl",
    "TabItemControl",
    "ListItemControl",
    "CheckBoxControl",
    "RadioButtonControl",
    "ComboBoxControl",
    "SplitButtonControl",
    "TreeItemControl",
    "EditControl",
}
MAX_SCREEN_FRACTION = 0.25  # ignore huge elements (whole panes, documents)
MAX_PARENT_HOPS = 3  # text inside a button/link: walk up to the clickable parent


def uia_probe(screen: ScreenFn) -> Probe:
    """Real probe using the ``uiautomation`` package (Windows only)."""
    import uiautomation as auto

    def probe(x: int, y: int) -> Rect | None:
        try:
            control = auto.ControlFromPoint(x, y)
        except Exception:  # UIA can throw on elevated or dying windows
            return None
        w_screen, h_screen = screen()
        max_area = w_screen * h_screen * MAX_SCREEN_FRACTION
        for _ in range(MAX_PARENT_HOPS + 1):
            if control is None:
                return None
            if control.ControlTypeName in CLICKABLE:
                r = control.BoundingRectangle
                w, h = r.right - r.left, r.bottom - r.top
                if 0 < w * h <= max_area:
                    return (r.left, r.top, w, h)
                return None
            control = control.GetParentControl()
        return None

    return probe


class HoverTracker:
    def __init__(
        self,
        bus: EventBus,
        cfg: Config,
        screen: ScreenFn,
        probe: Probe | None = None,
    ) -> None:
        self.bus = bus
        self.cfg = cfg
        self.screen = screen
        self._probe = probe
        self._latest: tuple[float, float] | None = None
        self._last_rect: Rect | None = None
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._unsubs: list[Callable[[], None]] = []

    def attach(self) -> HoverTracker:
        self._unsubs.append(self.bus.subscribe("cursor.move", self._on_move))
        self._unsubs.append(self.bus.subscribe("mode.changed", self._on_mode))
        return self

    def start(self) -> HoverTracker:
        """Attach and run the probe loop on a worker thread."""
        self.attach()
        self._thread = threading.Thread(target=self._run, name="uia-hover", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(1.0)

    def _on_move(self, e: GestureEvent) -> None:
        if "x" in e.data and "y" in e.data:
            self._latest = (float(e.data["x"]), float(e.data["y"]))
            self._wake.set()

    def _on_mode(self, e: GestureEvent) -> None:
        if str(e.data.get("new", "")).split(".")[-1] in ("OFF", "IDLE"):
            self._latest = None
            self._publish(None)

    def _publish(self, rect: Rect | None) -> None:
        if rect == self._last_rect:
            return
        self._last_rect = rect
        data = dict(zip(("x", "y", "w", "h"), rect, strict=True)) if rect else {}
        self.bus.publish(GestureEvent("hover.rect", time.monotonic(), data))

    def poll_once(self) -> Rect | None:
        """Probe the latest cursor position once and publish if it changed."""
        if not self.cfg.get("hover_highlight_enabled", True) or not self.cfg.get("enabled", True):
            self._publish(None)
            return None
        latest = self._latest
        if latest is None or self._probe is None:
            return None
        w, h = self.screen()
        x = round(min(max(latest[0], 0.0), 1.0) * (w - 1))
        y = round(min(max(latest[1], 0.0), 1.0) * (h - 1))
        rect = self._probe(x, y)
        self._publish(rect)
        return rect

    def _run(self) -> None:
        interval = 1.0 / 15  # at most 15 probes per second
        init = None
        if self._probe is None and sys.platform == "win32":
            import uiautomation as auto

            init = auto.UIAutomationInitializerInThread()
            self._probe = uia_probe(self.screen)
        try:
            while not self._stop.is_set():
                self._wake.wait(0.5)
                self._wake.clear()
                if self._stop.is_set():
                    break
                started = time.monotonic()
                try:
                    self.poll_once()
                except Exception:
                    log.exception("hover probe failed")
                spent = time.monotonic() - started
                if spent < interval:
                    time.sleep(interval - spent)
        finally:
            if init is not None:
                del init


def start_hover(bus: EventBus, cfg: Config, screen: ScreenFn) -> HoverTracker | None:
    """Start hover tracking on Windows. Returns None elsewhere."""
    if sys.platform != "win32":
        return None
    return HoverTracker(bus, cfg, screen).start()
