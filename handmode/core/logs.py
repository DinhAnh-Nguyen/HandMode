"""Log file for diagnosing problems on users' PCs.

The packaged app has no console, so without this every error vanished. Logs go to
``%APPDATA%/HandMode/handmode.log`` (rotated, at most ~3 MB), plus stderr when there
is a console. Uncaught exceptions on any thread are logged too.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from handmode import __version__

FORMAT = "%(asctime)s %(levelname)-7s %(threadName)s %(name)s: %(message)s"


def log_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "HandMode"


def log_path() -> Path:
    return log_dir() / "handmode.log"


def setup(path: Path | None = None, level: int = logging.INFO) -> Path:
    """Configure the root logger once. Returns the log file path."""
    path = path or log_path()
    root = logging.getLogger()
    if getattr(root, "_handmode_configured", False):
        return path
    root.setLevel(level)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            path, maxBytes=1_000_000, backupCount=2, encoding="utf-8"
        )
        file_handler.setFormatter(logging.Formatter(FORMAT))
        root.addHandler(file_handler)
    except OSError:
        pass  # read-only profile: keep running without a file
    if sys.stderr is not None and getattr(sys.stderr, "name", "") != os.devnull:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(logging.Formatter(FORMAT))
        root.addHandler(console)

    def log_uncaught(exc_type, exc, tb) -> None:  # noqa: ANN001
        logging.getLogger("handmode").critical("uncaught error", exc_info=(exc_type, exc, tb))

    sys.excepthook = log_uncaught
    threading.excepthook = lambda a: log_uncaught(a.exc_type, a.exc_value, a.exc_traceback)
    root._handmode_configured = True  # type: ignore[attr-defined]
    logging.getLogger("handmode").info(
        "HandMode %s starting (frozen=%s, python %s, %s)",
        __version__,
        bool(getattr(sys, "frozen", False)),
        sys.version.split()[0],
        sys.platform,
    )
    return path
