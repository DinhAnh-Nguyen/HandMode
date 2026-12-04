"""Thread-safe event bus.

Producers (recognizers, ModeMachine, UIA) call ``publish`` from any thread.
Events are queued and delivered to subscribers either by the dispatcher thread
(``start``) or synchronously in tests (``dispatch_pending``).
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable

from handmode.core.contracts import GestureEvent

log = logging.getLogger(__name__)

Handler = Callable[[GestureEvent], None]
ANY = "*"


class EventBus:
    def __init__(self) -> None:
        self._queue: queue.Queue[GestureEvent | None] = queue.Queue()
        self._subs: dict[str, list[Handler]] = {}
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def subscribe(self, name: str, handler: Handler) -> Callable[[], None]:
        """Subscribe to an event name, a prefix like ``"click.*"`` or ``"*"``.

        Returns a function that unsubscribes.
        """
        with self._lock:
            self._subs.setdefault(name, []).append(handler)

        def unsubscribe() -> None:
            with self._lock:
                handlers = self._subs.get(name, [])
                if handler in handlers:
                    handlers.remove(handler)

        return unsubscribe

    def publish(self, event: GestureEvent) -> None:
        self._queue.put(event)

    def _handlers_for(self, name: str) -> list[Handler]:
        with self._lock:
            out: list[Handler] = []
            for key, handlers in self._subs.items():
                if key == name or key == ANY:
                    out.extend(handlers)
                elif key.endswith(".*") and name.startswith(key[:-1]):
                    out.extend(handlers)
            return out

    def _deliver(self, event: GestureEvent) -> None:
        for handler in self._handlers_for(event.name):
            try:
                handler(event)
            except Exception:  # a bad handler must never kill the bus
                log.exception("bus handler failed for %s", event.name)

    def dispatch_pending(self) -> int:
        """Deliver every queued event on the calling thread. Returns the count."""
        n = 0
        while True:
            try:
                event = self._queue.get_nowait()
            except queue.Empty:
                return n
            if event is not None:
                self._deliver(event)
                n += 1

    def start(self) -> None:
        """Start the background dispatcher thread."""
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="bus", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 1.0) -> None:
        if self._thread:
            self._queue.put(None)
            self._thread.join(timeout)
            self._thread = None

    def _run(self) -> None:
        while True:
            event = self._queue.get()
            if event is None:
                return
            self._deliver(event)


bus = EventBus()
