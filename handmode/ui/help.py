"""Help window: every gesture, generated from gestures_data."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from handmode.ui import theme
from handmode.ui.gestures_data import GESTURES, GestureInfo


def gesture_html(g: GestureInfo) -> str:
    tag = (
        ""
        if g.available
        else f" <span style='color:{theme.MUTED}'>(coming in part {g.part})</span>"
    )
    return (
        f"<div style='margin-bottom:10px'><b style='font-size:11pt'>{g.name}</b>{tag}<br>"
        f"<span style='color:{theme.MUTED}'>How:</span> {g.how}<br>"
        f"<span style='color:{theme.MUTED}'>Does:</span> {g.does}</div>"
    )


class HelpWindow(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("HandMode help")
        self.resize(460, 620)
        self.setStyleSheet(f"background:{theme.BG}; color:{theme.TEXT}; font-family:'Segoe UI';")
        intro = QLabel(
            "<h2>HandMode gestures</h2>"
            "<p>Keep your hand 40 to 80 cm from the camera with good light. "
            "<b>Ctrl+Alt+G</b> always turns gesture mode off.</p>"
        )
        intro.setWordWrap(True)
        body = QLabel("".join(gesture_html(g) for g in GESTURES))
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.RichText)
        body.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll = QScrollArea()
        scroll.setWidget(body)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(scroll, 1)
