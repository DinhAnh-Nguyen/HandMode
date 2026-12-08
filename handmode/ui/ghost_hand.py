"""Ghost hand: a see-through drawing of the tracked hand on the overlay.

It lets the user see what the camera sees (setting ``show_hand``, on by default).
It fades out when it would get in the way:
- while dragging (button held longer than ``click_max_hold_ms``)
- while the "Closing tab..." banner is up, and in TYPING mode
- it dims while hovering a button or link, so the target stays readable
It is drawn at ``hand_scale`` of camera size, shrunk around the fingertip.

Data comes from the ``hand.frame`` event (raw normalized, mirrored landmarks).
Landmarks are mapped with ``frame_active_area`` (same math as the pointer), and
with one hand in POINTER mode the index tip is pinned to the cursor ring, so the
ghost and the (smoothed) cursor always line up.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF

from handmode.core.config import Config
from handmode.ui import theme

CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]  # fmt: skip
PALM = (0, 1, 5, 9, 13, 17)
TIPS = (4, 8, 12, 16, 20)
STALE_S = 0.4  # no hand.frame for this long = hand gone
FADE_PER_S = 6.0  # alpha change speed
HOVER_DIM = 0.4

LABELS = {
    "POINTER": "Point",
    "SCROLL": "Fist: scroll",
    "ZOOM": "Two hands: zoom",
    "SCRUB": "Scrub",
    "IDLE": "Hand seen",
}

Pt = tuple[float, float]


class GhostHand:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.hands: list[list[Pt]] = []
        self.seen = 0.0
        self.alpha = 0.0

    def on_frame(self, data: dict, now: float | None = None) -> None:
        hands = []
        for h in data.get("hands", []):
            pts = [(float(p[0]), float(p[1])) for p in h.get("landmarks", [])]
            if len(pts) == 21:
                hands.append(pts)
        self.hands = hands
        self.seen = time.monotonic() if now is None else now

    def target_alpha(
        self,
        now: float,
        mode: str,
        held_s: float,
        closing: bool,
        hovering: bool,
    ) -> float:
        if not self.cfg.get("show_hand", True) or not self.cfg.get("enabled", True):
            return 0.0
        if not self.hands or now - self.seen > STALE_S:
            return 0.0
        if mode in ("OFF", "TYPING") or closing:
            return 0.0
        if held_s * 1000 >= float(self.cfg.get("click_max_hold_ms", 600)):
            return 0.0  # dragging: get out of the way
        base = min(max(float(self.cfg.get("hand_opacity", 0.55)), 0.0), 1.0)
        return base * (HOVER_DIM if hovering else 1.0)

    def step(self, target: float, dt: float) -> None:
        delta = target - self.alpha
        limit = FADE_PER_S * dt
        self.alpha += max(-limit, min(limit, delta))

    def _map(self, pts: list[Pt], w: float, h: float) -> list[QPointF]:
        area = min(max(float(self.cfg.get("frame_active_area", 0.7)), 0.1), 1.0)
        margin = (1.0 - area) / 2.0
        return [QPointF((x - margin) / area * w, (y - margin) / area * h) for x, y in pts]

    def layout(self, w: float, h: float, mode: str, cursor: Pt | None) -> list[list[QPointF]]:
        """Screen positions of every hand's 21 points (empty when hidden)."""
        if self.alpha <= 0.01 or not self.hands:
            return []
        out = []
        k = min(max(float(self.cfg.get("hand_scale", 0.45)), 0.1), 1.5)
        for pts in self.hands:
            mapped = self._map(pts, w, h)
            pinned = len(self.hands) == 1 and cursor is not None and mode == "POINTER"
            if pinned and cursor is not None:
                dx, dy = cursor[0] - mapped[8].x(), cursor[1] - mapped[8].y()
                mapped = [QPointF(q.x() + dx, q.y() + dy) for q in mapped]
            # shrink around the index tip (pinned) or the palm center, so the ghost
            # is a compact hint instead of covering the screen
            anchor = mapped[8] if pinned else mapped[9]
            out.append([anchor + (q - anchor) * k for q in mapped])
        return out

    def bounds(self, w: float, h: float, mode: str, cursor: Pt | None) -> QRect:
        """Area the ghost covers (with room for glow and label), for partial repaints."""
        rect = QRect()
        for pts in self.layout(w, h, mode, cursor):
            xs, ys = [q.x() for q in pts], [q.y() for q in pts]
            r = QRect(int(min(xs)) - 80, int(min(ys)) - 20, int(max(xs) - min(xs)) + 160,
                      int(max(ys) - min(ys)) + 70)  # fmt: skip
            rect = rect.united(r)
        return rect

    def paint(
        self,
        p: QPainter,
        w: float,
        h: float,
        mode: str,
        cursor: Pt | None,
        pressed: bool,
    ) -> None:
        color = QColor(theme.MODE_COLORS.get(mode, theme.ACCENT))
        for i, mapped in enumerate(self.layout(w, h, mode, cursor)):
            self._paint_hand(p, mapped, color)
            if i == 0:
                self._paint_label(p, mapped[0], mode, pressed, color)

    def _paint_hand(self, p: QPainter, pts: list[QPointF], color: QColor) -> None:
        a = self.alpha
        fill = QColor(color)
        fill.setAlphaF(0.18 * a)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawPolygon(QPolygonF([pts[i] for i in PALM]))

        glow = QColor(color)
        glow.setAlphaF(0.25 * a)
        p.setPen(QPen(glow, 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for s, e in CONNECTIONS:
            p.drawLine(pts[s], pts[e])
        bone = QColor(color)
        bone.setAlphaF(0.9 * a)
        p.setPen(QPen(bone, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for s, e in CONNECTIONS:
            p.drawLine(pts[s], pts[e])

        joint = QColor(theme.TEXT)
        joint.setAlphaF(0.95 * a)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(joint)
        for i, q in enumerate(pts):
            r = 4.0 if i in TIPS else 2.5
            p.drawEllipse(q, r, r)

    def _paint_label(
        self, p: QPainter, wrist: QPointF, mode: str, pressed: bool, color: QColor
    ) -> None:
        text = "Pinch" if pressed and mode == "POINTER" else LABELS.get(mode)
        if not text:
            return
        la = min(1.0, self.alpha * 1.7)  # label stays readable over busy pages
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        tw = p.fontMetrics().horizontalAdvance(text) + 22
        rect = QRectF(wrist.x() - tw / 2, wrist.y() + 14, tw, 26)
        bg = QColor(22, 24, 29)
        bg.setAlphaF(0.9 * la)
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 13, 13)
        dot = QColor(color)
        dot.setAlphaF(la)
        p.setBrush(dot)
        p.drawEllipse(QPointF(rect.left() + 11, rect.center().y()), 3.5, 3.5)
        txt = QColor(theme.TEXT)
        txt.setAlphaF(la)
        p.setPen(txt)
        p.drawText(rect.adjusted(14, 0, 0, 0), Qt.AlignmentFlag.AlignCenter, text)
