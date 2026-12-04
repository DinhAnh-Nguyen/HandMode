import pytest

from handmode.actions.keymap import KeymapError, is_valid, parse_combo


def test_modifiers_first():
    assert parse_combo("t+ctrl+shift") == [0x11, 0x10, ord("T")]


@pytest.mark.parametrize(
    "combo,codes",
    [
        ("ctrl+w", [0x11, ord("W")]),
        ("alt+f4", [0x12, 0x73]),
        ("win+left", [0x5B, 0x25]),
        ("right", [0x27]),
        ("ctrl+=", [0x11, 0xBB]),
        ("ctrl++", [0x11, 0xBB]),
        ("Ctrl + Shift + T", [0x11, 0x10, ord("T")]),
    ],
)
def test_parse(combo, codes):
    assert parse_combo(combo) == codes


def test_invalid():
    assert not is_valid("ctrl+nope")
    with pytest.raises(KeymapError):
        parse_combo("")
