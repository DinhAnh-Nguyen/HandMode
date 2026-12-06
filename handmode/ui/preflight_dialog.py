"""Dialog for startup check problems (core/preflight.py): Try again / Quit."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox

from handmode.core.preflight import Problem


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
    return box, retry


def ask_retry(problem: Problem) -> bool:
    """Show the problem. True when the user picks "Try again"."""
    box, retry = build_box(problem)
    return retry is not None and box.exec() == retry
