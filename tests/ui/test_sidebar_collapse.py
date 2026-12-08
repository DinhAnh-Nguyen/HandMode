import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from handmode.core.bus import EventBus  # noqa: E402
from handmode.core.config import Config  # noqa: E402
from handmode.ui.bridge import UiBridge  # noqa: E402
from handmode.ui.sidebar import HANDLE_W, Sidebar  # noqa: E402


def test_collapse_button_shrinks_to_an_on_screen_handle(tmp_path):
    app = QApplication.instance() or QApplication([])
    cfg = Config(tmp_path / "s.json")
    sb = Sidebar(UiBridge(EventBus(), cfg), cfg, lambda: None, lambda: None, lambda: None)
    sb.show()
    sb.expand()
    app.processEvents()
    sb.collapse_btn.click()
    app.processEvents()
    area = QGuiApplication.primaryScreen().availableGeometry()
    assert sb.width() == HANDLE_W  # was stuck at the panel width, handle off-screen
    handle = sb.handle.geometry().translated(sb.geometry().topLeft())
    assert area.contains(handle)
    sb.close()
