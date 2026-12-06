"""Dialog for startup check problems (core/preflight.py): Try again / Quit."""

from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox, QPushButton

from handmode.core.logs import log_path
from handmode.core.preflight import Problem


def open_log() -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_path())))


def build_box(problem: Problem) -> tuple[QMessageBox, QMessageBox.StandardButton | None]:
    """The message box for a problem, and the button that means "Try again" (if any)."""
    box = QMessageBox()
    box.setWindowTitle("HandMode")
    box.setIcon(QMessageBox.Icon.Warning)
    box.setText(problem.title)
    box.setInformativeText(problem.detail)
    retry = None
    if problem.retryable:
        retry = QMessageBox.StandardButton.Retry
        box.setStandardButtons(retry | QMessageBox.StandardButton.Close)
        box.button(retry).setText("Try again")
        box.button(QMessageBox.StandardButton.Close).setText("Quit")
        box.setDefaultButton(retry)
    else:
        box.setStandardButtons(QMessageBox.StandardButton.Close)
        box.button(QMessageBox.StandardButton.Close).setText("Quit")
    if problem.show_log:
        box.setDetailedText(f"Log file: {log_path()}")
        log_btn = QPushButton("Open log")
        box.addButton(log_btn, QMessageBox.ButtonRole.ActionRole)
        log_btn.clicked.connect(open_log)  # opens the log; the app then quits
    return box, retry


def ask_retry(problem: Problem) -> bool:
    """Show the problem. True when the user picks "Try again"."""
    box, retry = build_box(problem)
    return retry is not None and box.exec() == retry
