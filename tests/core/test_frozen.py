import sys

from handmode.core import frozen


def test_from_source_has_no_bundle(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert not frozen.is_frozen()
    assert frozen.bundle_dir() is None
    assert frozen.bundled_model() is None


def test_frozen_finds_bundled_model(monkeypatch, tmp_path):
    model = tmp_path / "handmode" / "models" / "hand_landmarker.task"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"x")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert frozen.bundled_model() == model


def test_frozen_without_model_falls_back(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert frozen.bundled_model() is None


def test_autostart_runs_the_exe_when_frozen(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\HandMode\HandMode.exe")
    assert frozen.autostart_command() == r'"C:\Apps\HandMode\HandMode.exe"'


def test_autostart_uses_pythonw_from_source(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Py\python.exe")
    assert frozen.autostart_command() == r'"C:\Py\pythonw.exe" -m handmode'


def test_ensure_std_streams_replaces_missing_stdout(monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    frozen.ensure_std_streams()
    assert sys.stdout is not None
    print("no crash")
