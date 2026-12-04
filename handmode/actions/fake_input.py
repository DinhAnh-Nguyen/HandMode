"""FakeInput: an InputBackend that records calls instead of touching the OS."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FakeInput:
    calls: list[tuple[str, tuple[Any, ...]]] = field(default_factory=list)
    echo: bool = False

    def _log(self, name: str, *args: Any) -> None:
        self.calls.append((name, args))
        if self.echo:
            print(f"[fake-input] {name}{args}")

    def move_cursor(self, x_px: int, y_px: int) -> None:
        self._log("move_cursor", x_px, y_px)

    def mouse_down(self, button: str = "left") -> None:
        self._log("mouse_down", button)

    def mouse_up(self, button: str = "left") -> None:
        self._log("mouse_up", button)

    def scroll(self, dy: int, dx: int = 0) -> None:
        self._log("scroll", dy, dx)

    def keys(self, combo: str) -> None:
        self._log("keys", combo)

    def type_text(self, text: str) -> None:
        self._log("type_text", text)

    def names(self) -> list[str]:
        return [name for name, _ in self.calls]

    def clear(self) -> None:
        self.calls.clear()
