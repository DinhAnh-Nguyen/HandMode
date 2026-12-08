"""Moves bus events onto the Qt main thread.

Bus handlers run on the dispatcher thread. Qt widgets must only be touched on the
GUI thread, so the bridge re-emits each event as a Qt signal (queued connection).
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent


class UiBridge(QObject):
    gesture = Signal(object)  # GestureEvent
    config_changed = Signal(str, object)

    def __init__(self, bus: EventBus, cfg: Config) -> None:
        super().__init__()
        self.bus = bus
        self.cfg = cfg
        self._unsubs: list[Callable[[], None]] = [
            bus.subscribe("*", self.gesture.emit),
            cfg.on_change(self.config_changed.emit),
        ]

    def close(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    def inject(self, event: GestureEvent) -> None:
        """For demos and tests: show an event in the UI without the bus."""
        self.gesture.emit(event)
