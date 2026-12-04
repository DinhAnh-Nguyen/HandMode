import os

import pytest

from handmode.actions.custom_actions import resolve_action, uses_apps
from handmode.actions.dispatcher import Dispatcher
from handmode.actions.fake_input import FakeInput
from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent
from handmode.uia.foreground import normalize_app

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

G = {
    "id": "g1",
    "name": "Peace",
    "samples": [],
    "action": "keys:ctrl+t",
    "enabled": True,
    "app_actions": {"VLC": "keys:space"},
}


def test_normalize_app():
    assert normalize_app(r"C:\Program Files\Google\Chrome.EXE") == "chrome.exe"
    assert normalize_app(" vlc ") == "vlc.exe"
    assert normalize_app("") == ""


def test_resolve_action_rules():
    assert resolve_action(G, "x", "vlc.exe") == "keys:space"  # per-app override
    assert resolve_action(G, "x", "chrome.exe") == "keys:ctrl+t"  # default everywhere else
    assert resolve_action(G, "x", None) == "keys:ctrl+t"
    only = dict(G, apps=["chrome"], app_actions={})
    assert resolve_action(only, "x", "Chrome.exe") == "keys:ctrl+t"
    assert resolve_action(only, "x", "code.exe") is None  # not in the list: do nothing
    assert resolve_action(only, "x", None) is None
    assert resolve_action(dict(G, enabled=False), "x", "vlc.exe") is None
    assert resolve_action(None, "keys:a", "vlc.exe") == "keys:a"  # unknown gesture id
    assert uses_apps(G) and not uses_apps({"apps": [], "app_actions": {}})


def test_dispatcher_uses_foreground_app():
    bus, fake, cfg = EventBus(), FakeInput(), Config()
    cfg.set("custom_gestures", [G])
    front = ["vlc.exe"]
    Dispatcher(bus, fake, cfg, lambda: (10, 10), osk=object(), foreground=lambda: front[0]).attach()

    def fire():
        bus.publish(GestureEvent("custom", 0.0, {"gesture_id": "g1", "action": "keys:ctrl+t"}))
        bus.dispatch_pending()

    fire()
    front[0] = "chrome.exe"
    fire()
    assert fake.calls == [("keys", ("space",)), ("keys", ("ctrl+t",))]


def test_profile_editor_round_trip():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from handmode.ui.app_profiles import AppProfileEditor, parse_apps, summary

    QApplication.instance() or QApplication([])
    assert parse_apps("Chrome, msedge.exe; chrome") == ["chrome.exe", "msedge.exe"]
    ed = AppProfileEditor(apps=lambda: ["chrome.exe", "vlc.exe"])
    ed.load(G)
    assert ed.toggle.isChecked()  # opens when the gesture has a profile
    ed.apps_edit.setText("chrome")
    ed.app_box.setEditText("spotify")
    ed.kind_box.setCurrentIndex(ed.kind_box.findData("keys"))
    ed.value_edit.setText("ctrl+nope")
    assert not ed.add_override() and "unknown key" in ed.error.text()
    ed.value_edit.setText("ctrl+right")
    assert ed.add_override()
    vals = ed.values()
    assert vals["apps"] == ["chrome.exe"]
    assert vals["app_actions"] == {"vlc.exe": "keys:space", "spotify.exe": "keys:ctrl+right"}
    ed.remove("vlc.exe")
    assert list(ed.values()["app_actions"]) == ["spotify.exe"]
    assert summary(dict(G, apps=["chrome.exe"])) == "only in chrome.exe · 1 app-specific action"
    assert summary({"action": "keys:a"}) == ""
