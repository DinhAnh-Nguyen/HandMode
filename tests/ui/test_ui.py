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


def _hand_frame(x=0.5, y=0.5):
    from handmode.vision.synth import make_hand

    pts = [[lx, ly] for lx, ly, _ in make_hand((x, y), "point").landmarks]
    return GestureEvent("hand.frame", 0, {"hands": [{"landmarks": pts, "handedness": "Right"}]})


def test_ghost_hand_shows_and_hides(ui, app):
    import time as _t

    bus, cfg, built = ui
    ghost = built.overlay.ghost
    bus.publish(GestureEvent("mode.changed", 0, {"old": "OFF", "new": "POINTER"}))
    bus.publish(_hand_frame())
    bus.dispatch_pending()
    app.processEvents()
    now = _t.monotonic()
    full = ghost.target_alpha(now, "POINTER", 0.0, False, False)
    assert full == pytest.approx(cfg.get("hand_opacity"))
    assert ghost.target_alpha(now, "POINTER", 0.0, False, True) < full  # hover dims
    assert ghost.target_alpha(now, "POINTER", 0.7, False, False) == 0  # dragging hides
    assert ghost.target_alpha(now, "POINTER", 0.1, False, False) == full  # quick click stays
    assert ghost.target_alpha(now, "POINTER", 0.0, True, False) == 0  # closing banner hides
    assert ghost.target_alpha(now + 1.0, "POINTER", 0.0, False, False) == 0  # hand gone
    built.sidebar.hand_box.click()  # sidebar switch turns it off
    assert cfg.get("show_hand") is False
    assert ghost.target_alpha(now, "POINTER", 0.0, False, False) == 0
    ghost.alpha = 0.5
    built.overlay.cursor_pos = (400.0, 300.0)
    built.overlay.grab()  # paints without crashing


def test_ghost_hand_fades_smoothly():
    from handmode.ui.ghost_hand import GhostHand

    g = GhostHand(Config())
    g.step(0.55, 0.016)
    assert 0 < g.alpha < 0.55
    for _ in range(30):
        g.step(0.55, 0.016)
    assert g.alpha == pytest.approx(0.55)


def test_sidebar_collapses_and_reopens(ui):
    _, _, built = ui
    sb = built.sidebar
    assert not sb.expanded
    sb.handle.click()
    assert sb.expanded
    sb.collapse_btn.click()
    assert not sb.expanded
    sb.collapse_btn.click()  # already collapsed: stays collapsed
    assert not sb.expanded
    sb.handle.click()
    assert sb.expanded


def test_switch_rows_toggle_config(ui):
    _, cfg, built = ui
    assert cfg.get("punch_close_enabled") is True  # on by default
    built.sidebar.punch_buttons["window"].click()
    assert cfg.get("punch_target") == "window"
    built.sidebar.punch_box.click()
    assert cfg.get("punch_close_enabled") is False
    assert not built.sidebar.punch_buttons["tab"].isEnabled()  # greyed out while off
    built.sidebar.punch_box.click()
    assert cfg.get("punch_close_enabled") is True


def test_typing_bubble_shows_sends_and_hides(ui, app):
    bus, cfg, built = ui
    bubble = built.typing
    sent = []
    bus.subscribe("keyboard.toggle", sent.append)
    bus.subscribe("voice.toggle", sent.append)
    built.bridge.inject(GestureEvent("text.focus", 0, {"rect": [200, 300, 400, 40]}))
    assert not bubble.isVisible()  # focused by the real mouse/keyboard: no prompt
    built.bridge.inject(GestureEvent("click.down", 0, {"x": 0.2, "y": 0.3, "method": "pinch"}))
    built.bridge.inject(GestureEvent("text.focus", 0, {"rect": [200, 300, 400, 40]}))
    assert bubble.isVisible()
    x, y = bubble.place([200, 300, 400, 40])
    assert y > 300 / bubble.devicePixelRatioF()  # below the box
    bubble.keyboard_btn.click()
    bubble.voice_btn.click()
    bus.dispatch_pending()
    assert [e.name for e in sent] == ["keyboard.toggle", "voice.toggle"]
    bubble.close_btn.click()
    assert not bubble.isVisible()
    built.bridge.inject(GestureEvent("text.focus", 0, {"rect": [200, 300, 400, 40]}))
    assert not bubble.isVisible()  # dismissed for this box
    built.bridge.inject(GestureEvent("text.focus", 0, {"rect": [10, 10, 100, 30]}))
    assert bubble.isVisible()  # a new box shows it again
    built.bridge.inject(GestureEvent("text.blur", 0, {}))
    assert not bubble.isVisible()


def test_sidebar_typing_switch(ui):
    _, cfg, built = ui
    built.sidebar.typing_box.click()
    assert cfg.get("keyboard_prompt_enabled") is False
    assert cfg.get("voice_typing_enabled") is False


def test_overlay_locked_badge_on_and_off(ui):
    _, _, built = ui
    ov = built.overlay
    built.bridge.inject(GestureEvent("person.lock", 0.0, {"locked": True, "body": 0}))
    assert ov.locked and not ov._content_rect(0.0).isEmpty()
    ov.grab()
    built.bridge.inject(GestureEvent("person.lock", 0.1, {"locked": False, "body": None}))
    assert not ov.locked


def test_overlay_ignored_hint_shows_once_per_session(ui):
    _, _, built = ui
    ov = built.overlay
    assert ov.hint_until == 0.0
    built.bridge.inject(GestureEvent("person.ignored", 0.0, {}))
    assert ov.hint_until > 0.0
    ov.grab()
    ov.hint_until = 0.0  # hint expired
    built.bridge.inject(GestureEvent("person.ignored", 5.0, {}))
    assert ov.hint_until == 0.0  # not shown again


def test_overlay_shows_and_clears_interference_banner(ui):
    _, _, built = ui
    ov = built.overlay
    built.bridge.inject(
        GestureEvent("hands.interference", 0.0, {"active": True, "count": 3, "reason": "too_many"})
    )
    assert ov.interference is not None and not ov._content_rect(0.0).isEmpty()
    ov.grab()  # paints without errors
    built.bridge.inject(GestureEvent("hands.interference", 0.1, {"active": False, "count": 1}))
    assert ov.interference is None


def test_preflight_dialog_buttons(app):
    from PySide6.QtWidgets import QMessageBox

    from handmode.core.preflight import Problem
    from handmode.ui.preflight_dialog import build_box

    box, retry = build_box(Problem("Can't use your webcam", "details", retryable=True))
    assert retry == QMessageBox.StandardButton.Retry
    assert box.button(retry).text() == "Try again"
    box, retry = build_box(Problem("Windows 10 or later required", "details", retryable=False))
    assert retry is None
    assert box.button(QMessageBox.StandardButton.Close).text() == "Quit"


def test_update_banner_hidden_until_update_event(ui, app):
    bus, _, built = ui
    assert built.sidebar.update_bar.isHidden()
    bus.publish(GestureEvent("update.available", 0, {"version": "v0.2.0", "url": "https://x.test"}))
    bus.dispatch_pending()
    app.processEvents()
    assert not built.sidebar.update_bar.isHidden()
    assert built.sidebar.update_btn.text() == "v0.2.0 available: Download"
    assert built.sidebar.update_url == "https://x.test"
    built.sidebar.update_close.click()
    assert built.sidebar.update_bar.isHidden()


def test_check_for_updates_is_an_editable_setting():
    assert "check_for_updates" in editable_keys()


def test_overlay_camera_lost_banner(ui):
    _, _, built = ui
    ov = built.overlay
    built.bridge.inject(GestureEvent("camera.status", 0.0, {"connected": False}))
    assert ov.camera_lost and not ov._content_rect(0.0).isEmpty()
    ov.grab()  # paints without errors
    built.bridge.inject(GestureEvent("camera.status", 0.1, {"connected": True}))
    assert not ov.camera_lost


def test_preflight_dialog_offers_log_for_tracking_failure(app):
    from handmode.core.preflight import Problem
    from handmode.ui.preflight_dialog import build_box

    box, retry = build_box(Problem("Hand tracking couldn't start", "x", False, show_log=True))
    assert retry is None
    assert any(b.text() == "Open log" for b in box.buttons())
    assert "handmode.log" in box.detailedText()


def test_sidebar_never_sits_off_screen(ui):
    """Windows only repaints the on-screen part, so an off-screen panel looks frozen."""
    from PySide6.QtGui import QGuiApplication

    _, _, built = ui
    sb = built.sidebar
    area = QGuiApplication.primaryScreen().availableGeometry()
    for _ in range(2):
        g = sb.geometry()
        assert area.left() <= g.left() and g.right() <= area.right()
        assert sb.panel.isVisibleTo(sb) == sb.expanded
        sb.toggle_expanded()


def test_tray_menu_syncs_with_config(ui):
    _, cfg, built = ui
    tray = built.tray
    labels = [a.text() for a in tray.menu.actions() if not a.isSeparator()]
    assert labels == ["Show", "Gestures on/off", "Quit"]
    assert tray.gestures_action.isChecked()
    tray.gestures_action.trigger()
    assert cfg.get("enabled") is False
    cfg.set("enabled", True)
    built.bridge.config_changed.emit("enabled", True)
    assert tray.gestures_action.isChecked()
    assert "on" in tray.icon.toolTip()


def test_tray_left_click_and_show_open_panel(ui):
    from PySide6.QtWidgets import QSystemTrayIcon

    _, _, built = ui
    built.sidebar.collapse()
    built.tray._activated(QSystemTrayIcon.ActivationReason.Trigger)
    assert built.sidebar.expanded
    built.sidebar.collapse()
    built.tray.show_action.trigger()
    assert built.sidebar.expanded
