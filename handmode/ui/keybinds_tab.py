"""Keybinds window (Part 3, WS4): record your own hand pose and pick what it does.

- Every saved gesture is a row: on/off switch, name, action, Test, Edit, Delete.
- The editor records 5 samples of a pose (3 s countdown first). Gesture mode is paused
  while recording, so holding the pose does not click anything.
- Actions: key combo, open app, type text, macro (see actions/custom_actions.py).
- Import / Export share bindings as a JSON file.
It writes ``cfg["custom_gestures"]``; the custom gesture engine (WS2) reads it.
"""

from __future__ import annotations

import json
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from handmode.actions import custom_actions as ca
from handmode.core.config import Config
from handmode.core.contracts import GestureEvent
from handmode.ui import theme
from handmode.ui.app_profiles import AppProfileEditor, summary
from handmode.ui.bridge import UiBridge
from handmode.ui.keybinds import SAMPLES, Recorder, export_doc, hand_from_frame, merge_import
from handmode.ui.keybinds import new_gesture as make_gesture
from handmode.ui.sidebar import Switch

PLACEHOLDERS = {
    "keys": "ctrl+shift+t",
    "launch": "notepad   (or a file, folder or https:// link)",
    "text": "Text to type",
    "macro": "keys:ctrl+l; text:github.com; keys:enter",
}

STYLE = (
    theme.STYLESHEET
    + f"""
KeybindsTab {{ background: {theme.BG}; }}
#Row {{ background: {theme.PANEL}; border: 1px solid #2c303a; border-radius: 10px; }}
#Editor {{ background: {theme.PANEL}; border: 1px solid {theme.ACCENT}; border-radius: 10px; }}
QLineEdit, QComboBox {{ background: {theme.BG}; border: 1px solid #2c303a; border-radius: 6px;
    padding: 6px; min-height: 22px; }}
QScrollArea, #Rows {{ background: transparent; }}
#Error {{ color: {theme.DANGER}; }}
"""
)


class KeybindsTab(QWidget):
    def __init__(self, bridge: UiBridge, cfg: Config) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.bridge = bridge
        self.cfg = cfg
        self.setWindowTitle("HandMode keybinds")
        self.resize(600, 820)
        self.setStyleSheet(STYLE)
        self.editing: dict | None = None
        self.recorder: Recorder | None = None
        self._paused_enabled: bool | None = None

        title = QLabel("Keybinds")
        title.setObjectName("Title")
        intro = QLabel(
            "Teach HandMode your own hand pose and pick what it does. "
            "Hold the pose for a moment to run it."
        )
        intro.setObjectName("Muted")
        intro.setWordWrap(True)

        self.rows_host = QWidget()
        self.rows = QVBoxLayout(self.rows_host)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(8)
        scroll = QScrollArea()
        scroll.setWidget(self.rows_host)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        self.rows_host.setObjectName("Rows")

        self.editor = self._build_editor()

        self.add_btn = QPushButton("+  New gesture")
        self.add_btn.clicked.connect(lambda: self.open_editor(None))
        imp = QPushButton("Import...")
        imp.clicked.connect(self.import_file)
        exp = QPushButton("Export...")
        exp.clicked.connect(self.export_file)
        self.note = QLabel("")
        self.note.setObjectName("Muted")
        footer = QHBoxLayout()
        footer.addWidget(self.add_btn)
        footer.addWidget(self.note, 1)
        footer.addWidget(imp)
        footer.addWidget(exp)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)
        root.addWidget(title)
        root.addWidget(intro)
        root.addWidget(scroll, 1)
        root.addWidget(self.editor)
        root.addLayout(footer)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        bridge.gesture.connect(self.on_event)
        bridge.config_changed.connect(self._on_config)
        self.editor.hide()
        self.refresh()

    # data ----------------------------------------------------------------
    def gestures(self) -> list[dict]:
        return [dict(g) for g in self.cfg.get("custom_gestures", []) or []]

    def store(self, gestures: list[dict]) -> None:
        self.cfg.set("custom_gestures", gestures)
        self.cfg.save()

    def _on_config(self, key: str, _value: object) -> None:
        if key == "custom_gestures":
            self.refresh()

    # list ----------------------------------------------------------------
    def refresh(self) -> None:
        while self.rows.count():
            item = self.rows.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()
        gestures = self.gestures()
        if not gestures:
            empty = QLabel("No custom gestures yet. Press  + New gesture  to record one.")
            empty.setObjectName("Muted")
            empty.setWordWrap(True)
            self.rows.addWidget(empty)
        for g in gestures:
            self.rows.addWidget(self._row(g))
        self.rows.addStretch(1)

    def _row(self, g: dict) -> QWidget:
        row = QFrame()
        row.setObjectName("Row")
        h = QHBoxLayout(row)
        h.setContentsMargins(10, 8, 10, 8)
        text = QVBoxLayout()
        name = QLabel(g["name"])
        name.setStyleSheet("font-weight: 600; font-size: 11pt;")
        extra = summary(g)
        what = QLabel(
            f"{ca.describe(g['action'])}   ·   {len(g.get('samples', []))} samples"
            + ("\n" + extra if extra else "")
        )
        what.setObjectName("Muted")
        text.addWidget(name)
        text.addWidget(what)
        h.addLayout(text, 1)
        on = Switch("On" if g.get("enabled", True) else "Off")
        on.setChecked(bool(g.get("enabled", True)))
        on.setFixedWidth(110)
        on.toggled.connect(lambda v, gid=g["id"]: self.set_enabled(gid, v))
        h.addWidget(on)
        for label, fn in (
            ("Test", lambda _=False, gg=g: self.test(gg)),
            ("Edit", lambda _=False, gg=g: self.open_editor(gg)),
            ("Delete", lambda _=False, gid=g["id"]: self.delete(gid)),
        ):
            b = QPushButton(label)
            b.setMinimumHeight(36)
            b.clicked.connect(fn)
            h.addWidget(b)
        return row

    def set_enabled(self, gid: str, on: bool) -> None:
        self.store([dict(g, enabled=on) if g["id"] == gid else g for g in self.gestures()])

    def delete(self, gid: str) -> None:
        self.store([g for g in self.gestures() if g["id"] != gid])

    def test(self, g: dict) -> None:
        """Run the action now, through the normal bus -> dispatcher path."""
        data = {"gesture_id": g["id"], "action": g["action"]}
        self.bridge.bus.publish(GestureEvent("custom", time.monotonic(), data))

    # editor --------------------------------------------------------------
    def _build_editor(self) -> QFrame:
        box = QFrame()
        box.setObjectName("Editor")
        v = QVBoxLayout(box)
        v.setContentsMargins(12, 12, 12, 12)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Name, like 'Peace = new tab'")
        self.kind_box = QComboBox()
        for kind in ca.KINDS:
            self.kind_box.addItem(ca.LABELS[kind], kind)
        self.kind_box.currentIndexChanged.connect(self._on_kind)
        self.value_edit = QLineEdit()
        self.value_edit.textChanged.connect(self._validate)
        action = QHBoxLayout()
        action.addWidget(self.kind_box)
        action.addWidget(self.value_edit, 1)
        self.error = QLabel("")
        self.error.setObjectName("Error")
        self.record_btn = QPushButton(f"Record pose ({SAMPLES} samples)")
        self.record_btn.setMinimumHeight(40)
        self.record_btn.clicked.connect(self.start_recording)
        self.record_status = QLabel("")
        self.record_status.setObjectName("Muted")
        self.save_btn = QPushButton("Save")
        self.save_btn.clicked.connect(self.save_editor)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.close_editor)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.save_btn)
        for w in (QLabel("Name"), self.name_edit, QLabel("Action")):
            v.addWidget(w)
        v.addLayout(action)
        v.addWidget(self.error)
        self.profile = AppProfileEditor()
        v.addWidget(self.profile)
        v.addWidget(self.record_btn)
        v.addWidget(self.record_status)
        v.addLayout(buttons)
        return box

    def open_editor(self, g: dict | None) -> None:
        self.editing = dict(g) if g else make_gesture("", "keys:")
        self.name_edit.setText(self.editing["name"] if g else "")
        kind = ca.kind_of(self.editing["action"])
        self.kind_box.setCurrentIndex(max(0, self.kind_box.findData(kind)))
        self.value_edit.setText(ca.value_of(self.editing["action"]))
        n = len(self.editing.get("samples", []))
        self.record_status.setText(f"{n} samples recorded" if n else "No pose recorded yet")
        self._on_kind()
        self.profile.load(self.editing)
        self.editor.show()
        self.add_btn.setEnabled(False)

    def close_editor(self) -> None:
        self.stop_recording()
        self.editing = None
        self.editor.hide()
        self.add_btn.setEnabled(True)

    def _on_kind(self) -> None:
        self.value_edit.setPlaceholderText(PLACEHOLDERS.get(self.kind_box.currentData(), ""))
        self._validate()

    def action_text(self) -> str:
        return ca.make(self.kind_box.currentData(), self.value_edit.text())

    def _validate(self) -> bool:
        problem = ca.validate(self.action_text()) if self.value_edit.text().strip() else None
        self.error.setText(problem or "")
        return problem is None

    def save_editor(self) -> bool:
        if self.editing is None:
            return False
        if not self.value_edit.text().strip() or not self._validate():
            self.error.setText(self.error.text() or "Pick what the gesture does")
            return False
        if not self.editing.get("samples"):
            self.error.setText("Record the pose first")
            return False
        g = dict(
            self.editing,
            name=self.name_edit.text().strip() or "My gesture",
            action=self.action_text(),
            **self.profile.values(),
        )
        gestures = self.gestures()
        ids = [x["id"] for x in gestures]
        if g["id"] in ids:
            gestures[ids.index(g["id"])] = g
        else:
            gestures.append(g)
        self.store(gestures)
        self.close_editor()
        return True

    # recording -----------------------------------------------------------
    def start_recording(self) -> None:
        if self.editing is None:
            return
        self.recorder = Recorder(time.monotonic())
        if self._paused_enabled is None:  # pause gestures so the pose does not click
            self._paused_enabled = bool(self.cfg.get("enabled", True))
            self.cfg.set("enabled", False)
        self.record_btn.setEnabled(False)
        self._timer.start(100)
        self._tick()

    def stop_recording(self) -> None:
        self._timer.stop()
        self.recorder = None
        self.record_btn.setEnabled(True)
        if self._paused_enabled is not None:
            self.cfg.set("enabled", self._paused_enabled)
            self._paused_enabled = None

    def on_event(self, e: GestureEvent) -> None:
        if e.name == "hand.frame" and self.recorder is not None:
            self.recorder.feed(hand_from_frame(e.data), time.monotonic())

    def _tick(self) -> None:
        rec = self.recorder
        if rec is None:
            return
        now = time.monotonic()
        rec.tick(now)
        self.record_status.setText(rec.status(now))
        if rec.done and self.editing is not None:
            self.editing["samples"] = rec.samples
        if rec.done or rec.failed:
            status = rec.status(now)
            self.stop_recording()
            self.record_status.setText(status)

    # import / export -----------------------------------------------------
    def export_file(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export keybinds", "handmode-keybinds.json", "JSON (*.json)"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(export_doc(self.gestures()), f, indent=2)

    def import_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import keybinds", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                merged, count = merge_import(self.gestures(), json.load(f))
        except (OSError, ValueError) as e:
            self.note.setText(f"Import failed: {e}")
            return
        self.store(merged)
        self.note.setText(f"Imported {count} gesture{'' if count == 1 else 's'}")

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self.stop_recording()  # never leave gesture mode paused
        super().closeEvent(event)
