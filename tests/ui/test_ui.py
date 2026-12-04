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
from handmode.ui.gestures_page import GesturesPage, pose_points  # noqa: E402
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


def test_click_method_switch_writes_config(ui):
    _, cfg, built = ui
    assert all(b.isEnabled() for b in built.sidebar.method_buttons.values())
    built.sidebar.method_buttons["tap"].click()
    assert cfg.get("click_method") == "tap"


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


def test_gestures_page_has_a_card_per_gesture(app):
    page = GesturesPage()
    assert len(page.cards) == len(GESTURES) >= 10
    assert [c.info.name for c in page.cards if c.info.available][0] == "On / off"
    page.resize(900, 760)
    assert not page.grab().isNull()  # every hand icon paints
    page.close()


def test_every_pose_has_21_points():
    for g in GESTURES:
        if g.pose != "keys":
            assert len(pose_points(g.pose)) == 21
    assert "pinch_down" in editable_keys()
