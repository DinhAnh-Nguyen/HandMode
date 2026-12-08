"""Builds the whole UI. Used by __main__.py, or run alone for a demo:

    python -m handmode.ui.app --demo

The demo plays fake events through the overlay so the UI can be checked without a camera.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import cast

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from handmode.core.bus import EventBus
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent
from handmode.ui.bridge import UiBridge
from handmode.ui.click_test_window import ClickTestWindow
from handmode.ui.gestures_page import GesturesPage
from handmode.ui.keybinds_tab import KeybindsTab
from handmode.ui.overlay import Overlay
from handmode.ui.settings_panel import SettingsPanel
from handmode.ui.sidebar import Sidebar
from handmode.ui.tray import Tray
from handmode.ui.typing_bubble import TypingBubble


@dataclass
class Ui:
    bridge: UiBridge
    overlay: Overlay
    sidebar: Sidebar
    help: GesturesPage
    settings: SettingsPanel
    typing: TypingBubble
    keybinds: KeybindsTab
    click_test: ClickTestWindow
    tray: Tray


def build_ui(bus: EventBus, cfg: Config, app: QApplication) -> Ui:
    app.setQuitOnLastWindowClosed(False)
    bridge = UiBridge(bus, cfg)
    help_win = GesturesPage()
    settings = SettingsPanel(cfg)
    keybinds = KeybindsTab(bridge, cfg)
    click_test = ClickTestWindow(cfg)

    def show(w) -> None:
        w.show()
        w.raise_()
        w.activateWindow()

    overlay = Overlay(bridge)
    sidebar = Sidebar(
        bridge,
        cfg,
        on_help=lambda: show(help_win),
        on_settings=lambda: show(settings),
        on_quit=app.quit,
        on_keybinds=lambda: show(keybinds),
        on_click_test=click_test.open,
    )
    overlay.show()
    sidebar.show()

    def open_panel() -> None:
        show(sidebar)
        sidebar.expand()

    tray = Tray(bridge, cfg, on_show=open_panel, on_quit=app.quit)
    tray.show()
    app.aboutToQuit.connect(tray.hide)
    typing = TypingBubble(bridge, bus, cfg)
    return Ui(bridge, overlay, sidebar, help_win, settings, typing, keybinds, click_test, tray)


def _demo_hand_frame(x: float, y: float, pose: str, pinch: float) -> GestureEvent:
    """A synthetic hand.frame whose index tip sits at screen point (x, y)."""
    from handmode.vision.synth import make_hand

    area = 0.7
    margin = (1 - area) / 2
    raw_tip = (margin + x * area, margin + y * area)
    hand = make_hand((0.5, 0.7), pose, 0.12, pinch)
    dx, dy = raw_tip[0] - hand.landmarks[8][0], raw_tip[1] - hand.landmarks[8][1]
    pts = [[lx + dx, ly + dy] for lx, ly, _ in hand.landmarks]
    return GestureEvent("hand.frame", 0, {"hands": [{"landmarks": pts, "handedness": "Right"}]})


def _demo(ui: Ui) -> None:
    import math

    t = {"i": 0}

    def step() -> None:
        i = t["i"]
        t["i"] += 1
        ev = ui.bridge.inject
        if i == 0:
            ev(GestureEvent("mode.changed", 0, {"old": "OFF", "new": "POINTER"}))
        a = i / 40
        x, y = 0.5 + 0.25 * math.cos(a), 0.5 + 0.2 * math.sin(2 * a)
        ev(GestureEvent("cursor.move", 0, {"x": x, "y": y}))
        pinching = i % 90 in range(45, 51)
        ev(_demo_hand_frame(x, y, "point", 1.0 if pinching else 0.0))
        if i % 90 == 45:
            ev(GestureEvent("click.down", 0, {"x": x, "y": y, "method": "pinch"}))
        if i % 90 == 50:
            ev(GestureEvent("click.up", 0, {"x": x, "y": y, "method": "pinch"}))
        if i % 300 == 150:
            ev(GestureEvent("close.pending", 0, {"target": "tab"}))
        if i % 300 == 158:
            ev(GestureEvent("close.cancel", 0, {"target": "tab"}))

    timer = QTimer(ui.overlay)
    timer.timeout.connect(step)
    timer.start(33)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HandMode UI")
    parser.add_argument("--demo", action="store_true", help="play fake events")
    args = parser.parse_args(argv)
    app = cast(QApplication, QApplication.instance() or QApplication(sys.argv))
    bus = EventBus()
    cfg = Config().load()
    ui = build_ui(bus, cfg, app)
    if args.demo:
        _demo(ui)
    # drain the bus on the Qt thread for this standalone mode
    pump = QTimer()
    pump.timeout.connect(bus.dispatch_pending)
    pump.start(15)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
