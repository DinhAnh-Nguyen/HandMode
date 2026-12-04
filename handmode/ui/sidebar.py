"""Side menu docked to the right screen edge.

Collapsed it is a small handle; click the handle to slide the panel open.
Controls: enable toggle, click method (pinch / tap / both), punch-to-close and
rock-on keyboard switches, Gestures page, Settings, Quit. It only writes config and never
calls SendInput (AGENTS.md section 4).
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from handmode.core.config import Config
from handmode.core.contracts import GestureEvent
from handmode.ui import theme
from handmode.ui.bridge import UiBridge

PANEL_W = 260
HANDLE_W = 28
HEIGHT = 510

# Click methods that are wired up (tap landed in PR #8).
AVAILABLE_CLICK_METHODS = {"pinch", "tap", "both"}


class Sidebar(QWidget):
    def __init__(
        self,
        bridge: UiBridge,
        cfg: Config,
        on_help: Callable[[], None],
        on_settings: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.cfg = cfg
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet(theme.STYLESHEET)
        self.expanded = False

        self.handle = QPushButton("☰")  # trigram "hamburger" icon
        self.handle.setObjectName("Handle")
        self.handle.setFixedSize(HANDLE_W, 64)
        self.handle.setToolTip("HandMode")
        self.handle.clicked.connect(self.toggle_expanded)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setFixedWidth(PANEL_W)
        v = QVBoxLayout(panel)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)

        title = QLabel("HandMode")
        title.setObjectName("Title")
        self.mode_label = QLabel("Mode: Off")
        self.mode_label.setObjectName("Muted")
        v.addWidget(title)
        v.addWidget(self.mode_label)

        self.toggle = QPushButton()
        self.toggle.setObjectName("Toggle")
        self.toggle.clicked.connect(lambda: self.cfg.set("enabled", not self.cfg.get("enabled")))
        v.addWidget(self.toggle)
        hint = QLabel("Ctrl+Alt+G turns it off anytime")
        hint.setObjectName("Muted")
        v.addWidget(hint)

        v.addWidget(self._section("CLICK METHOD"))
        seg = QHBoxLayout()
        seg.setSpacing(4)
        self.method_group = QButtonGroup(self)
        self.method_buttons: dict[str, QPushButton] = {}
        for method in ("pinch", "tap", "both"):
            b = QPushButton(method.title())
            b.setObjectName("Seg")
            b.setCheckable(True)
            if method not in AVAILABLE_CLICK_METHODS:
                b.setEnabled(False)
                b.setToolTip("Coming soon")
            b.clicked.connect(lambda _=False, m=method: self.cfg.set("click_method", m))
            self.method_group.addButton(b)
            self.method_buttons[method] = b
            seg.addWidget(b)
        v.addLayout(seg)
        tip = QLabel("Tap = push your pointing finger toward the screen")
        tip.setObjectName("Muted")
        tip.setWordWrap(True)
        v.addWidget(tip)

        v.addWidget(self._section("GESTURES"))
        self.punch_box = QCheckBox("Punch to close tab")
        self.punch_box.toggled.connect(lambda on: self.cfg.set("punch_close_enabled", on))
        self.osk_box = QCheckBox("Rock on = keyboard")
        self.osk_box.toggled.connect(lambda on: self.cfg.set("rock_on_keyboard_enabled", on))
        self.hand_box = QCheckBox("Show my hand")
        self.hand_box.setToolTip("Draw what the camera sees, so you can check your gesture")
        self.hand_box.toggled.connect(lambda on: self.cfg.set("show_hand", on))
        v.addWidget(self.punch_box)
        v.addWidget(self.osk_box)
        v.addWidget(self.hand_box)

        v.addStretch(1)
        for text, fn in (
            ("\u270b  Gestures", on_help),
            ("⚙  Settings", on_settings),
            ("⏻  Quit", on_quit),
        ):
            b = QPushButton(text)
            b.clicked.connect(fn)
            v.addWidget(b)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.handle, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(panel)

        self._anim = QPropertyAnimation(self, b"geometry", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        bridge.event.connect(self.on_event)
        bridge.config_changed.connect(lambda *_: self.refresh())
        self.refresh()
        self.setGeometry(self._rect(False))

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("Section")
        return label

    def _rect(self, expanded: bool) -> QRect:
        screen = QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        visible = HANDLE_W + (PANEL_W if expanded else 0)
        x = area.right() - visible + 1
        y = area.top() + (area.height() - HEIGHT) // 2
        return QRect(x, y, HANDLE_W + PANEL_W, HEIGHT)

    def toggle_expanded(self) -> None:
        self.expanded = not self.expanded
        self._anim.stop()
        self._anim.setStartValue(self.geometry())
        self._anim.setEndValue(self._rect(self.expanded))
        self._anim.start()

    def refresh(self) -> None:
        on = bool(self.cfg.get("enabled"))
        self.toggle.setText("Gestures ON" if on else "Gestures OFF")
        self.toggle.setProperty("on", "true" if on else "false")
        self.toggle.style().unpolish(self.toggle)
        self.toggle.style().polish(self.toggle)
        method = self.cfg.get("click_method", "pinch")
        if method in self.method_buttons:
            self.method_buttons[method].setChecked(True)
        for box, key in (
            (self.punch_box, "punch_close_enabled"),
            (self.osk_box, "rock_on_keyboard_enabled"),
            (self.hand_box, "show_hand"),
        ):
            box.blockSignals(True)
            box.setChecked(bool(self.cfg.get(key)))
            box.blockSignals(False)
        if not on:
            self.mode_label.setText("Mode: Off")

    def on_event(self, e: GestureEvent) -> None:
        if e.name == "mode.changed":
            mode = str(e.data.get("new", "")).split(".")[-1]
            self.mode_label.setText(f"Mode: {mode.title()}")
