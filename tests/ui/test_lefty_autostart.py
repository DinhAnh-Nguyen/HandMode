import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from handmode.core import autostart  # noqa: E402
from handmode.core.bus import EventBus  # noqa: E402
from handmode.core.config import Config  # noqa: E402
from handmode.ui.bridge import UiBridge  # noqa: E402
from handmode.ui.sidebar import Sidebar  # noqa: E402


def test_lefty_switch_writes_handedness(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(autostart, "is_enabled", lambda: False)
    calls = []
    monkeypatch.setattr(autostart, "set_enabled", calls.append)
    cfg = Config(tmp_path / "s.json")
    bridge = UiBridge(EventBus(), cfg)
    sb = Sidebar(bridge, cfg, lambda: None, lambda: None, lambda: None)
    sb.lefty_box.click()
    assert cfg.get("handedness") == "left"
    sb.lefty_box.click()
    assert cfg.get("handedness") == "right"
    sb.autostart_box.click()
    assert calls == [True]
    sb.close()
    bridge.close()


def test_autostart_command_uses_pythonw():
    assert "-m handmode" in autostart.command()
