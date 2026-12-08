"""Side menu docked to the right screen edge.

Collapsed it is a handle on the screen edge: click (or pinch) it to slide the panel
open, and use the "›" button in the panel header (or the handle again) to collapse it.
Every control is a big full-width target, so it is easy to hit with the gesture cursor.
Controls: enable toggle, click method (pinch / tap / both), punch-to-close and
rock-on keyboard switches, Gestures page, Keybinds, Click test, Settings, Quit.
It only writes config and never
calls SendInput (AGENTS.md section 4).
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRect, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from handmode.core import autostart
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent
from handmode.ui import theme
from handmode.ui.bridge import UiBridge

PANEL_W = 260
HANDLE_W = 40
HANDLE_H = 120
HANDLE_CLOSED = "✋\n\n‹"  # click to open
HANDLE_OPEN = "✋\n\n›"  # click to close
HEIGHT = 840

# Click methods that are wired up (tap landed in PR #8).
AVAILABLE_CLICK_METHODS = {"pinch", "tap", "both"}


class Switch(QPushButton):
    """A full-width on/off row: the whole row is the click target (a QCheckBox only
    reacts on its tiny box or text, which is hard to hit with a gesture cursor)."""

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setObjectName("Switch")
        self.setCheckable(True)
        self.setMinimumHeight(40)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = 38, 20
        x, y = self.width() - w - 12, (self.height() - h) / 2
        on = self.isChecked()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.ACCENT if on else "#3a3f4b"))
        p.drawRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
        p.setBrush(QColor("white"))
        knob = x + (w - h + 3) if on else x + 3
        p.drawEllipse(int(knob), int(y + 3), h - 6, h - 6)
        p.end()


class Sidebar(QWidget):
    def __init__(
        self,
        bridge: UiBridge,
        cfg: Config,
        on_help: Callable[[], None],
        on_settings: Callable[[], None],
        on_quit: Callable[[], None],
        on_keybinds: Callable[[], None] | None = None,
        on_click_test: Callable[[], None] | None = None,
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

        self.handle = QPushButton(HANDLE_CLOSED)
        self.handle.setObjectName("Handle")
        self.handle.setFixedSize(HANDLE_W, HANDLE_H)
        self.handle.setToolTip("Open / close the HandMode menu")
        self.handle.clicked.connect(self.toggle_expanded)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setFixedWidth(PANEL_W)
        v = QVBoxLayout(panel)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)

        title = QLabel("HandMode")
        title.setObjectName("Title")
        self.collapse_btn = QPushButton("›")
        self.collapse_btn.setObjectName("Collapse")
        self.collapse_btn.setFixedSize(36, 36)
        self.collapse_btn.setToolTip("Collapse the menu")
        self.collapse_btn.clicked.connect(self.collapse)
        self.mode_label = QLabel("Mode: Off")
        self.mode_label.setObjectName("Muted")
        header = QHBoxLayout()
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.collapse_btn)
        v.addLayout(header)
        v.addWidget(self.mode_label)

        # update.available (contract v8): hidden until a newer release exists
        self.update_url = ""
        self.update_bar = QFrame()
        self.update_bar.setObjectName("UpdateBar")
        bar = QHBoxLayout(self.update_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        self.update_btn = QPushButton()
        self.update_btn.setToolTip("Open the download page in your browser")
        self.update_btn.clicked.connect(self._open_update)
        self.update_close = QPushButton("\u2715")
        self.update_close.setFixedWidth(28)
        self.update_close.setToolTip("Hide until next start")
        self.update_close.clicked.connect(self.update_bar.hide)
        bar.addWidget(self.update_btn, 1)
        bar.addWidget(self.update_close)
        self.update_bar.hide()
        v.addWidget(self.update_bar)

        self.toggle = QPushButton()
        self.toggle.setObjectName("Toggle")
        self.toggle.clicked.connect(lambda: self.cfg.set("enabled", not self.cfg.get("enabled")))
        v.addWidget(self.toggle)
        hint = QLabel("Ctrl+Alt+G turns it on / off anytime")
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
        self.punch_box = Switch("Punch to close")
        self.punch_box.setToolTip("Punch toward the camera. Open your hand fast to cancel")
        self.punch_box.toggled.connect(lambda on: self.cfg.set("punch_close_enabled", on))
        self.punch_group = QButtonGroup(self)
        self.punch_buttons: dict[str, QPushButton] = {}
        punch_seg = QHBoxLayout()
        punch_seg.setSpacing(4)
        for target in ("tab", "window"):
            b = QPushButton(f"Close {target}")
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, tt=target: self.cfg.set("punch_target", tt))
            self.punch_group.addButton(b)
            self.punch_buttons[target] = b
            punch_seg.addWidget(b)
        self.osk_box = Switch("Rock on = keyboard")
        self.osk_box.toggled.connect(lambda on: self.cfg.set("rock_on_keyboard_enabled", on))
        self.typing_box = Switch("Typing helper")
        self.typing_box.setToolTip("Offer Keyboard / Voice when a text box gets focus")
        self.typing_box.toggled.connect(self._set_typing)
        self.hand_box = Switch("Show my hand")
        self.hand_box.setToolTip("Draw what the camera sees, so you can check your gesture")
        self.hand_box.toggled.connect(lambda on: self.cfg.set("show_hand", on))
        v.addWidget(self.punch_box)
        v.addLayout(punch_seg)
        v.addWidget(self.osk_box)
        v.addWidget(self.hand_box)
        v.addWidget(self.typing_box)
        self.lefty_box = Switch("Left-handed")
        self.lefty_box.setToolTip("With two hands in view, your left hand moves the cursor")
        self.lefty_box.toggled.connect(
            lambda on: self.cfg.set("handedness", "left" if on else "right")
        )
        self.autostart_box = Switch("Start with Windows")
        self.autostart_box.setChecked(autostart.is_enabled())
        self.autostart_box.toggled.connect(autostart.set_enabled)
        v.addWidget(self.lefty_box)
        v.addWidget(self.autostart_box)

        v.addStretch(1)
        for text, fn in (
            ("\u270b  Gestures", on_help),
            ("⌨  Keybinds", on_keybinds or (lambda: None)),
            ("\U0001f3af  Click test", on_click_test or (lambda: None)),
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
        # collapsed = panel hidden and the window shrinks to the handle. Never park the
        # panel off-screen: Windows then only repaints the strip that was visible, so
        # the panel stops updating after it opens (buttons look dead)
        self.panel = panel
        panel.hide()

        bridge.gesture.connect(self.on_event)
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
        width = HANDLE_W + (PANEL_W if expanded else 0)
        x = area.right() - width + 1
        y = area.top() + (area.height() - HEIGHT) // 2
        return QRect(x, y, width, HEIGHT)

    def _set_typing(self, on: bool) -> None:
        self.cfg.set("keyboard_prompt_enabled", on)
        self.cfg.set("voice_typing_enabled", on)

    def collapse(self) -> None:
        if self.expanded:
            self.toggle_expanded()

    def expand(self) -> None:
        if not self.expanded:
            self.toggle_expanded()

    def toggle_expanded(self) -> None:
        self.expanded = not self.expanded
        self.handle.setText(HANDLE_OPEN if self.expanded else HANDLE_CLOSED)
        self.panel.setVisible(self.expanded)
        # let the layout drop the hidden panel's minimum width first, or Qt keeps the
        # window 300 px wide at the handle's x and the handle lands off-screen
        layout = self.layout()
        if layout is not None:
            layout.activate()
        self.setGeometry(self._rect(self.expanded))

    def refresh(self) -> None:
        on = bool(self.cfg.get("enabled"))
        self.toggle.setText("Gestures ON" if on else "Gestures OFF")
        self.toggle.setProperty("on", "true" if on else "false")
        self.toggle.style().unpolish(self.toggle)
        self.toggle.style().polish(self.toggle)
        target = self.cfg.get("punch_target", "tab")
        if target in self.punch_buttons:
            self.punch_buttons[target].setChecked(True)
        for b in self.punch_buttons.values():
            b.setEnabled(bool(self.cfg.get("punch_close_enabled")))
        method = self.cfg.get("click_method", "pinch")
        if method in self.method_buttons:
            self.method_buttons[method].setChecked(True)
        for box, key in (
            (self.punch_box, "punch_close_enabled"),
            (self.osk_box, "rock_on_keyboard_enabled"),
            (self.hand_box, "show_hand"),
            (self.typing_box, "keyboard_prompt_enabled"),
        ):
            box.blockSignals(True)
            box.setChecked(bool(self.cfg.get(key)))
            box.blockSignals(False)
        self.lefty_box.blockSignals(True)
        self.lefty_box.setChecked(self.cfg.get("handedness", "right") == "left")
        self.lefty_box.blockSignals(False)
        if not on:
            self.mode_label.setText("Mode: Off")

    def _open_update(self) -> None:
        if self.update_url:
            QDesktopServices.openUrl(QUrl(self.update_url))

    def show_update(self, version: str, url: str) -> None:
        self.update_url = url
        self.update_btn.setText(f"{version} available: Download")
        self.update_bar.show()

    def on_event(self, e: GestureEvent) -> None:
        if e.name == "update.available":
            self.show_update(str(e.data.get("version", "")), str(e.data.get("url", "")))
            return
        if e.name == "mode.changed":
            mode = str(e.data.get("new", "")).split(".")[-1]
            self.mode_label.setText(f"Mode: {mode.title()}")
