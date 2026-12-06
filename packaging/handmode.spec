# PyInstaller spec for the Windows app. Build from the repo root:
#   pyinstaller packaging/handmode.spec --noconfirm
# Output: dist/HandMode/HandMode.exe (one folder, no console window).
# Expects the hand model at packaging/models/hand_landmarker.task (CI downloads it).
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
MODEL = ROOT / "packaging" / "models" / "hand_landmarker.task"
if not MODEL.exists():
    raise SystemExit(f"missing {MODEL}: download it before building (see README)")

datas = [(str(MODEL), "handmode/models")]
datas += collect_data_files("mediapipe")
datas += collect_data_files("uiautomation")  # ships its own UIAutomation DLLs
binaries = collect_dynamic_libs("mediapipe")

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["pynput.keyboard._win32", "pynput.mouse._win32", "handmode.ui.app"],
    excludes=["tkinter", "matplotlib", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="HandMode",
    console=False,
    upx=False,  # UPX triggers antivirus false positives
    manifest=str(ROOT / "packaging" / "handmode.manifest"),  # per-monitor DPI v2
)
coll = COLLECT(exe, a.binaries, a.datas, name="HandMode", upx=False)
