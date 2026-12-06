# Glossary

Shared domain terms for HandMode. Keep entries short; link ADRs for decisions.

- **Bus**: the thread-safe event queue (`core/bus.py`). Recognizers publish `GestureEvent`s; the dispatcher and UI subscribe.
- **Contract**: the frozen shared interface in `core/contracts.py` plus the event names in AGENTS.md section 5. Changed only by a `CONTRACT:` PR.
- **Dispatcher**: turns bus events into OS input through an `InputBackend` (real or fake).
- **Fixture**: a recorded `.jsonl` of `HandFrame`s in `tests/fixtures/`, replayed by `FakeTracker` so tests need no camera.
- **Frozen / packaged app**: HandMode running from the PyInstaller build (`HandMode.exe`), not from source. See ADR 0001.
- **HandFrame**: one camera frame's tracked hands (21 landmarks each), already mirrored.
- **Interference**: more than two hands, or two same-side hands, in view: nothing registers.
- **Mode**: the ModeMachine state (OFF, IDLE, POINTER, SCROLL, SCRUB, ZOOM) that decides which recognizers run.
- **Panic hotkey**: `Ctrl+Alt+G`, always turns gesture mode off. Must never break.
- **Recognizer**: a small class that watches frames and publishes one kind of gesture event. Never touches the OS.
- **Release**: a GitHub Release built from a `v*` tag; the tag must equal `handmode.__version__`.
- **Update check**: one silent request per launch to the latest Release; shows a sidebar download link if newer. Never downloads.
