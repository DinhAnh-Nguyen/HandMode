import sys

import pytest

from handmode.actions import custom_actions as ca
from handmode.actions.dispatcher import Dispatcher
from handmode.actions.fake_input import FakeInput
from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent


def run(text):
    fake, launched = FakeInput(), []
    ca.run_action(text, fake, launched.append, background=False)
    return fake.calls, launched


def test_bare_combo_and_keys_prefix():
    assert run("ctrl+c")[0] == [("keys", ("ctrl+c",))]
    assert run("keys: ctrl+shift+t")[0] == [("keys", ("ctrl+shift+t",))]


def test_launch_and_text():
    calls, launched = run("launch:notepad")
    assert calls == [] and launched == ["notepad"]
    assert run("text: hi there")[0] == [("type_text", (" hi there",))]  # text kept as typed


def test_macro_runs_steps_in_order():
    calls, launched = run("macro:keys:ctrl+l; text:github.com; keys:enter")
    assert calls == [("keys", ("ctrl+l",)), ("type_text", ("github.com",)), ("keys", ("enter",))]


def test_wait_is_capped():
    waits = []
    steps = ca.parse_action("macro:wait:99999;keys:a")
    ca.run_steps(steps, FakeInput(), lambda _: None, sleep=waits.append)
    assert waits == [ca.MAX_WAIT_MS / 1000]


@pytest.mark.parametrize(
    "text,ok",
    [
        ("ctrl+c", True),
        ("keys:ctrl+nope", False),
        ("launch:", False),
        ("", False),
        ("macro:keys:a;wait:x", False),
        ("macro:" + ";".join(["keys:a"] * 21), False),
        ("text:hello", True),
    ],
)
def test_validate(text, ok):
    assert (ca.validate(text) is None) == ok


def test_round_trip_kind_value():
    for kind, value in (("keys", "win+d"), ("launch", "calc"), ("text", "hi"), ("macro", "keys:a")):
        text = ca.make(kind, value)
        assert ca.kind_of(text) == kind and ca.value_of(text) == value
    assert ca.describe("launch:calc") == "Open app: calc"


def test_dispatcher_runs_custom_action_types():
    bus, fake, launched = EventBus(), FakeInput(), []
    Dispatcher(
        bus, fake, Config(), lambda: (100, 100), osk=object(), launcher=launched.append
    ).attach()
    for action in ("ctrl+z", "launch:calc", "text:yo"):
        bus.publish(GestureEvent("custom", 0.0, {"gesture_id": "g", "action": action}))
    bus.dispatch_pending()
    assert fake.calls == [("keys", ("ctrl+z",)), ("type_text", ("yo",))]
    assert launched == ["calc"]


@pytest.mark.skipif(sys.platform != "win32", reason="ctypes INPUT structs are Windows only")
def test_text_inputs_unicode_and_enter():
    from handmode.actions.input_win import KEYEVENTF_UNICODE, text_inputs

    events = text_inputs("a\n\U0001f600")  # emoji = surrogate pair
    assert len(events) == 2 + 2 + 4
    assert events[0].ki.wScan == ord("a") and events[0].ki.dwFlags & KEYEVENTF_UNICODE
    assert events[2].ki.wVk == 0x0D
