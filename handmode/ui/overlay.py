"""Full-screen, transparent, click-through overlay.

Shows: mode badge (top center), click feedback ripples, cursor ring while a hand is
tracked, "Closing..." banner on close.pending, and a highlight rect when WS3 UIA
hover data arrives (event "hover.rect" {x, y, w, h} in physical pixels, from uia/hover.py),
and a "Too many hands" warning while ``hands.interference`` is active (contract v7).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from handmode.core.config import config
from handmode.core.contracts import GestureEvent
from handmode.ui import theme
from handmode.ui.bridge import UiBridge
from handmode.ui.ghost_hand import GhostHand

RIPPLE_MS = 450
BADGE_MS = 1800


@dataclass
class Ripple:
    x: float
    y: float
    start: float
    color: str


class Overlay(QWidget):
    def __init__(self, bridge: UiBridge) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())

        self.mode = "OFF"
        self.badge_until = 0.0
        self.cursor_pos: tuple[float, float] | None = None
        self.cursor_seen = 0.0
        self.pressed = False
        self.pressed_at = 0.0
        self.ghost = GhostHand(bridge.cfg)
        self._last_tick = time.monotonic()
        self._last_dirty = QRect()
        self.ripples: list[Ripple] = []
        self.closing: dict | None = None
        self.closing_started = 0.0
        self.hover_rect: QRectF | None = None
        self.interference: dict | None = None  # contract v7 hands.interference
        self.camera_lost = False  # contract v9 camera.status
        self.locked = False  # person.lock: someone owns control
        self.hint_until = 0.0  # "ignoring other hand" hint, shown once per session
        self._hint_shown = False

        bridge.gesture.connect(self.on_event)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    # events ------------------------------------------------------------
    def _px(self, data: dict) -> tuple[float, float] | None:
        if "x" not in data or "y" not in data:
            return None
        return data["x"] * self.width(), data["y"] * self.height()

    def on_event(self, e: GestureEvent) -> None:
        now = time.monotonic()
        name = e.name
        if name == "mode.changed":
            self.mode = str(e.data.get("new", self.mode)).split(".")[-1]
            self.badge_until = now + BADGE_MS / 1000
        elif name == "cursor.move":
            self.cursor_pos = self._px(e.data)
            self.cursor_seen = now
        elif name in ("click.down", "click.right"):
            p = self._px(e.data)
            if p:
                color = theme.ACCENT if name == "click.down" else "#f59e0b"
                self.ripples.append(Ripple(p[0], p[1], now, color))
                self.cursor_pos, self.cursor_seen = p, now
            self.pressed = name == "click.down"
            if self.pressed:
                self.pressed_at = now
        elif name == "click.up":
            self.pressed = False
        elif name == "close.pending":
            self.closing = dict(e.data)
            self.closing_started = now
        elif name in ("close.cancel", "close.confirm"):
            if name == "close.cancel" and self.closing is not None:
                self.closing = {**self.closing, "cancelled": True}
                self.closing_started = now
            else:
                self.closing = None
        elif name == "camera.status":
            self.camera_lost = not e.data.get("connected", True)
        elif name == "person.lock":
            self.locked = bool(e.data.get("locked"))
        elif name == "person.ignored":
            if not self._hint_shown:
                self._hint_shown = True
                self.hint_until = now + 4.0
        elif name == "hands.interference":
            self.interference = dict(e.data) if e.data.get("active") else None
        elif name == "hand.frame":
            self.ghost.on_frame(e.data, now)
        elif name == "hover.rect":
            d = e.data
            if d:
                dpr = self.devicePixelRatioF() or 1.0
                g = self.geometry()
                self.hover_rect = QRectF(
                    d["x"] / dpr - g.x(), d["y"] / dpr - g.y(), d["w"] / dpr, d["h"] / dpr
                )
            else:
                self.hover_rect = None
        # no repaint here: _tick repaints only the areas that changed, max 60 Hz

    def _tick(self) -> None:
        now = time.monotonic()
        dt, self._last_tick = now - self._last_tick, now
        held = now - self.pressed_at if self.pressed else 0.0
        target = self.ghost.target_alpha(
            now, self.mode, held, self.closing is not None, self.hover_rect is not None
        )
        self.ghost.step(target, dt)
        self.ripples = [r for r in self.ripples if now - r.start < RIPPLE_MS / 1000]
        if self.closing and self.closing.get("cancelled") and now - self.closing_started > 0.6:
            self.closing = None
        if self.closing and not self.closing.get("cancelled") and now - self.closing_started > 2.0:
            self.closing = None  # safety: never leave the banner stuck
        if self.cursor_pos and now - self.cursor_seen > 0.5:
            self.cursor_pos = None
        dirty = self._content_rect(now)
        region = dirty.united(self._last_dirty)
        if not region.isEmpty():
            self.update(region)  # partial repaint: full-screen redraws were the slowdown
        self._last_dirty = dirty

    def _content_rect(self, now: float) -> QRect:
        """Everything currently drawn, so we repaint just that (plus what was there)."""
        w, h = self.width(), self.height()
        r = QRect()
        if self.cursor_pos is not None:
            r = r.united(QRect(int(self.cursor_pos[0]) - 24, int(self.cursor_pos[1]) - 24, 48, 48))
        for rp in self.ripples:
            r = r.united(QRect(int(rp.x) - 44, int(rp.y) - 44, 88, 88))
        r = r.united(self.ghost.bounds(w, h, self.mode, self.cursor_pos))
        if self.hover_rect is not None:
            r = r.united(self.hover_rect.toAlignedRect().adjusted(-10, -10, 10, 10))
        if now < self.badge_until:
            r = r.united(QRect(w // 2 - 260, 16, 520, 56))
        if self.locked or now < self.hint_until:
            r = r.united(QRect(w - 330, 16, 320, 90))
        if self.closing is not None:
            r = r.united(QRect(w // 2 - 450, int(h * 0.42) - 10, 900, 80))
        if self.interference is not None:
            r = r.united(QRect(w // 2 - 450, 76, 900, 96))
        if self.camera_lost:
            r = r.united(QRect(w // 2 - 450, 176, 900, 96))
        return r

    # painting ----------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        now = time.monotonic()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self.hover_rect is not None:
            p.setPen(QPen(QColor(theme.ACCENT), 3))
            p.setBrush(QColor(79, 140, 255, 40))
            p.drawRoundedRect(self.hover_rect.adjusted(-4, -4, 4, 4), 8, 8)

        for r in self.ripples:
            k = (now - r.start) / (RIPPLE_MS / 1000)
            c = QColor(r.color)
            c.setAlphaF(max(0.0, 0.9 * (1 - k)))
            p.setPen(QPen(c, 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            rad = 8 + 30 * k
            p.drawEllipse(QPointF(r.x, r.y), rad, rad)

        self.ghost.paint(p, self.width(), self.height(), self.mode, self.cursor_pos, self.pressed)

        if self.cursor_pos is not None and self.mode not in ("OFF",):
            c = QColor(theme.MODE_COLORS.get(self.mode, theme.ACCENT))
            c.setAlpha(220)
            p.setPen(QPen(c, 2))
            fill = QColor(c)
            fill.setAlpha(120 if self.pressed else 30)
            p.setBrush(fill)
            rad = 9 if self.pressed else 14
            p.drawEllipse(QPointF(*self.cursor_pos), rad, rad)

        if now < self.badge_until:
            self._draw_badge(p, self.mode)

        if self.locked:
            self._draw_pill(p, 24, "Locked to you")
        if now < self.hint_until:
            self._draw_pill(p, 72, "Ignoring other hand")
        if self.closing is not None:
            self._draw_closing(p, now)
        if self.interference is not None:
            self._draw_interference(p)
        if self.camera_lost:
            self._draw_warning(
                p,
                184,
                "Camera disconnected: reconnecting...",
                "Plug the webcam back in, or close the app that is using it.",
            )
        p.end()

    def _draw_pill(self, p: QPainter, top: float, text: str) -> None:
        p.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        w = p.fontMetrics().horizontalAdvance(text) + 36
        rect = QRectF(self.width() - w - 16, top, w, 36)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(22, 24, 29, 225))
        p.drawRoundedRect(rect, 18, 18)
        p.setPen(QColor(theme.TEXT))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_warning(self, p: QPainter, top: float, title: str, sub: str) -> None:
        p.setFont(QFont("Segoe UI", 14, QFont.Weight.DemiBold))
        w = max(p.fontMetrics().horizontalAdvance(title), 420) + 70
        rect = QRectF((self.width() - w) / 2, top, w, 78)
        p.setPen(QPen(QColor(theme.DANGER), 2))
        p.setBrush(QColor(22, 24, 29, 240))
        p.drawRoundedRect(rect, 14, 14)
        p.setPen(QColor(theme.TEXT))
        p.drawText(rect.adjusted(0, 10, 0, -38), Qt.AlignmentFlag.AlignCenter, title)
        p.setFont(QFont("Segoe UI", 10))
        p.setPen(QColor(theme.MUTED))
        p.drawText(rect.adjusted(0, 40, 0, -8), Qt.AlignmentFlag.AlignCenter, sub)

    def _draw_interference(self, p: QPainter) -> None:
        assert self.interference is not None
        if self.interference.get("reason") == "same_side":
            sub = "Two hands on the same side: is someone else in view?"
        else:
            sub = f"{self.interference.get('count', 3)} hands in view. Gestures are paused."
        title = "Too many hands: please put the extra hand away"
        p.setFont(QFont("Segoe UI", 14, QFont.Weight.DemiBold))
        w = max(p.fontMetrics().horizontalAdvance(title), 420) + 70
        rect = QRectF((self.width() - w) / 2, 84, w, 78)
        p.setPen(QPen(QColor(theme.DANGER), 2))
        p.setBrush(QColor(22, 24, 29, 240))
        p.drawRoundedRect(rect, 14, 14)
        p.setPen(QColor(theme.TEXT))
        p.drawText(rect.adjusted(0, 10, 0, -38), Qt.AlignmentFlag.AlignCenter, title)
        p.setFont(QFont("Segoe UI", 10))
        p.setPen(QColor(theme.MUTED))
        p.drawText(rect.adjusted(0, 40, 0, -8), Qt.AlignmentFlag.AlignCenter, sub)

    def _draw_badge(self, p: QPainter, mode: str) -> None:
        text = f"Gesture mode: {mode.title()}"
        font = QFont("Segoe UI", 12, QFont.Weight.DemiBold)
        p.setFont(font)
        w = p.fontMetrics().horizontalAdvance(text) + 44
        rect = QRectF((self.width() - w) / 2, 24, w, 40)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(22, 24, 29, 225))
        p.drawRoundedRect(rect, 20, 20)
        p.setBrush(QColor(theme.MODE_COLORS.get(mode, theme.ACCENT)))
        p.drawEllipse(QPointF(rect.left() + 20, rect.center().y()), 5, 5)
        p.setPen(QColor(theme.TEXT))
        p.drawText(rect.adjusted(30, 0, -6, 0), Qt.AlignmentFlag.AlignCenter, text)

    def _draw_closing(self, p: QPainter, now: float) -> None:
        assert self.closing is not None
        cancelled = self.closing.get("cancelled", False)
        target = self.closing.get("target", "tab")
        text = "Cancelled" if cancelled else f"Closing {target}... open your hand to cancel"
        font = QFont("Segoe UI", 15, QFont.Weight.DemiBold)
        p.setFont(font)
        w = p.fontMetrics().horizontalAdvance(text) + 60
        rect = QRectF((self.width() - w) / 2, self.height() * 0.42, w, 60)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(22, 24, 29, 235))
        p.drawRoundedRect(rect, 14, 14)
        color = QColor(theme.OK if cancelled else theme.DANGER)
        if not cancelled:
            window = max(float(config.get("punch_cancel_ms", 500)) / 1000, 0.05)
            k = min(1.0, (now - self.closing_started) / window)
            bar = QRectF(rect.left() + 12, rect.bottom() - 10, (rect.width() - 24) * (1 - k), 4)
            p.setBrush(color)
            p.drawRoundedRect(bar, 2, 2)
        p.setPen(color if cancelled else QColor(theme.TEXT))
        p.drawText(rect.adjusted(0, 0, 0, -6), Qt.AlignmentFlag.AlignCenter, text)
