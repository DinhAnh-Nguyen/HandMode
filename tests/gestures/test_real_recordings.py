"""Real-hand recordings from ticket #58 (docs/recording-checklist.md), replayed through
the engine with default settings. They pin the tuned thresholds to real movement."""

from collections import Counter
from pathlib import Path

from handmode.core.config import Config
from handmode.core.contracts import GestureEvent
from handmode.gestures.engine import GestureEngine
from handmode.vision.fake_tracker import read_frames

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def replay(name: str) -> list[GestureEvent]:
    events: list[GestureEvent] = []
    engine = GestureEngine(Config(), events.append)
    for frame in read_frames(FIXTURES / f"real_{name}.jsonl"):
        engine.process(frame)
    return events


def count(events: list[GestureEvent]) -> Counter[str]:
    return Counter(e.name for e in events)


def test_chin_rest_fires_nothing() -> None:
    c = count(replay("chin_rest"))
    assert c["click.down"] == 0 and c["close.pending"] == 0 and c["scroll"] == 0


def test_nose_scratch_fires_at_most_one_click() -> None:
    # the one left is a pinch-like shape on the way to the face, outside the zone
    c = count(replay("nose_scratch"))
    assert c["click.down"] <= 1 and c["close.pending"] == 0


def test_nose_scratch_with_unowned_hand_fires_nothing() -> None:
    # the hand hides the arm from pose, so it has no owner; still zoned
    c = count(replay("nose_scratch_unowned"))
    assert c["click.down"] == 0 and c["close.pending"] == 0


def test_pinch_in_front_of_face_clicks_every_time() -> None:
    # 8 pinches, palm side to the camera, clicking at the top of the screen
    assert count(replay("face_pinch"))["click.down"] == 8


def test_punch_closes_cancels_and_double_punches_without_clicking() -> None:
    ev = replay("punch")
    c = count(ev)
    assert c["close.pending"] >= 5
    assert c["close.cancel"] >= 1
    assert {"target": "window"} in [e.data for e in ev if e.name == "close.pending"]
    assert c["click.down"] == 0  # a fist is not a pinch


def test_peace_swipe_switches_tabs_both_ways() -> None:
    dirs = [e.data["direction"] for e in replay("peace_swipe") if e.name == "tab.switch"]
    assert dirs.count("prev") >= 2 and dirs.count("next") >= 1


def test_thumbs_scroll_with_either_hand() -> None:
    ev = replay("thumbs")
    ups = [e for e in ev if e.name == "scroll" and e.data["dy"] > 0]
    downs = [e for e in ev if e.name == "scroll" and e.data["dy"] < 0]
    t0 = ev[0].t
    assert ups and downs
    assert any(e.t - t0 > 7 for e in ups) and any(e.t - t0 > 7 for e in downs)  # right hand


def test_pinch_clicks() -> None:
    assert count(replay("pinch"))["click.down"] >= 5


def test_peace_swipe_flicked_at_face_height_switches_tabs() -> None:
    # live failure: peace sign held near the face, flicked from the wrist
    dirs = [e.data["direction"] for e in replay("peace_swipe_face") if e.name == "tab.switch"]
    assert dirs.count("prev") >= 2 and dirs.count("next") >= 2
