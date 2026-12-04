from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.uia.focus import Focused, FocusWatcher


def make(seq):
    bus, cfg = EventBus(), Config()
    it = iter(seq)
    watcher = FocusWatcher(bus, cfg, probe=lambda: next(it))
    out = []
    bus.subscribe("text.*", out.append)
    return bus, cfg, watcher, out


def test_focus_then_blur_published_once_each():
    box = Focused(("a",), (100, 200, 300, 30), True)
    bus, _, w, out = make([box, box, None, None])
    for _ in range(4):
        w.poll_once()
    bus.dispatch_pending()
    assert [(e.name, e.data) for e in out] == [
        ("text.focus", {"rect": [100, 200, 300, 30]}),
        ("text.blur", {}),
    ]


def test_non_text_focus_counts_as_blur_and_moving_box_refocuses():
    box = Focused(("a",), (100, 200, 300, 30), True)
    moved = Focused(("a",), (100, 260, 300, 30), True)
    button = Focused(("b",), (0, 0, 50, 20), False)
    bus, _, w, out = make([box, moved, button])
    for _ in range(3):
        w.poll_once()
    bus.dispatch_pending()
    assert [e.name for e in out] == ["text.focus", "text.focus", "text.blur"]


def test_disabled_prompts_publish_nothing():
    box = Focused(("a",), (1, 2, 3, 4), True)
    bus, cfg, w, out = make([box])
    cfg.set("keyboard_prompt_enabled", False)
    cfg.set("voice_typing_enabled", False)
    w.poll_once()
    bus.dispatch_pending()
    assert out == []
