import logging
import sys
import threading

from handmode.core import logs


def test_setup_writes_file_and_logs_uncaught(tmp_path, monkeypatch):
    root = logging.getLogger()
    saved = (root.handlers[:], root.level, sys.excepthook, threading.excepthook)
    monkeypatch.delattr(root, "_handmode_configured", raising=False)
    try:
        path = logs.setup(tmp_path / "HandMode" / "handmode.log")
        logging.getLogger("handmode.test").warning("hello log")
        try:
            raise ValueError("boom")
        except ValueError:
            sys.excepthook(*sys.exc_info())
        for h in root.handlers:
            h.flush()
        text = path.read_text(encoding="utf-8")
        assert "starting" in text and "hello log" in text
        assert "ValueError: boom" in text
        assert logs.setup(path) == path  # idempotent
    finally:
        for h in root.handlers[:]:
            if h not in saved[0]:
                root.removeHandler(h)
                h.close()
        root.setLevel(saved[1])
        sys.excepthook, threading.excepthook = saved[2], saved[3]
        if hasattr(root, "_handmode_configured"):
            del root._handmode_configured


def test_log_path_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert logs.log_path() == tmp_path / "HandMode" / "handmode.log"
