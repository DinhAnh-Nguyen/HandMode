"""The README.txt shipped in the release zip must not drift from the app."""

import importlib.util
import re
import sys
from pathlib import Path

README = Path("packaging/README.txt").read_text(encoding="utf-8")


def load_gestures():
    # loaded by path: gestures_data has no Qt imports, so no PySide6 needed
    spec = importlib.util.spec_from_file_location("gd", "handmode/ui/gestures_data.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gd"] = mod  # dataclasses look the module up while building
    spec.loader.exec_module(mod)
    return mod.GESTURES


def test_lists_every_available_gesture():
    missing = [g.name for g in load_gestures() if g.available and g.name not in README]
    assert missing == [], f"add to packaging/README.txt: {missing}"


def test_panic_hotkey_matches_default():
    from handmode.core.config import DEFAULTS

    assert DEFAULTS["panic_hotkey"].lower() == "ctrl+alt+g"
    assert "Ctrl+Alt+G" in README


def test_links_point_at_this_repo():
    links = re.findall(r"https://github\.com/\S+", README)
    assert links and all(
        link.startswith("https://github.com/DinhAnh-Nguyen/HandMode") for link in links
    )


def test_release_workflow_ships_it():
    assert "packaging/README.txt" in Path(".github/workflows/release.yml").read_text()


def test_no_em_dashes():
    assert "—" not in README


def test_exe_manifest_declares_per_monitor_dpi():
    import xml.etree.ElementTree as ET

    manifest = Path("packaging/handmode.manifest")
    root = ET.parse(manifest).getroot()
    awareness = [e.text for e in root.iter() if e.tag.endswith("dpiAwareness")]
    assert awareness == ["PerMonitorV2"]
    assert "handmode.manifest" in Path("packaging/handmode.spec").read_text()
