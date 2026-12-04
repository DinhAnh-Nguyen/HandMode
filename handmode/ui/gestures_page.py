"""Gestures page: a card for every gesture with a drawn hand pose and motion hint.

Opened from the sidebar ("Gestures"). Generated from gestures_data, so adding a
gesture there adds a card here.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from handmode.ui import theme
from handmode.ui.gestures_data import GESTURES, GestureInfo
from handmode.vision.synth import hand_landmarks

CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]  # fmt: skip

POSE_FINGERS = {
    "open": (True, True, True, True, True),
    "point": (False, True, False, False, False),
    "fist": (False, False, False, False, False),
    "thumb": (True, False, False, False, False),
    "thumbs_up": (True, False, False, False, False),
    "rock": (False, True, False, False, True),
    "peace": (False, True, True, False, False),
    "pinch": (False, True, False, False, False),
    "pinch_mid": (False, False, True, False, False),
}


def pose_points(pose: str) -> list[tuple[float, float]]:
    """2D landmarks for a pose in a unit box (wrist near the bottom)."""
    fingers = POSE_FINGERS.get(pose, POSE_FINGERS["open"])
    pinch = 1.0 if pose == "pinch" else 0.0
    raw = hand_landmarks((0.45, 0.95), 0.4, fingers, pinch)
    pts = [(0.45 + (x - 0.45) * 1.5, y) for x, y, _ in raw]  # widen for readability
    if pose == "thumbs_up":  # fist with the thumb straight up
        fist = hand_landmarks((0.45, 0.95), 0.4, POSE_FINGERS["fist"], 0.0)
        pts = [(0.45 + (x - 0.45) * 1.5, y) for x, y, _ in fist]
        for i, (dx, dy) in zip(
            (1, 2, 3, 4), ((0.35, -0.25), (0.5, -0.5), (0.6, -0.9), (0.65, -1.3)), strict=True
        ):
            pts[i] = (0.45 + dx * 0.4 * 1.5, 0.95 + dy * 0.4)
        return pts
    if pose == "pinch_mid":
        tip = pts[12]
        pts[4] = (tip[0] + 0.01, tip[1] + 0.01)
        pts[3] = ((pts[2][0] + tip[0]) / 2, (pts[2][1] + tip[1]) / 2)
    return pts


class HandIcon(QWidget):
    def __init__(self, info: GestureInfo, size: int = 120) -> None:
        super().__init__()
        self.info = info
        self.setFixedSize(size, size)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.PANEL))
        p.drawRoundedRect(QRectF(self.rect()), 14, 14)
        color = QColor(theme.ACCENT if self.info.available else theme.MUTED)

        if self.info.pose == "keys":
            self._draw_keys(p, color)
            p.end()
            return

        n = self.info.hands
        box = self.width() * (0.78 if n == 1 else 0.5)
        centers = [self.width() / 2] if n == 1 else [self.width() * 0.27, self.width() * 0.73]
        for i, cx in enumerate(centers):
            rect = QRectF(cx - box / 2, (self.height() - box) / 2 + 4, box, box)
            self._draw_hand(p, rect, color, mirror=(n == 2 and i == 0))
        self._draw_motion(p, color)
        p.end()

    def _draw_hand(self, p: QPainter, r: QRectF, color: QColor, mirror: bool) -> None:
        pts = pose_points(self.info.pose)

        def map_pt(pt: tuple[float, float]) -> QPointF:
            x = 1 - pt[0] if mirror else pt[0]
            return QPointF(r.left() + x * r.width(), r.top() + pt[1] * r.height())

        pen = QPen(color, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        for a, b in CONNECTIONS:
            p.drawLine(map_pt(pts[a]), map_pt(pts[b]))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.TEXT))
        for i, pt in enumerate(pts):
            rad = 3.4 if i in (4, 8, 12, 16, 20) else 2.2
            p.drawEllipse(map_pt(pt), rad, rad)
        if self.info.pose in ("pinch", "pinch_mid"):
            tip = map_pt(pts[4])
            glow = QColor(theme.ACCENT)
            glow.setAlpha(90)
            p.setBrush(glow)
            p.drawEllipse(tip, 8, 8)

    def _arrow(self, p: QPainter, a: QPointF, b: QPointF, color: QColor) -> None:
        p.setPen(QPen(color, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(a, b)
        ang = math.atan2(b.y() - a.y(), b.x() - a.x())
        for d in (2.5, -2.5):
            p.drawLine(
                b, QPointF(b.x() - 8 * math.cos(ang + d / 6), b.y() - 8 * math.sin(ang + d / 6))
            )

    def _draw_motion(self, p: QPainter, color: QColor) -> None:
        w, h = self.width(), self.height()
        m = self.info.motion
        c = QColor(theme.TEXT)
        if m == "updown":
            self._arrow(p, QPointF(w - 16, h / 2), QPointF(w - 16, 14), c)
            self._arrow(p, QPointF(w - 16, h / 2), QPointF(w - 16, h - 14), c)
        elif m == "leftright":
            self._arrow(p, QPointF(w / 2, h - 10), QPointF(14, h - 10), c)
            self._arrow(p, QPointF(w / 2, h - 10), QPointF(w - 14, h - 10), c)
        elif m == "apart":
            self._arrow(p, QPointF(w / 2 - 6, h - 12), QPointF(10, h - 12), c)
            self._arrow(p, QPointF(w / 2 + 6, h - 12), QPointF(w - 10, h - 12), c)
        elif m == "swipe":
            self._arrow(p, QPointF(14, h - 12), QPointF(w - 14, h - 12), c)
        elif m in ("toward", "double"):
            rings = 2 if m == "double" else 1
            for k in range(rings):
                p.setPen(QPen(c, 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                rad = 9 + 6 * k
                p.drawEllipse(QPointF(w - 20, 20), rad, rad)
            p.setBrush(c)
            p.drawEllipse(QPointF(w - 20, 20), 3, 3)
        elif m == "follow":
            path = QPainterPath(QPointF(12, h - 14))
            path.cubicTo(QPointF(w * 0.3, h - 40), QPointF(w * 0.6, h - 2), QPointF(w - 14, h - 22))
            p.setPen(QPen(c, 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        elif m == "release":
            p.setPen(QPen(c, 2))
            for k in range(3):
                ang = -0.9 + 0.6 * k
                p.drawLine(
                    QPointF(w * 0.62 + 14 * math.cos(ang), h * 0.24 + 14 * math.sin(ang)),
                    QPointF(w * 0.62 + 22 * math.cos(ang), h * 0.24 + 22 * math.sin(ang)),
                )

    def _draw_keys(self, p: QPainter, color: QColor) -> None:
        keys = ["Ctrl", "Alt", "G"]
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        kw, kh, gap = 30, 26, 6
        total = len(keys) * kw + (len(keys) - 1) * gap
        x = (self.width() - total) / 2
        y = (self.height() - kh) / 2
        for k in keys:
            r = QRectF(x, y, kw, kh)
            p.setPen(QPen(color, 2))
            p.setBrush(QColor(theme.BG))
            p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor(theme.TEXT))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, k)
            x += kw + gap


class GestureCard(QFrame):
    def __init__(self, info: GestureInfo) -> None:
        super().__init__()
        self.info = info
        self.setObjectName("Card")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(6)
        lay.addWidget(HandIcon(info), 0, Qt.AlignmentFlag.AlignHCenter)
        title = QLabel(info.name)
        title.setObjectName("CardTitle")
        lay.addWidget(title)
        if not info.available:
            soon = QLabel(f"Coming in part {info.part}")
            soon.setObjectName("Soon")
            lay.addWidget(soon)
        how = QLabel(f"<span style='color:{theme.MUTED}'>How:</span> {info.how}")
        does = QLabel(f"<span style='color:{theme.MUTED}'>Does:</span> {info.does}")
        for lbl in (how, does):
            lbl.setWordWrap(True)
            lay.addWidget(lbl)
        lay.addStretch(1)
        self.setFixedHeight(300)


PAGE_STYLE = f"""
QWidget {{ background: {theme.BG}; color: {theme.TEXT}; font-family: 'Segoe UI'; font-size: 10pt; }}
#Card {{ background: #1b1e24; border: 1px solid #2c303a; border-radius: 14px; }}
#Card QLabel {{ background: transparent; }}
#CardTitle {{ font-size: 12pt; font-weight: 600; }}
#Soon {{ color: #f59e0b; font-size: 9pt; }}
#PageTitle {{ font-size: 18pt; font-weight: 700; }}
#Section {{ color: {theme.MUTED}; font-size: 9pt; font-weight: 600; letter-spacing: 1px; }}
"""


class GesturesPage(QWidget):
    COLUMNS = 3

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("HandMode gestures")
        self.resize(900, 760)
        self.setStyleSheet(PAGE_STYLE)
        self.cards: list[GestureCard] = []

        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(24, 20, 24, 24)
        v.setSpacing(12)
        title = QLabel("Gestures")
        title.setObjectName("PageTitle")
        intro = QLabel(
            "Keep your hand 40 to 80 cm from the webcam, in good light. "
            "<b>Ctrl+Alt+G</b> always turns gesture mode off."
        )
        intro.setWordWrap(True)
        v.addWidget(title)
        v.addWidget(intro)

        for label, items in (
            ("AVAILABLE NOW", [g for g in GESTURES if g.available]),
            ("COMING SOON", [g for g in GESTURES if not g.available]),
        ):
            if not items:
                continue
            section = QLabel(label)
            section.setObjectName("Section")
            v.addSpacing(6)
            v.addWidget(section)
            grid = QGridLayout()
            grid.setSpacing(12)
            for i, info in enumerate(items):
                card = GestureCard(info)
                self.cards.append(card)
                grid.addWidget(card, i // self.COLUMNS, i % self.COLUMNS)
            for c in range(self.COLUMNS):
                grid.setColumnStretch(c, 1)
            v.addLayout(grid)
        v.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidget(body)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
