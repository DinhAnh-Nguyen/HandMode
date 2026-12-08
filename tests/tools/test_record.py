from pathlib import Path

import pytest

from handmode.core.contracts import HandFrame
from handmode.vision.fake_tracker import read_frames, write_frames
from handmode.vision.synth import make_hand
from tools.record import PHASES, output_path, select_phases


def test_all_phases_in_order() -> None:
    assert [p.name for p in select_phases(None)] == [
        "point",
        "pinch",
        "fist_scroll",
        "zoom",
        "rock_on",
        "punch",
        "peace_swipe",
        "thumbs",
        "nose_scratch",
        "chin_rest",
        "face_pinch",
    ]


def test_select_subset_and_reject_unknown() -> None:
    assert [p.name for p in select_phases(["pinch", "zoom"])] == ["pinch", "zoom"]
    with pytest.raises(SystemExit):
        select_phases(["wave"])


def test_output_path_and_roundtrip(tmp_path: Path) -> None:
    path = output_path(tmp_path, PHASES[1])
    assert path.name == "real_pinch.jsonl"
    frames = [HandFrame(t=0.0, hands=[make_hand((0.5, 0.5), "point")]), HandFrame(0.03, [])]
    write_frames(path, frames)
    back = read_frames(path)
    assert len(back) == 2 and len(back[0].hands[0].landmarks) == 21 and back[1].hands == []
