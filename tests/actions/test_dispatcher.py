from handmode.actions.dispatcher import Dispatcher
from handmode.actions.fake_input import FakeInput
from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent


class FakeOsk:
    def __init__(self):
        self.toggles = 0

    def toggle(self):
        self.toggles += 1


def setup():
    bus, fake, cfg, osk = EventBus(), FakeInput(), Config(), FakeOsk()
    d = Dispatcher(bus, fake, cfg, screen=lambda: (1001, 501), osk=osk).attach()
    return bus, fake, cfg, osk, d


def send(bus, name, **data):
    bus.publish(GestureEvent(name, 0.0, data))
    bus.dispatch_pending()


def test_cursor_maps_to_pixels_and_clamps():
    bus, fake, *_ = setup()
    send(bus, "cursor.move", x=0.5, y=0.5)
    send(bus, "cursor.move", x=1.4, y=-0.2)
    assert fake.calls == [("move_cursor", (500, 250)), ("move_cursor", (1000, 0))]


def test_click_and_drag_sequence():
    bus, fake, *_ = setup()
    send(bus, "click.down", x=0.1, y=0.1, method="pinch")
    send(bus, "click.down", x=0.1, y=0.1, method="pinch")  # duplicate down ignored
    send(bus, "cursor.move", x=0.2, y=0.1)
    send(bus, "click.up", x=0.2, y=0.1, method="pinch")
    assert fake.names() == [
        "move_cursor",
        "mouse_down",
        "move_cursor",
        "move_cursor",
        "move_cursor",
        "mouse_up",
    ]


def test_close_undo_reopens_tab():
    bus, fake, *_ = setup()
    send(bus, "close.undo")
    assert fake.calls == [("keys", ("ctrl+shift+t",))]


def test_tab_switch_next_and_prev():
    bus, fake, *_ = setup()
    send(bus, "tab.switch", direction="next")
    send(bus, "tab.switch", direction="prev")
    assert fake.calls == [("keys", ("ctrl+tab",)), ("keys", ("ctrl+shift+tab",))]


def test_keys_for_close_snap_scrub_zoom_scroll():
    bus, fake, *_ = setup()
    send(bus, "close.confirm", target="tab")
    send(bus, "close.confirm", target="window")
    send(bus, "close.pending", target="tab")  # no action until confirm
    send(bus, "snap", direction="left")
    send(bus, "scrub", direction=1, rate_hz=4)
    send(bus, "zoom", delta=-120)
    send(bus, "scroll", dy=240)
    assert fake.calls == [
        ("keys", ("ctrl+w",)),
        ("keys", ("alt+f4",)),
        ("keys", ("win+left",)),
        ("keys", ("right",)),
        ("keys", ("ctrl+-",)),
        ("scroll", (240, 0)),
    ]


def test_keyboard_toggle():
    bus, _, _, osk, _ = setup()
    send(bus, "keyboard.toggle")
    assert osk.toggles == 1


def test_disabled_drops_events_and_releases_held_button():
    bus, fake, cfg, *_ = setup()
    send(bus, "click.down", x=0.5, y=0.5, method="pinch")
    cfg.set("enabled", False)
    send(bus, "cursor.move", x=0.1, y=0.1)
    assert fake.names() == ["move_cursor", "mouse_down", "mouse_up"]


def test_magnetic_snap_pulls_toward_small_target_only():
    bus, fake, cfg, *_ = setup()
    send(bus, "hover.rect", x=400, y=200, w=100, h=40)  # center (450, 220)
    send(bus, "cursor.move", x=0.41, y=0.42)  # (410, 210) inside -> pulled toward center
    send(bus, "cursor.move", x=0.1, y=0.1)  # far outside -> unchanged
    cfg.set("magnetic_snap_enabled", False)
    send(bus, "cursor.move", x=0.41, y=0.42)
    send(bus, "hover.rect")  # cleared
    cfg.set("magnetic_snap_enabled", True)
    send(bus, "cursor.move", x=0.41, y=0.42)
    moves = [args for name, args in fake.calls if name == "move_cursor"]
    assert moves[0] == (428, 214)
    assert moves[1:] == [(100, 50), (410, 210), (410, 210)]


def test_voice_toggle_presses_win_h():
    bus, fake, cfg, *_ = setup()
    send(bus, "voice.toggle")
    cfg.set("voice_typing_enabled", False)
    send(bus, "voice.toggle")
    assert fake.calls == [("keys", ("win+h",))]


def test_scroll_never_presses_keys_or_modifiers():
    bus, fake, *_ = setup()
    for dy in (120, -120, 240):
        send(bus, "scroll", dy=dy)
    assert fake.names() == ["scroll"] * 3
    assert not any(c[0] == "keys" for c in fake.calls)


def test_zoom_uses_ctrl_scroll_not_keys_and_release_all_clears_modifiers():
    bus, fake, cfg, osk, d = setup()
    calls = []
    fake.ctrl_scroll = lambda dy: calls.append(("ctrl_scroll", dy))
    fake.release_modifiers = lambda: calls.append(("release_modifiers",))
    send(bus, "zoom", delta=120)
    d.release_all()
    assert calls == [("ctrl_scroll", 120), ("release_modifiers",)]
    assert fake.calls == []
