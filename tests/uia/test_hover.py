from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent
from handmode.uia.hover import HoverTracker


def make(probe):
    bus, cfg = EventBus(), Config()
    hover = HoverTracker(bus, cfg, screen=lambda: (1001, 501), probe=probe).attach()
    out = []
    bus.subscribe("hover.rect", out.append)
    return bus, cfg, hover, out


def move(bus, x, y):
    bus.publish(GestureEvent("cursor.move", 0.0, {"x": x, "y": y}))
    bus.dispatch_pending()


def test_publishes_rect_once_and_clears():
    seen = []

    def probe(x, y):
        seen.append((x, y))
        return (100, 100, 80, 30) if x < 500 else None

    bus, _, hover, out = make(probe)
    move(bus, 0.1, 0.5)
    hover.poll_once()
    hover.poll_once()  # same rect: no duplicate event
    move(bus, 0.9, 0.5)
    hover.poll_once()
    bus.dispatch_pending()
    assert seen[0] == (100, 250)
    assert [e.data for e in out] == [{"x": 100, "y": 100, "w": 80, "h": 30}, {}]


def test_disabled_clears_highlight():
    bus, cfg, hover, out = make(lambda x, y: (1, 2, 3, 4))
    move(bus, 0.5, 0.5)
    hover.poll_once()
    cfg.set("hover_highlight_enabled", False)
    hover.poll_once()
    bus.dispatch_pending()
    assert [e.data for e in out] == [{"x": 1, "y": 2, "w": 3, "h": 4}, {}]


def test_mode_off_clears_highlight():
    bus, _, hover, out = make(lambda x, y: (1, 2, 3, 4))
    move(bus, 0.5, 0.5)
    hover.poll_once()
    bus.publish(GestureEvent("mode.changed", 0.0, {"old": "POINTER", "new": "OFF"}))
    bus.dispatch_pending()
    bus.dispatch_pending()
    assert out[-1].data == {}
