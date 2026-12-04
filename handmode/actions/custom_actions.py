"""Action types for custom gestures (Part 3, WS3).

The ``custom`` event carries the action as one string (contract: ``{gesture_id, action}``),
so every action type is a prefixed string:

- ``keys:ctrl+shift+t``   press a key combo (a bare ``ctrl+c`` also means keys)
- ``launch:notepad``      open an app, file, folder or URL (``os.startfile``)
- ``text:Hello there``    type the text, like a keyboard would
- ``macro:keys:ctrl+l; text:github.com; keys:enter``   steps run in order;
  a ``wait:300`` step pauses (ms, capped at ``MAX_WAIT_MS``)
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from handmode.actions.keymap import KeymapError, parse_combo
from handmode.core.contracts import InputBackend

KINDS = ("keys", "launch", "text", "macro")
LABELS = {"keys": "Key combo", "launch": "Open app", "text": "Type text", "macro": "Macro"}
MAX_WAIT_MS = 2000
MAX_STEPS = 20

Launcher = Callable[[str], None]


class ActionError(ValueError):
    pass


@dataclass(frozen=True)
class Action:
    kind: str  # keys | launch | text | wait (wait only inside a macro)
    value: str


def parse_step(text: str) -> Action:
    kind, sep, value = text.strip().partition(":")
    kind = kind.strip().lower()
    if not sep or kind not in ("keys", "launch", "text", "wait"):
        return Action("keys", text.strip())  # bare combo
    if kind != "text":
        value = value.strip()
    return Action(kind, value)


def parse_action(text: str) -> list[Action]:
    """The steps of an action string. One step unless it is a macro."""
    text = text.strip()
    if text.lower().startswith("macro:"):
        steps = [parse_step(s) for s in text[len("macro:") :].split(";") if s.strip()]
    else:
        steps = [parse_step(text)] if text else []
    if not steps:
        raise ActionError("empty action")
    if len(steps) > MAX_STEPS:
        raise ActionError(f"a macro can have at most {MAX_STEPS} steps")
    return steps


def validate(text: str) -> str | None:
    """None when the action is OK, else a short message for the user."""
    try:
        steps = parse_action(text)
    except ActionError as e:
        return str(e)
    for s in steps:
        if not s.value:
            return f"{s.kind}: nothing to do"
        if s.kind == "keys":
            try:
                parse_combo(s.value)
            except KeymapError as e:
                return str(e)
        if s.kind == "wait" and not s.value.isdigit():
            return "wait needs milliseconds, like wait:300"
    return None


def kind_of(text: str) -> str:
    t = text.strip().lower()
    if t.startswith("macro:"):
        return "macro"
    return parse_step(text).kind if t else "keys"


def value_of(text: str) -> str:
    """The part after the prefix (what the user types in the editor)."""
    if kind_of(text) == "macro":
        return text.strip()[len("macro:") :].strip()
    step = parse_step(text)
    return step.value


def make(kind: str, value: str) -> str:
    return f"{kind}:{value}" if kind in KINDS else value


def describe(text: str) -> str:
    """Short human text, e.g. 'Key combo: ctrl+c'."""
    kind = kind_of(text)
    return f"{LABELS.get(kind, kind)}: {value_of(text)}"


def default_launcher(target: str) -> None:
    os.startfile(target)  # type: ignore[attr-defined]  # Windows only


def type_text(backend: InputBackend, text: str) -> None:
    typer = getattr(backend, "type_text", None)
    if typer is not None:
        typer(text)
        return
    for ch in text:  # fallback for backends without unicode typing
        backend.keys("enter" if ch == "\n" else "space" if ch == " " else ch)


def run_steps(
    steps: list[Action],
    backend: InputBackend,
    launcher: Launcher = default_launcher,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    for s in steps:
        if s.kind == "keys":
            backend.keys(s.value)
        elif s.kind == "launch":
            launcher(s.value)
        elif s.kind == "text":
            type_text(backend, s.value)
        elif s.kind == "wait":
            sleep(min(int(s.value or 0), MAX_WAIT_MS) / 1000)


def run_action(
    text: str,
    backend: InputBackend,
    launcher: Launcher = default_launcher,
    background: bool = True,
) -> None:
    """Run an action string. Macros with a wait run on a worker thread so they never
    block the dispatcher (and with it the cursor)."""
    steps = parse_action(text)
    if background and any(s.kind == "wait" for s in steps):
        threading.Thread(target=run_steps, args=(steps, backend, launcher), daemon=True).start()
    else:
        run_steps(steps, backend, launcher)


def _app_key(name: str) -> str:
    from handmode.uia.foreground import normalize_app

    return normalize_app(name)


def uses_apps(gesture: dict) -> bool:
    return bool(gesture.get("apps") or gesture.get("app_actions"))


def resolve_action(gesture: dict | None, fallback: str, app: str | None) -> str | None:
    """Per-app profiles. Which action runs for this gesture in the app in front?

    - ``app_actions`` {"vlc.exe": "keys:space"}: a different action in that app
    - ``apps`` ["chrome.exe"]: only run in these apps (empty = every app)
    Returns None when the gesture should do nothing here.
    """
    if gesture is None:
        return fallback or None
    if not gesture.get("enabled", True):
        return None
    app = _app_key(app) if app else None
    overrides = {_app_key(k): v for k, v in (gesture.get("app_actions") or {}).items()}
    if app and overrides.get(app):
        return overrides[app]
    only = {_app_key(a) for a in gesture.get("apps") or []}
    if only and app not in only:
        return None
    return gesture.get("action") or fallback or None
