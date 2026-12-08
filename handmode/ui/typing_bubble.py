"""Typing bubble: when a text box gets focus, offer Keyboard and Voice.

Shown just below the focused box (above it near the bottom of the screen).
Only offered when the box was just clicked **with a gesture** (``typing_prompt_window_s``
after a ``click.down``), so normal mouse and keyboard use never sees it.
It never takes focus, so the text box keeps the caret and whatever you type or
dictate lands in it. Buttons publish bus events; the dispatcher does the OS work
(the UI never sends input itself):
- Keyboard -> ``keyboard.toggle`` (Windows touch keyboard)
- Voice -> ``voice.toggle`` (Windows voice typing, Win+H)
"""

from __future__ import annotations

import time

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QWidget

from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent
from handmode.ui import theme
from handmode.ui.bridge import UiBridge

GAP = 8

STYLE = f"""
#Bubble {{ background: {theme.BG}; border: 1px solid #2c303a; border-radius: 14px; }}
QPushButton {{ color: {theme.TEXT}; background: {theme.PANEL}; border: 1px solid #2c303a;
              border-radius: 10px; padding: 10px 16px; font-family: 'Segoe UI';
              font-size: 11pt; font-weight: 600; }}
QPushButton:hover {{ border-color: {theme.ACCENT}; }}
QPushButton#Close {{ padding: 4px; font-size: 12pt; color: {theme.MUTED}; min-width: 34px; }}
"""


class TypingBubble(QWidget):
    def __init__(self, bridge: UiBridge, bus: EventBus, cfg: Config) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.bus = bus
        self.cfg = cfg
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet(STYLE)
        self._dismissed_rect: list[int] | None = None
        self.target: list[int] | None = None
        self._last_gesture_click = -1e9

        frame = QFrame()
        frame.setObjectName("Bubble")
        row = QHBoxLayout(frame)
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(8)
        self.keyboard_btn = QPushButton("⌨  Keyboard")
        self.voice_btn = QPushButton("🎤  Voice")
        self.close_btn = QPushButton("×")
        self.close_btn.setObjectName("Close")
        for b in (self.keyboard_btn, self.voice_btn, self.close_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.addWidget(b)
        self.keyboard_btn.clicked.connect(lambda: self._send("keyboard.toggle"))
        self.voice_btn.clicked.connect(lambda: self._send("voice.toggle"))
        self.close_btn.clicked.connect(self.dismiss)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)

        bridge.gesture.connect(self.on_event)

    def _send(self, name: str) -> None:
        self.bus.publish(GestureEvent(name, time.monotonic(), {}))

    def dismiss(self) -> None:
        """Hide until a different text box gets focus."""
        self._dismissed_rect = self.target
        self.hide()

    def on_event(self, e: GestureEvent) -> None:
        if e.name == "click.down":
            self._last_gesture_click = time.monotonic()
        elif e.name == "text.focus":
            rect = list(e.data.get("rect", []))
            if len(rect) != 4 or rect == self._dismissed_rect:
                return
            window = float(self.cfg.get("typing_prompt_window_s", 2.0))
            if not self.isVisible() and time.monotonic() - self._last_gesture_click > window:
                return  # focus came from the real mouse / keyboard: do not prompt
            self._dismissed_rect = None
            self.show_for(rect)
        elif e.name == "text.blur":
            self.target = None
            self.hide()
        elif e.name == "mode.changed" and str(e.data.get("new", "")).endswith("OFF"):
            self.hide()

    def show_for(self, rect: list[int]) -> None:
        kb = bool(self.cfg.get("keyboard_prompt_enabled", True))
        voice = bool(self.cfg.get("voice_typing_enabled", True))
        if not (kb or voice) or not self.cfg.get("enabled", True):
            return
        self.keyboard_btn.setVisible(kb)
        self.voice_btn.setVisible(voice)
        self.target = rect
        self.adjustSize()
        self.move(*self.place(rect))
        self.show()
        self.raise_()

    def place(self, rect: list[int]) -> tuple[int, int]:
        """Top-left (logical px) below the box, or above it when there is no room."""
        screen = QGuiApplication.primaryScreen()
        dpr = screen.devicePixelRatio() if screen else 1.0
        area = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        x, y, w, h = (v / dpr for v in rect)
        bw, bh = self.width(), self.height()
        left = min(max(x, area.left() + GAP), area.right() - bw - GAP)
        top = y + h + GAP
        if top + bh > area.bottom() - GAP:
            top = y - bh - GAP
        return int(left), int(max(top, area.top() + GAP))
