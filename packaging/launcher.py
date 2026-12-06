"""Entry point for the packaged HandMode.exe (PyInstaller needs a script, not -m)."""

from handmode.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
