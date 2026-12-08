"""Per-app profile editor for one custom gesture (Part 3, WS4). Used by the Keybinds tab.

- "Only in": the gesture works only in these apps (empty = every app).
- "In this app, do instead": a different action per app, e.g. Peace = new tab in
  chrome.exe, but play / pause in vlc.exe.
Stored on the gesture as ``apps: [exe]`` and ``app_actions: {exe: action}``; the
dispatcher picks the action for the app in front (actions/custom_actions.resolve_action).
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from handmode.actions import custom_actions as ca
from handmode.uia.foreground import normalize_app, running_apps

AppsFn = Callable[[], list[str]]


def parse_apps(text: str) -> list[str]:
    out: list[str] = []
    for part in text.replace(";", ",").split(","):
        app = normalize_app(part)
        if app and app not in out:
            out.append(app)
    return out


def summary(g: dict) -> str:
    """Short text for the gesture row, '' when the gesture works the same everywhere."""
    bits = []
    if g.get("apps"):
        bits.append("only in " + ", ".join(g["apps"]))
    n = len(g.get("app_actions") or {})
    if n:
        bits.append(f"{n} app-specific action{'' if n == 1 else 's'}")
    return " · ".join(bits)


class AppProfileEditor(QWidget):
    def __init__(self, apps: AppsFn = running_apps) -> None:
        super().__init__()
        self._apps_fn = apps
        self.overrides: dict[str, str] = {}

        self.toggle = QPushButton("Per-app  ▸")
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(self._show_body)
        self.body = QWidget()
        v = QVBoxLayout(self.body)
        v.setContentsMargins(0, 0, 0, 0)

        self.apps_edit = QLineEdit()
        self.apps_edit.setPlaceholderText("Every app   (or: chrome.exe, msedge.exe)")
        self.pick_only = QComboBox()
        self.pick_only.activated.connect(self._add_only)
        only = QHBoxLayout()
        only.addWidget(self.apps_edit, 1)
        only.addWidget(self.pick_only)

        self.rows = QVBoxLayout()
        self.app_box = QComboBox()
        self.app_box.setEditable(True)
        self.app_box.setMinimumWidth(130)
        self.kind_box = QComboBox()
        for kind in ca.KINDS:
            self.kind_box.addItem(ca.LABELS[kind], kind)
        self.value_edit = QLineEdit()
        self.value_edit.setPlaceholderText("space")
        add = QPushButton("Add")
        add.clicked.connect(self.add_override)
        adder = QHBoxLayout()
        adder.addWidget(self.app_box)
        adder.addWidget(self.kind_box)
        adder.addWidget(self.value_edit, 1)
        adder.addWidget(add)
        self.error = QLabel("")
        self.error.setObjectName("Error")

        only_label = QLabel("Only works in")
        instead_label = QLabel("In this app, do this instead")
        for w in (only_label,):
            v.addWidget(w)
        v.addLayout(only)
        v.addWidget(instead_label)
        v.addLayout(self.rows)
        v.addLayout(adder)
        v.addWidget(self.error)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.toggle)
        root.addWidget(self.body)
        self.body.hide()

    # data ----------------------------------------------------------------
    def load(self, g: dict) -> None:
        self.apps_edit.setText(", ".join(g.get("apps") or []))
        self.overrides = {normalize_app(k): v for k, v in (g.get("app_actions") or {}).items()}
        self.error.setText("")
        self._render()
        self.toggle.setChecked(bool(summary(g)))
        self._show_body(self.toggle.isChecked())

    def values(self) -> dict:
        return {"apps": parse_apps(self.apps_edit.text()), "app_actions": dict(self.overrides)}

    # ui ------------------------------------------------------------------
    def _show_body(self, on: bool) -> None:
        self.toggle.setText("Per-app  ▾" if on else "Per-app  ▸")
        if on:
            self._fill_pickers()
        self.body.setVisible(on)

    def _fill_pickers(self) -> None:
        try:
            apps = self._apps_fn()
        except OSError:
            apps = []
        self.pick_only.clear()
        self.pick_only.addItem("+ app")
        self.pick_only.addItems(apps)
        current = self.app_box.currentText()
        self.app_box.clear()
        self.app_box.addItems(apps)
        self.app_box.setEditText(current or (apps[0] if apps else ""))

    def _add_only(self, index: int) -> None:
        if index <= 0:
            return
        apps = parse_apps(self.apps_edit.text() + "," + self.pick_only.itemText(index))
        self.apps_edit.setText(", ".join(apps))
        self.pick_only.setCurrentIndex(0)

    def add_override(self) -> bool:
        app = normalize_app(self.app_box.currentText())
        action = ca.make(self.kind_box.currentData(), self.value_edit.text())
        problem = "Pick an app" if not app else ca.validate(action)
        self.error.setText(problem or "")
        if problem:
            return False
        self.overrides[app] = action
        self.value_edit.clear()
        self._render()
        return True

    def remove(self, app: str) -> None:
        self.overrides.pop(app, None)
        self._render()

    def _render(self) -> None:
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item is None:
                break
            w = item.widget()
            lay = item.layout()
            if w is not None:
                w.deleteLater()
            elif lay is not None:
                while lay.count():
                    child = lay.takeAt(0)
                    sub = child.widget() if child is not None else None
                    if sub is not None:
                        sub.deleteLater()
        for app, action in sorted(self.overrides.items()):
            row = QHBoxLayout()
            label = QLabel(f"{app}   →   {ca.describe(action)}")
            x = QPushButton("×")
            x.setFixedSize(32, 32)
            x.clicked.connect(lambda _=False, a=app: self.remove(a))
            row.addWidget(label, 1)
            row.addWidget(x)
            self.rows.addLayout(row)
