# ADR 0001: Ship HandMode as a zipped PyInstaller folder via GitHub Releases

Status: accepted (2026-12-06)

## Context
Reviewers and users should be able to try HandMode without installing Python.

## Decision
- PyInstaller **one-folder** build (`dist/HandMode/HandMode.exe`), zipped. Not one-file:
  faster start, fewer antivirus false positives. No UPX for the same reason.
- The MediaPipe hand model is **bundled**, so the app works offline. From source it is
  still downloaded to `~/.cache/handmode/` on first run.
- Built on GitHub Actions `windows-latest` when a `v*` tag is pushed; published as a
  GitHub Release. Builds run the lint and tests first and smoke-test the exe.
- **Unsigned** for now: Windows SmartScreen shows "unknown publisher".

## Consequences
- Two-way door: switching to one-file, an installer, or adding code signing later
  only touches `packaging/` and `release.yml`.
- Users must click through SmartScreen until the exe is signed.
