"""Click A/B test window (Part 2, WS4).

Pick a click method, press Start, then click the targets that pop up (with gestures).
Time and misses are logged per method, and the results chart compares them:
two small bar charts (time per target, misses per target), never one chart with two
y-axes. Esc or the Stop button ends a round early. Ctrl+Alt+G still works as always.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from handmode.core.config import Config
from handmode.ui import theme
from handmode.ui.click_test import (
    METHODS,
    RADIUS,
    TARGETS,
    MethodStats,
    Round,
    add_result,
    summarize,
    verdict,
)

GRID = "#2c303a"


class ResultsChart(QWidget):
    """Two small multiples sharing the method axis: time (ms) and misses per target."""

    PANELS = (("Time per target (ms)", "mean_ms"), ("Misses per target", "miss_rate"))

    def __init__(self) -> None:
        super().__init__()
        self.stats: list[MethodStats] = []
        self.setMinimumSize(560, 220)
        self.setMouseTracking(True)
        self._bars: list[tuple[QRectF, str]] = []

    def set_stats(self, stats: list[MethodStats]) -> None:
        self.stats = stats
        self.update()

    @staticmethod
    def fmt(key: str, v: float) -> str:
        return f"{v:.0f}" if key == "mean_ms" else f"{v:.2f}"

    def paintEvent(self, _e) -> None:  # noqa: N802 (Qt name)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._bars = []
        gap = 28
        pw = (self.width() - gap) / 2
        for i, (title, key) in enumerate(self.PANELS):
            self._panel(p, QRectF(i * (pw + gap), 0, pw, self.height()), title, key)
        p.end()

    def _panel(self, p: QPainter, r: QRectF, title: str, key: str) -> None:
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(r.left(), r.top(), r.width(), 20), Qt.AlignmentFlag.AlignLeft, title)
        plot = QRectF(r.left(), r.top() + 44, r.width(), r.height() - 44 - 26)
        values = [getattr(s, key) for s in self.stats if s.rounds]
        top = max(values) * 1.15 if values and max(values) > 0 else 1.0
        p.setPen(QPen(QColor(GRID), 1))  # recessive baseline only
        p.drawLine(QPointF(plot.left(), plot.bottom()), QPointF(plot.right(), plot.bottom()))
        n = len(METHODS)
        slot = plot.width() / n
        bw = min(56.0, slot * 0.5)
        for j, s in enumerate(self.stats or [MethodStats(m, 0, 0, 0) for m in METHODS]):
            cx = plot.left() + slot * (j + 0.5)
            p.setFont(QFont("Segoe UI", 9))
            p.setPen(QColor(theme.MUTED))
            label_rect = QRectF(cx - slot / 2, plot.bottom() + 4, slot, 20)
            p.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, s.method.title())
            if not s.rounds:
                p.drawText(
                    QRectF(cx - slot / 2, plot.bottom() - 24, slot, 20),
                    Qt.AlignmentFlag.AlignCenter,
                    "not tested",
                )
                continue
            v = getattr(s, key)
            h = max(2.0, plot.height() * v / top)
            bar = QRectF(cx - bw / 2, plot.bottom() - h, bw, h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            # rounded data end, square at the baseline
            p.drawRoundedRect(bar, 4, 4)
            p.drawRect(QRectF(bar.left(), bar.bottom() - min(4.0, h), bw, min(4.0, h)))
            p.setPen(QColor(theme.TEXT))  # value in text ink, never the series color
            p.drawText(
                QRectF(cx - slot / 2, bar.top() - 20, slot, 18),
                Qt.AlignmentFlag.AlignCenter,
                self.fmt(key, v),
            )
            rounds = f"{s.rounds} round{'' if s.rounds == 1 else 's'}"
            tip = f"{s.method.title()}: {self.fmt(key, v)} ({rounds})"
            hit = QRectF(cx - slot / 2, plot.top(), slot, plot.height())  # bigger than the bar
            self._bars.append((hit, f"{title}\n{tip}"))

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 (Qt name)
        pos = e.position()
        for rect, tip in self._bars:
            if rect.contains(pos):
                QToolTip.showText(e.globalPosition().toPoint(), tip, self)
                return
        QToolTip.hideText()


class ClickTestWindow(QWidget):
    def __init__(self, cfg: Config) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.cfg = cfg
        self.round: Round | None = None
        self.flash: tuple[float, float, bool] | None = None
        self.setStyleSheet(theme.STYLESHEET)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self.panel = QFrame(self)
        self.panel.setObjectName("Panel")
        self.panel.setStyleSheet(
            f"#Panel {{ background: {theme.BG}; border: 1px solid {GRID}; border-radius: 14px; }}"
        )
        v = QVBoxLayout(self.panel)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(10)
        title = QLabel("Click test")
        title.setObjectName("Title")
        intro = QLabel(
            f"Pick a click method, press Start, then click the {TARGETS} targets as fast "
            "as you can. Do a round with each method to see which works best for you."
        )
        intro.setWordWrap(True)
        intro.setObjectName("Muted")
        seg = QHBoxLayout()
        self.group = QButtonGroup(self)
        self.method_buttons: dict[str, QPushButton] = {}
        for m in METHODS:
            b = QPushButton(m.title())
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.setMinimumHeight(40)
            b.clicked.connect(lambda _=False, mm=m: self.cfg.set("click_method", mm))
            self.group.addButton(b)
            self.method_buttons[m] = b
            seg.addWidget(b)
        self.chart = ResultsChart()
        self.table = QLabel("")
        self.table.setObjectName("Muted")
        self.table.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.verdict = QLabel("")
        self.start_btn = QPushButton("Start")
        self.start_btn.setObjectName("Toggle")
        self.start_btn.setProperty("on", "true")
        self.start_btn.clicked.connect(self.start)
        clear = QPushButton("Clear results")
        clear.clicked.connect(self.clear_results)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        buttons = QHBoxLayout()
        buttons.addWidget(clear)
        buttons.addStretch(1)
        buttons.addWidget(close)
        buttons.addWidget(self.start_btn)
        for w in (title, intro):
            v.addWidget(w)
        v.addLayout(seg)
        v.addWidget(self.chart, 1)
        v.addWidget(self.table)
        v.addWidget(self.verdict)
        v.addLayout(buttons)

        self.stop_btn = QPushButton("Stop", self)
        self.stop_btn.setMinimumSize(110, 44)
        self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.hide()
        self.refresh()

    # state ---------------------------------------------------------------
    def results(self) -> list[dict]:
        return list(self.cfg.get("click_test_results", []) or [])

    def refresh(self) -> None:
        method = self.cfg.get("click_method", "pinch")
        if method in self.method_buttons:
            self.method_buttons[method].setChecked(True)
        stats = summarize(self.results())
        self.chart.set_stats(stats)
        rows = [
            f"{s.method.title():<6}  {s.rounds} round{'' if s.rounds == 1 else 's'}   "
            f"{s.mean_ms:5.0f} ms   "
            f"{s.miss_rate:.2f} misses / target"
            for s in stats
            if s.rounds
        ]
        self.table.setText("\n".join(rows) or "No rounds yet.")
        self.table.setFont(QFont("Consolas", 9))
        self.verdict.setText(verdict(stats))

    def clear_results(self) -> None:
        self.cfg.set("click_test_results", [])
        self.cfg.save()
        self.refresh()

    def open(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.refresh()
        self._layout_panel()
        self.panel.show()
        self.show()
        self.raise_()
        self.activateWindow()

    def _layout_panel(self) -> None:
        w, h = 640, 560
        self.panel.setGeometry((self.width() - w) // 2, (self.height() - h) // 2, w, h)
        self.stop_btn.move(self.width() // 2 - 55, 24)

    def resizeEvent(self, e) -> None:  # noqa: N802 (Qt name)
        self._layout_panel()
        super().resizeEvent(e)

    def start(self) -> None:
        method = str(self.cfg.get("click_method", "pinch"))
        self.round = Round(self.width(), self.height(), method)
        self.round.start()
        self.panel.hide()
        self.stop_btn.show()
        self.update()

    def stop(self) -> None:
        r = self.round
        self.round = None
        if r is not None and r.times_ms:
            self.cfg.set("click_test_results", add_result(self.results(), r.result()))
            self.cfg.save()
        self.stop_btn.hide()
        self.refresh()
        self.panel.show()
        self.update()

    # input / paint -------------------------------------------------------
    def mousePressEvent(self, e) -> None:  # noqa: N802 (Qt name)
        if self.round is None or e.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        pos = e.position()
        hit = self.round.click(pos.x(), pos.y())
        self.flash = (pos.x(), pos.y(), hit)
        if self.round.done:
            self.stop()
        self.update()

    def keyPressEvent(self, e) -> None:  # noqa: N802 (Qt name)
        if e.key() == Qt.Key.Key_Escape:
            self.stop() if self.round else self.close()
            return
        super().keyPressEvent(e)

    def paintEvent(self, _e) -> None:  # noqa: N802 (Qt name)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(16, 18, 22, 235))
        r = self.round
        if r is not None and r.target is not None:
            x, y = r.target
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(79, 140, 255, 60))
            p.drawEllipse(QPointF(x, y), RADIUS + 10, RADIUS + 10)
            p.setBrush(QColor(theme.ACCENT))
            p.drawEllipse(QPointF(x, y), RADIUS, RADIUS)
            p.setBrush(QColor("white"))
            p.drawEllipse(QPointF(x, y), 5, 5)
            p.setPen(QColor(theme.MUTED))
            p.setFont(QFont("Segoe UI", 11))
            p.drawText(
                QRectF(0, 76, self.width(), 24),
                Qt.AlignmentFlag.AlignCenter,
                f"{r.method.title()} · target {r.index + 1} / {TARGETS} · misses {r.misses}",
            )
        if self.flash is not None:
            fx, fy, hit = self.flash
            p.setPen(QPen(QColor(theme.OK if hit else theme.DANGER), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(fx, fy), 10, 10)
        p.end()

    def closeEvent(self, e) -> None:  # noqa: N802 (Qt name)
        if self.round is not None:
            self.stop()
        super().closeEvent(e)
