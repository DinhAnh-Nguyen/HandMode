import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from handmode.core.bus import EventBus  # noqa: E402
from handmode.core.config import Config  # noqa: E402
from handmode.core.contracts import GestureEvent  # noqa: E402
from handmode.ui.app import build_ui  # noqa: E402
from handmode.ui.gestures_data import GESTURES  # noqa: E402
from handmode.ui.help import gesture_html  # noqa: E402
from handmode.ui.settings_panel import editable_keys  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ui(app, tmp_path):
    bus = EventBus()
    cfg = Config(tmp_path / "settings.json")
    built = build_ui(bus, cfg, app)
    yield bus, cfg, built
    for w in (built.overlay, built.sidebar, built.help, built.settings):
        w.close()
    built.bridge.close()


def test_sidebar_toggle_writes_config(ui):
    _, cfg, built = ui
    assert cfg.get("enabled") is True
    built.sidebar.toggle.click()
    assert cfg.get("enabled") is False
    assert built.sidebar.toggle.text() == "Gestures OFF"


def test_tap_method_disabled_for_part1(ui):
    _, _, built = ui
    assert built.sidebar.method_buttons["pinch"].isEnabled()
    assert not built.sidebar.method_buttons["tap"].isEnabled()


def test_bus_events_reach_overlay(ui, app):
    bus, _, built = ui
    bus.publish(GestureEvent("mode.changed", 0, {"old": "OFF", "new": "POINTER"}))
    bus.publish(GestureEvent("click.down", 0, {"x": 0.5, "y": 0.5, "method": "pinch"}))
    bus.publish(GestureEvent("close.pending", 0, {"target": "tab"}))
    bus.dispatch_pending()
    app.processEvents()
    assert built.overlay.mode == "POINTER"
    assert built.sidebar.mode_label.text() == "Mode: Pointer"
    assert len(built.overlay.ripples) == 1
    assert built.overlay.closing == {"target": "tab"}
    built.overlay.grab()  # paints without crashing


def test_settings_panel_edits_live(ui):
    _, cfg, built = ui
    built.settings.editors["pinch_down"].setValue(0.2)
    assert cfg.get("pinch_down") == pytest.approx(0.2)


def test_help_lists_every_gesture():
    assert len(GESTURES) >= 10
    assert all(g.name in gesture_html(g) for g in GESTURES)
    assert "pinch_down" in editable_keys()
