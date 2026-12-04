import threading
import time

from handmode.core.bus import EventBus
from handmode.core.contracts import GestureEvent


def test_exact_prefix_and_wildcard_subscriptions():
    bus = EventBus()
    exact, prefix, anything = [], [], []
    bus.subscribe("click.down", exact.append)
    bus.subscribe("click.*", prefix.append)
    bus.subscribe("*", anything.append)
    bus.publish(GestureEvent("click.down", 0.0, {"x": 0.5, "y": 0.5}))
    bus.publish(GestureEvent("scroll", 0.1, {"dy": 3}))
    assert bus.dispatch_pending() == 2
    assert [e.name for e in exact] == ["click.down"]
    assert [e.name for e in prefix] == ["click.down"]
    assert [e.name for e in anything] == ["click.down", "scroll"]


def test_unsubscribe_and_bad_handler_does_not_break_bus():
    bus = EventBus()
    got = []

    def boom(_):
        raise RuntimeError("bad handler")

    bus.subscribe("scroll", boom)
    unsub = bus.subscribe("scroll", got.append)
    bus.publish(GestureEvent("scroll", 0.0))
    bus.dispatch_pending()
    unsub()
    bus.publish(GestureEvent("scroll", 0.1))
    bus.dispatch_pending()
    assert len(got) == 1


def test_background_thread_delivers():
    bus = EventBus()
    done = threading.Event()
    bus.subscribe("mode.changed", lambda e: done.set())
    bus.start()
    try:
        bus.publish(
            GestureEvent("mode.changed", time.monotonic(), {"old": "IDLE", "new": "POINTER"})
        )
        assert done.wait(1.0)
    finally:
        bus.stop()
