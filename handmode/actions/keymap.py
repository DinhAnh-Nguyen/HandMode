"""Parse key combos like "ctrl+shift+t" or "win+left" into Windows virtual-key codes."""

from __future__ import annotations

MODIFIERS: dict[str, int] = {
    "ctrl": 0x11,
    "control": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "win": 0x5B,
    "cmd": 0x5B,
}

NAMED: dict[str, int] = {
    "backspace": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "pageup": 0x21,
    "pagedown": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "insert": 0x2D,
    "delete": 0x2E,
    "del": 0x2E,
    "plus": 0xBB,
    "=": 0xBB,
    "minus": 0xBD,
    "-": 0xBD,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
    "volumeup": 0xAF,
    "volumedown": 0xAE,
    "volumemute": 0xAD,
    "playpause": 0xB3,
    "nexttrack": 0xB0,
    "prevtrack": 0xB1,
}

# Keys that need KEYEVENTF_EXTENDEDKEY when sent with SendInput.
EXTENDED: frozenset[int] = frozenset(
    {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5C}
)


class KeymapError(ValueError):
    pass


def key_code(name: str) -> int:
    key = name.strip().lower()
    if key in MODIFIERS:
        return MODIFIERS[key]
    if key in NAMED:
        return NAMED[key]
    if len(key) == 1 and (key.isalpha() or key.isdigit()):
        return ord(key.upper())
    if key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return 0x70 + int(key[1:]) - 1
    raise KeymapError(f"unknown key: {name!r}")


def parse_combo(combo: str) -> list[int]:
    """Return VK codes in press order (modifiers first). Release in reverse."""
    parts = [p for p in combo.replace(" ", "").split("+")]
    # allow a literal plus as the last key: "ctrl++"
    if combo.endswith("++"):
        parts = [p for p in parts if p] + ["plus"]
    parts = [p for p in parts if p]
    if not parts:
        raise KeymapError("empty combo")
    codes = [key_code(p) for p in parts]
    mods = [c for c in codes if c in MODIFIERS.values()]
    keys = [c for c in codes if c not in MODIFIERS.values()]
    return mods + keys


def is_valid(combo: str) -> bool:
    try:
        parse_combo(combo)
    except KeymapError:
        return False
    return True
