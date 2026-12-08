"""System tray icon: left-click opens the side panel, right-click shows a menu.

Menu: Show (opens the side panel), Gestures on/off (checkable, synced with config
`enabled`), Quit. The icon is drawn in code so packaging needs no data files.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from handmode.core.config import Config
from handmode.ui.bridge import UiBridge

ON_COLOR = QColor("#3fb950")
OFF_COLOR = QColor("#8b949e")


def make_icon(on: bool, size: int = 64) -> QIcon:
    """A round badge with a pointing finger, green when gestures are on, grey when off."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ON_COLOR if on else OFF_COLOR)
    p.drawEllipse(2, 2, size - 4, size - 4)
    pen = QPen(QColor("white"), size * 0.14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    s = size / 64
    p.drawLine(QPointF(32 * s, 44 * s), QPointF(32 * s, 16 * s))  # index finger
    p.setBrush(QColor("white"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(22 * s, 34 * s, 20 * s, 16 * s), 5 * s, 5 * s)  # fist
    p.end()
    return QIcon(pm)


class Tray(QObject):
    def __init__(
        self,
        bridge: UiBridge,
        cfg: Config,
        on_show: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        super().__init__()
        self.cfg = cfg
        self.on_show = on_show
        self.icon = QSystemTrayIcon()
        self.menu = QMenu()
        self.show_action = QAction("Show", self.menu)
        self.show_action.triggered.connect(on_show)
        self.gestures_action = QAction("Gestures on/off", self.menu)
        self.gestures_action.setCheckable(True)
        self.gestures_action.triggered.connect(lambda on: self.cfg.set("enabled", bool(on)))
        self.quit_action = QAction("Quit", self.menu)
        self.quit_action.triggered.connect(on_quit)
        self.menu.addAction(self.show_action)
        self.menu.addAction(self.gestures_action)
        self.menu.addSeparator()
        self.menu.addAction(self.quit_action)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        bridge.config_changed.connect(lambda *_: self.refresh())
        self.refresh()

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:  # left click
            self.on_show()

    def refresh(self) -> None:
        on = bool(self.cfg.get("enabled"))
        self.gestures_action.setChecked(on)
        self.icon.setIcon(make_icon(on))
        self.icon.setToolTip(f"HandMode: gestures {'on' if on else 'off'}")

    def show(self) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.icon.show()

    def hide(self) -> None:
        self.icon.hide()
