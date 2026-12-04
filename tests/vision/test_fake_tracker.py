import math
from pathlib import Path

import pytest

from handmode.vision.fake_tracker import FakeTracker, read_frames, write_frames
from handmode.vision.synth import frame, make_hand

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def pinch_ratio(hand):
    lm = hand.landmarks
    return _dist(lm[4], lm[8]) / _dist(lm[5], lm[17])


def test_roundtrip(tmp_path):
    frames = [frame(i / 30, make_hand((0.5, 0.6), "point")) for i in range(5)]
    path = tmp_path / "x.jsonl"
    write_frames(path, frames)
    back = read_frames(path)
    assert len(back) == 5
    assert len(back[0].hands[0].landmarks) == 21
    assert back[0].hands[0].handedness == "Right"


@pytest.mark.parametrize("name", ["point_move", "pinch_basic", "fist_scroll", "tap_basic"])
def test_fixtures_replay(name):
    frames = list(FakeTracker(FIXTURES / f"{name}.jsonl"))
    assert len(frames) > 30
    ts = [f.t for f in frames]
    assert ts == sorted(ts)
    assert all(len(f.hands) == 1 and len(f.hands[0].landmarks) == 21 for f in frames)


def test_synthetic_pinch_crosses_thresholds():
    open_ratio = pinch_ratio(make_hand((0.5, 0.6), "point", pinch=0.0))
    closed_ratio = pinch_ratio(make_hand((0.5, 0.6), "point", pinch=1.0))
    assert open_ratio > 0.40
    assert closed_ratio < 0.25


def test_rebase_time():
    frames = list(FakeTracker(FIXTURES / "point_move.jsonl", rebase_time=True))
    assert frames[0].t > 1.0
