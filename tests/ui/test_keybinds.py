import math
import os

import pytest

from handmode.core.contracts import Hand
from handmode.ui import keybinds as kb

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def hand(dx=0.0, scale=0.1, side="Right", tilt=0.0):
    """Wrist at (0.5+dx, 0.8); middle MCP straight above (rotated by tilt radians)."""
    pts = []
    for i in range(21):
        ang = tilt + (i - 10) * 0.05
        r = scale * (i / 9 if i else 0)
        pts.append((0.5 + dx + r * math.sin(ang), 0.8 - r * math.cos(ang), 0.0))
    return Hand(pts, side, 1.0)


def test_normalize_is_position_scale_rotation_invariant():
    base = kb._local_normalize(hand())
    assert len(base) == 42
    for other in (hand(dx=0.2), hand(scale=0.2), hand(tilt=0.6)):
        assert max(abs(a - b) for a, b in zip(base, kb._local_normalize(other), strict=True)) < 1e-9
    # middle MCP lands straight up at distance 1
    assert base[18] == pytest.approx(0.0, abs=1e-9) and base[19] == pytest.approx(-1.0)


def test_left_hand_is_mirrored():
    r, left = kb._local_normalize(hand()), kb._local_normalize(hand(side="Left"))
    assert left[0::2] == pytest.approx([-x for x in r[0::2]])
    assert left[1::2] == pytest.approx(r[1::2])


def test_hand_from_frame_picks_rightmost():
    lms = [[0.2, 0.5]] * 21
    right = [[0.7, 0.5]] * 21
    data = {"hands": [{"landmarks": lms, "handedness": "Left"}, {"landmarks": right}]}
    h = kb.hand_from_frame(data)
    assert h is not None and h.landmarks[0][0] == 0.7
    assert kb.hand_from_frame({"hands": []}) is None


def test_recorder_countdown_samples_and_timeout():
    rec = kb.Recorder(started=0.0)
    rec.feed(hand(), 1.0)
    assert rec.samples == [] and "ready" in rec.status(1.0)
    t = kb.COUNTDOWN_S
    while not rec.done:
        rec.feed(hand(), t)
        t += 0.1
    assert len(rec.samples) == kb.SAMPLES and t < kb.COUNTDOWN_S + 1.5

    lost = kb.Recorder(started=0.0)
    lost.feed(None, kb.COUNTDOWN_S + 1)
    assert "Show your hand" in lost.status(kb.COUNTDOWN_S + 1)
    lost.tick(kb.COUNTDOWN_S + kb.TIMEOUT_S + 0.1)
    assert lost.failed and not lost.done


def test_import_merges_by_id_and_skips_bad_items():
    a = dict(kb.new_gesture("A", "keys:a"), samples=[[0.0] * 42])
    b = dict(kb.new_gesture("B", "keys:b"))
    a2 = dict(a, name="A2")
    doc = kb.export_doc([a2, b, {"id": 3}, dict(b, id="x", samples=[[1.0]])])
    merged, count = kb.merge_import([a], doc)
    assert count == 2 and [g["name"] for g in merged] == ["A2", "B"]
    with pytest.raises(ValueError):
        kb.merge_import([], {"nope": 1})


@pytest.fixture
def tab(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from handmode.core.bus import EventBus
    from handmode.core.config import Config
    from handmode.ui.bridge import UiBridge
    from handmode.ui.keybinds_tab import KeybindsTab

    QApplication.instance() or QApplication([])
    bus, cfg = EventBus(), Config(tmp_path / "settings.json")
    bridge = UiBridge(bus, cfg)
    t = KeybindsTab(bridge, cfg)
    yield t, bus, cfg
    t.close()
    bridge.close()


def test_editor_needs_pose_and_valid_action_then_saves(tab):
    t, bus, cfg = tab
    t.open_editor(None)
    t.name_edit.setText("Peace")
    t.kind_box.setCurrentIndex(t.kind_box.findData("keys"))
    t.value_edit.setText("ctrl+nope")
    assert not t.save_editor() and "unknown key" in t.error.text()
    t.value_edit.setText("ctrl+t")
    assert not t.save_editor() and "Record" in t.error.text()
    t.editing["samples"] = [[0.0] * 42] * 5
    assert t.save_editor()
    saved = cfg.get("custom_gestures")
    assert saved[0]["name"] == "Peace" and saved[0]["action"] == "keys:ctrl+t"


def test_recording_pauses_gestures_and_restores(tab):
    t, bus, cfg = tab
    t.open_editor(None)
    t.start_recording()
    assert cfg.get("enabled") is False
    t.close_editor()
    assert cfg.get("enabled") is True


def test_toggle_delete_and_test_publish(tab):
    t, bus, cfg = tab
    g = dict(kb.new_gesture("G", "keys:a"), samples=[[0.0] * 42])
    t.store([g])
    t.set_enabled(g["id"], False)
    assert cfg.get("custom_gestures")[0]["enabled"] is False
    seen = []
    bus.subscribe("custom", seen.append)
    t.test(g)
    bus.dispatch_pending()
    assert seen[0].data == {"gesture_id": g["id"], "action": "keys:a"}
    t.delete(g["id"])
    assert cfg.get("custom_gestures") == []
