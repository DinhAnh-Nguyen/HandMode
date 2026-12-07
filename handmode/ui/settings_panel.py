"""Settings window: one editable row per numeric/bool threshold in config.DEFAULTS.

Changes apply live (config.set) so gestures can be tuned during the demo.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from handmode.core.config import DEFAULTS, Config
from handmode.ui import theme

HIDDEN = {"enabled", "click_method", "custom_gestures", "handedness", "panic_hotkey"}


def label_for(key: str) -> str:
    text = key.replace("_", " ")
    return text[:1].upper() + text[1:]


CHOICES: dict[str, tuple[str, ...]] = {"cursor_anchor": ("knuckle", "tip")}


def editable_keys() -> list[str]:
    return [
        k
        for k, v in DEFAULTS.items()
        if k not in HIDDEN and (k in CHOICES or isinstance(v, (bool, int, float)))
    ]


class SettingsPanel(QWidget):
    def __init__(self, cfg: Config) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.cfg = cfg
        self.setWindowTitle("HandMode settings")
        self.resize(420, 640)
        self.setStyleSheet(f"background:{theme.BG}; color:{theme.TEXT}; font-family:'Segoe UI';")
        self.editors: dict[str, QWidget] = {}

        form_host = QWidget()
        form = QFormLayout(form_host)
        for key in editable_keys():
            editor = self._make_editor(key, cfg.get(key))
            self.editors[key] = editor
            form.addRow(label_for(key), editor)

        scroll = QScrollArea()
        scroll.setWidget(form_host)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        save = QPushButton("Save")
        save.clicked.connect(self.cfg.save)
        reset = QPushButton("Reset to defaults")
        reset.clicked.connect(self.reset_defaults)
        buttons = QHBoxLayout()
        buttons.addWidget(reset)
        buttons.addStretch(1)
        buttons.addWidget(save)

        layout = QVBoxLayout(self)
        layout.addWidget(scroll, 1)
        layout.addLayout(buttons)

    def _make_editor(self, key: str, value: Any) -> QWidget:
        default = DEFAULTS[key]
        if key in CHOICES:
            combo = QComboBox()
            combo.addItems(CHOICES[key])
            combo.setCurrentText(str(value))
            combo.currentTextChanged.connect(lambda v, k=key: self.cfg.set(k, str(v)))
            return combo
        if isinstance(default, bool):
            box = QCheckBox()
            box.setChecked(bool(value))
            box.toggled.connect(lambda v, k=key: self.cfg.set(k, bool(v)))
            return box
        if isinstance(default, int):
            spin = QSpinBox()
            spin.setRange(0, 10000)
            spin.setValue(int(value))
            spin.valueChanged.connect(lambda v, k=key: self.cfg.set(k, int(v)))
            return spin
        dspin = QDoubleSpinBox()
        dspin.setDecimals(3)
        dspin.setRange(0.0, 100.0)
        dspin.setSingleStep(0.01 if default < 1 else 0.1)
        dspin.setValue(float(value))
        dspin.valueChanged.connect(lambda v, k=key: self.cfg.set(k, float(v)))
        return dspin

    def reset_defaults(self) -> None:
        for key, editor in self.editors.items():
            value = DEFAULTS[key]
            if isinstance(editor, QComboBox):
                editor.setCurrentText(str(value))
            elif isinstance(editor, QCheckBox):
                editor.setChecked(bool(value))
            elif isinstance(editor, QSpinBox):
                editor.setValue(int(value))
            elif isinstance(editor, QDoubleSpinBox):
                editor.setValue(float(value))
