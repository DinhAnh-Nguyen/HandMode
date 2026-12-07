from __future__ import annotations

import logging
from pathlib import Path

import pytest

from handmode.core.config import DEFAULTS
from handmode.core.contracts import GestureEvent, Hand, HandFrame, Mode
from handmode.gestures.engine import GestureEngine
from handmode.vision.fake_tracker import FakeTracker
from handmode.vision.features import FeatureExtractor
from handmode.vision.synth import hand_landmarks, make_hand

FIXTURES = Path(__file__).parent.parent / "fixtures"


class Cfg:
    def __init__(self, **overrides: object) -> None:
        base = {**DEFAULTS, "punch_close_enabled": True, "show_hand": False}
        self.values = {**base, **overrides}

    def get(self, key: str, default: object = None) -> object:
        return self.values.get(key, default)


def run(frames: list[HandFrame], **cfg: object) -> tuple[GestureEngine, list[GestureEvent]]:
    out: list[GestureEvent] = []
    engine = GestureEngine(Cfg(**cfg), out.append)
    for f in frames:
        engine.process(f)
    return engine, out


def names(events: list[GestureEvent]) -> list[str]:
    return [e.name for e in events]


def frames_of(hands_per_frame: list[list[Hand]], dt: float = 1 / 30) -> list[HandFrame]:
    return [HandFrame(t=i * dt, hands=h) for i, h in enumerate(hands_per_frame)]


def test_synthetic_poses_classify() -> None:
    fx = FeatureExtractor()
    assert fx(make_hand((0.5, 0.5), "fist"), 0.0).is_fist
    assert fx(make_hand((0.5, 0.5), "open"), 0.1).is_open_palm
    point = fx(make_hand((0.5, 0.5), "point"), 0.2)
    assert point.fingers_up[1] and not point.is_fist and not point.is_open_palm


def test_pointing_moves_cursor_without_delay() -> None:
    frames = frames_of([[make_hand((0.3 + i * 0.01, 0.5), "point")] for i in range(5)])
    engine, events = run(frames)
    assert engine.modes.mode is Mode.POINTER
    assert names(events)[:2] == ["mode.changed", "cursor.move"]  # first frame already moves


def _pinching_hand_frames() -> list[HandFrame]:
    """Pointing hand whose index tip dips toward the thumb while pinching (knuckle fixed)."""
    hands: list[list[Hand]] = []
    for i in range(20):
        hand = make_hand((0.5, 0.5), "point")
        lm = list(hand.landmarks)
        if i >= 10:  # pinch: the tip moves 0.04 down and left, the knuckle (5) stays
            x, y, z = lm[8]
            lm[8] = (x - 0.04, y + 0.04, z)
        hands.append([Hand(landmarks=lm, handedness=hand.handedness, score=hand.score)])
    return frames_of(hands)


def _cursor_xs(events: list[GestureEvent]) -> list[float]:
    return [e.data["x"] for e in events if e.name == "cursor.move"]


def test_knuckle_anchor_cursor_ignores_pinch_motion() -> None:
    _, events = run(_pinching_hand_frames(), click_method="tap")
    xs = _cursor_xs(events)
    assert xs and max(xs) - min(xs) < 0.002


def test_tip_anchor_cursor_follows_the_tip() -> None:
    _, events = run(_pinching_hand_frames(), click_method="tap", cursor_anchor="tip")
    xs = _cursor_xs(events)
    assert max(xs) - min(xs) > 0.02


def test_pinch_clicks_with_frozen_cursor() -> None:
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(10)]
    hands += [[make_hand((0.5, 0.5), "point", pinch=1.0)] for _ in range(3)]
    hands += [[make_hand((0.5, 0.5), "point")] for _ in range(3)]
    _, events = run(frames_of(hands))
    n = names(events)
    assert n.count("click.down") == 1 and n.count("click.up") == 1
    assert n.index("click.down") < n.index("click.up")


def _pinch_frames() -> list[HandFrame]:
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(10)]
    hands += [[make_hand((0.5, 0.5), "point", pinch=1.0)] for _ in range(3)]
    hands += [[make_hand((0.5, 0.5), "point")] for _ in range(3)]
    return frames_of(hands)


def test_debug_log_writes_a_line_per_fired_gesture_when_enabled(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="handmode.gesture_debug"):
        run(_pinch_frames(), gesture_debug_log=True)
    lines = [r.getMessage() for r in caplog.records if r.name == "handmode.gesture_debug"]
    assert any(line.startswith("click.down") and "pinch=" in line for line in lines)
    assert not any(line.startswith(("cursor.move", "hand.frame")) for line in lines)


def test_debug_log_is_silent_when_disabled(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="handmode.gesture_debug"):
        run(_pinch_frames())
    assert not [r for r in caplog.records if r.name == "handmode.gesture_debug"]


def test_losing_hand_mid_pinch_releases_button() -> None:
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(5)]
    hands += [[make_hand((0.5, 0.5), "point", pinch=1.0)] for _ in range(2)]
    hands += [[] for _ in range(2)]  # a 2-frame dropout must NOT cut the click
    _, events = run(frames_of(hands))
    assert names(events).count("click.up") == 0
    hands += [[] for _ in range(12)]  # gone for 400 ms: released
    _, events = run(frames_of(hands))
    assert names(events).count("click.up") == 1


def test_pinch_fixture_from_bootstrap() -> None:
    _, events = run(list(FakeTracker(FIXTURES / "pinch_basic.jsonl")))
    assert "click.down" in names(events) and "click.up" in names(events)


def test_two_open_hands_apart_zoom_in() -> None:
    hands = [
        [
            make_hand((0.5 + 0.1 + i * 0.02, 0.5), "open", handedness="Right"),
            make_hand((0.5 - 0.1 - i * 0.02, 0.5), "open", handedness="Left"),
        ]
        for i in range(10)
    ]
    engine, events = run(frames_of(hands))
    assert engine.modes.mode is Mode.ZOOM
    deltas = [e.data["delta"] for e in events if e.name == "zoom"]
    assert deltas and all(d > 0 for d in deltas)


def _punch_frames(start: int = 0) -> list[list[Hand]]:
    # fist growing 40% in ~100 ms = punch toward the camera
    return [
        [make_hand((0.5, 0.5), "fist", scale=0.12 * (1 + 0.13 * i))]
        for i in range(start, start + 4)
    ]


def test_punch_closes_tab_after_cancel_window() -> None:
    hands = [[make_hand((0.5, 0.5), "fist")] for _ in range(5)] + _punch_frames()
    hands += [[make_hand((0.5, 0.5), "fist", scale=0.17)] for _ in range(15)]
    _, events = run(frames_of(hands))
    confirm = [e for e in events if e.name == "close.confirm"]
    assert names(events).count("close.pending") == 1
    assert len(confirm) == 1 and confirm[0].data["target"] == "tab"


def test_punch_closes_window_when_set() -> None:
    hands = [[make_hand((0.5, 0.5), "fist")] for _ in range(5)] + _punch_frames()
    hands += [[make_hand((0.5, 0.5), "fist", scale=0.17)] for _ in range(15)]
    _, events = run(frames_of(hands), punch_target="window")
    confirm = [e for e in events if e.name == "close.confirm"]
    assert len(confirm) == 1 and confirm[0].data["target"] == "window"


def test_open_palm_cancels_punch() -> None:
    hands = [[make_hand((0.5, 0.5), "fist")] for _ in range(5)] + _punch_frames()
    hands += [[make_hand((0.5, 0.5), "open")] for _ in range(15)]
    _, events = run(frames_of(hands))
    assert "close.cancel" in names(events) and "close.confirm" not in names(events)


def test_turning_off_cancels_pending_close() -> None:
    out: list[GestureEvent] = []
    cfg = Cfg()
    engine = GestureEngine(cfg, out.append)
    hands = [[make_hand((0.5, 0.5), "fist")] for _ in range(5)] + _punch_frames()
    frames = frames_of(hands)
    for f in frames:
        engine.process(f)
    assert "close.pending" in names(out)
    cfg.values["enabled"] = False  # panic hotkey
    t = frames[-1].t
    for i in range(1, 15):
        engine.process(HandFrame(t=t + i / 30, hands=hands[-1]))
    assert "close.cancel" in names(out) and "close.confirm" not in names(out)


def test_punch_disabled_by_config() -> None:
    hands = [[make_hand((0.5, 0.5), "fist")] for _ in range(5)] + _punch_frames()
    _, events = run(frames_of(hands), punch_close_enabled=False)
    assert "close.pending" not in names(events)


def test_rock_on_toggles_keyboard_once() -> None:
    rock = Hand(hand_landmarks((0.5, 0.5), 0.12, (False, True, False, False, True)), "Right", 0.95)
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(3)] + [[rock] for _ in range(20)]
    _, events = run(frames_of(hands))
    assert names(events).count("keyboard.toggle") == 1


def test_disabled_means_off_and_no_events() -> None:
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(5)]
    engine, events = run(frames_of(hands), enabled=False)
    assert engine.modes.mode is Mode.OFF and events == []


def _tap_hands() -> list[list[Hand]]:
    still = [[make_hand((0.5, 0.5), "point", scale=0.12)] for _ in range(8)]
    push = [[make_hand((0.5, 0.5), "point", scale=s)] for s in (0.125, 0.135, 0.145)]
    back = [[make_hand((0.5, 0.5), "point", scale=s)] for s in (0.13, 0.12, 0.12, 0.12)]
    return still + push + back


def test_tap_clicks_like_a_touchscreen() -> None:
    _, events = run(frames_of(_tap_hands()), click_method="tap")
    downs = [e for e in events if e.name == "click.down"]
    assert len(downs) == 1 and downs[0].data["method"] == "tap"
    assert names(events).count("click.up") == 1
    assert names(events).index("click.down") < names(events).index("click.up")


def test_tap_ignored_when_method_is_pinch() -> None:
    _, events = run(frames_of(_tap_hands()), click_method="pinch")
    assert "click.down" not in names(events)


def test_both_methods_accept_pinch_and_tap() -> None:
    pinch = [[make_hand((0.5, 0.5), "point", pinch=1.0)] for _ in range(3)]
    release = [[make_hand((0.5, 0.5), "point")] for _ in range(10)]
    _, events = run(frames_of(_tap_hands() + release + pinch + release), click_method="both")
    methods = [e.data["method"] for e in events if e.name == "click.down"]
    assert methods == ["tap", "pinch"]


def test_tap_fixture_from_bootstrap() -> None:
    _, events = run(list(FakeTracker(FIXTURES / "tap_basic.jsonl")), click_method="tap")
    assert "click.down" in names(events) and "click.up" in names(events)


# --- live-stability regressions (bugs seen in the first live run) -----------------


def _bent_pinch(center=(0.5, 0.5)) -> Hand:
    """A real pinch: index bent toward the thumb, other fingers curled."""
    pts = hand_landmarks(center, 0.12, (False, True, False, False, False))
    s, (cx, cy) = 0.12, center
    mcp = (0.30, -1.0)  # index knuckle in palm units (see vision/synth.py)
    bent = [(0.12, -0.35), (0.20, -0.55), (0.22, -0.62)]  # pip, dip, tip curl forward
    for i, (dx, dy) in zip((6, 7, 8), bent, strict=True):
        pts[i] = (cx + (mcp[0] + dx) * s, cy + (mcp[1] + dy) * s, 0.0)
    tip = pts[8]
    pts[4] = (tip[0] + 0.004, tip[1] + 0.004, 0.0)
    return Hand(pts, "Right", 0.95)


def test_real_pinch_with_bent_index_is_a_click_not_a_fist() -> None:
    fx = FeatureExtractor()
    assert not fx(_bent_pinch(), 0.0).is_fist
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(8)]
    hands += [[_bent_pinch()] for _ in range(6)]
    hands += [[make_hand((0.5, 0.5), "point")] for _ in range(4)]
    engine, events = run(frames_of(hands))
    n = names(events)
    assert "scroll" not in n and engine.modes.mode is Mode.POINTER
    assert n.count("click.down") == 1 and n.count("click.up") == 1


def test_one_bad_frame_does_not_flip_mode() -> None:
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(5)]
    hands += [[_thumb_hand("up")]]  # single misread frame
    hands += [[make_hand((0.5, 0.5), "point")] for _ in range(5)]
    _, events = run(frames_of(hands))
    modes = [e.data["new"] for e in events if e.name == "mode.changed"]
    assert modes == ["POINTER"]
    assert "scroll" not in names(events)


def test_single_hand_works_whatever_mediapipe_calls_it() -> None:
    hands = [[make_hand((0.3 + i * 0.01, 0.5), "point", handedness="Left")] for i in range(5)]
    engine, events = run(frames_of(hands))
    assert engine.modes.mode is Mode.POINTER and "cursor.move" in names(events)


def test_phantom_second_hand_on_top_does_not_zoom() -> None:
    hands = [
        [make_hand((0.5, 0.5), "open"), make_hand((0.52, 0.5), "open", handedness="Left")]
        for _ in range(15)
    ]
    engine, _ = run(frames_of(hands))
    assert engine.modes.mode is not Mode.ZOOM


def test_brief_rock_on_flash_does_not_toggle_keyboard() -> None:
    rock = Hand(hand_landmarks((0.5, 0.5), 0.12, (False, True, False, False, True)), "Right", 0.95)
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(3)] + [[rock] for _ in range(4)]
    hands += [[make_hand((0.5, 0.5), "point")] for _ in range(5)]
    _, events = run(frames_of(hands))
    assert "keyboard.toggle" not in names(events)


def _side_thumb(direction: int, x: float = 0.5) -> Hand:
    """Thumb out horizontally (direction +1 right / -1 left), other fingers curled."""
    base = make_hand((x, 0.5), "thumb")
    lm = list(base.landmarks)
    mcp = lm[2]
    lm[3] = (mcp[0] + 0.04, mcp[1], 0.0)
    lm[4] = (mcp[0] + 0.08, mcp[1], 0.0)
    if direction < 0:  # a real hand rotates as a whole: mirror it around the wrist
        lm = [(2 * lm[0][0] - p[0], p[1], p[2]) for p in lm]
    return Hand(lm, "Right", 0.95)


def test_thumb_right_scrubs_right_at_once_and_ramps() -> None:
    hands = [[_side_thumb(+1)] for _ in range(90)]  # 3 s at 30 fps
    engine, events = run(frames_of(hands))
    assert engine.modes.mode is Mode.SCRUB
    scrubs = [e for e in events if e.name == "scrub"]
    assert scrubs[0].t <= 0.2  # first step right after the 150 ms mode debounce
    assert all(e.data["direction"] == 1 for e in scrubs)
    assert scrubs[-1].data["rate_hz"] > scrubs[0].data["rate_hz"]
    # 2 to 10 Hz ramp over 2 s, then 10 Hz: roughly 12 + 10 steps in 3 s
    assert 15 <= len(scrubs) <= 30


def test_thumb_left_scrubs_left() -> None:
    _, events = run(frames_of([[_side_thumb(-1)] for _ in range(10)]))
    dirs = {e.data["direction"] for e in events if e.name == "scrub"}
    assert dirs == {-1}


def test_thumbs_up_does_not_scrub() -> None:
    _, events = run(frames_of([[make_hand((0.5, 0.5), "thumb")] for _ in range(10)]))
    assert "scrub" not in names(events)


def test_fast_open_palm_swipe_snaps_once() -> None:
    hands = [[make_hand((0.2 + i * 0.12, 0.5), "open")] for i in range(6)]
    hands += [[make_hand((0.9, 0.5), "open")] for _ in range(5)]
    _, events = run(frames_of(hands))
    snaps = [e.data["direction"] for e in events if e.name == "snap"]
    assert snaps == ["right"]


def test_slow_open_palm_does_not_snap() -> None:
    hands = [[make_hand((0.3 + i * 0.005, 0.5), "open")] for i in range(20)]
    _, events = run(frames_of(hands))
    assert "snap" not in names(events)


def _pull_back_frames() -> list[list[Hand]]:
    return [[make_hand((0.5, 0.5), "fist", scale=0.16 * (1 - 0.1 * i))] for i in range(4)]


def test_fist_pulled_back_after_close_undoes_it() -> None:
    hands = [[make_hand((0.5, 0.5), "fist")] for _ in range(5)] + _punch_frames()
    hands += [[make_hand((0.5, 0.5), "fist", scale=0.16)] for _ in range(60)]  # wait 2 s
    hands += _pull_back_frames()
    _, events = run(frames_of(hands))
    n = names(events)
    assert n.count("close.undo") == 1 and n.index("close.confirm") < n.index("close.undo")


def test_pull_back_without_recent_close_does_nothing() -> None:
    hands = [[make_hand((0.5, 0.5), "fist", scale=0.16)] for _ in range(5)] + _pull_back_frames()
    _, events = run(frames_of(hands))
    assert "close.undo" not in names(events)


def test_one_frame_glitch_does_not_snap() -> None:
    hands = [[make_hand((0.3, 0.5), "open")] for _ in range(5)]
    hands += [[make_hand((0.7, 0.5), "open")]]  # tracker jumps for one frame
    hands += [[make_hand((0.3, 0.5), "open")] for _ in range(5)]
    _, events = run(frames_of(hands))
    assert "snap" not in names(events)


def test_pull_back_right_after_punch_is_not_undo() -> None:
    hands = [[make_hand((0.5, 0.5), "fist")] for _ in range(5)] + _punch_frames()
    hands += [[make_hand((0.5, 0.5), "fist", scale=0.17)] for _ in range(12)]
    hands += _pull_back_frames()
    _, events = run(frames_of(hands))
    assert "close.confirm" in names(events) and "close.undo" not in names(events)


def _thumb_hand(direction: str, center=(0.5, 0.5)) -> Hand:
    """Four fingers folded, thumb sticking straight up or down (palm units)."""
    pts = hand_landmarks(center, 0.12, (False, False, False, False, False))
    s, (cx, cy) = 0.12, center
    if direction == "up":
        thumb = [(0.35, -0.25), (0.55, -0.5), (0.72, -0.9), (0.85, -1.3)]
    else:
        thumb = [(0.35, -0.25), (0.55, -0.4), (0.72, -0.05), (0.85, 0.3)]
    for i, (dx, dy) in zip((1, 2, 3, 4), thumb, strict=True):
        pts[i] = (cx + dx * s, cy + dy * s, 0.0)
    return Hand(pts, "Right", 0.95)


def _scrolls(events: list[GestureEvent]) -> list[GestureEvent]:
    return [e for e in events if e.name == "scroll"]


def test_thumbs_up_scrolls_up_and_speeds_up() -> None:
    from handmode.gestures.thumbs import thumb_pose

    assert thumb_pose(_thumb_hand("up")) == "up"
    engine, events = run(frames_of([[_thumb_hand("up")] for _ in range(75)]))  # 2.5 s
    assert engine.modes.mode is Mode.SCROLL
    sc = _scrolls(events)
    assert sc and all(e.data["dy"] > 0 for e in sc)
    assert sc[0].t <= 0.2 and sc[0].data["dy"] == 120  # one notch right away
    first_s = sum(e.data["dy"] for e in sc if e.t < sc[0].t + 0.6)
    last_s = sum(e.data["dy"] for e in sc if e.t >= 2.5 - 0.6)
    assert last_s > first_s * 2  # ramps up while held


def test_thumbs_down_scrolls_down() -> None:
    _, events = run(frames_of([[_thumb_hand("down")] for _ in range(20)]))
    sc = _scrolls(events)
    assert sc and all(e.data["dy"] < 0 for e in sc)


def test_fist_no_longer_scrolls() -> None:
    hands = [[make_hand((0.5, 0.4 + i * 0.01), "fist")] for i in range(20)]
    _, events = run(frames_of(hands))
    assert not _scrolls(events)
    _, events = run(list(FakeTracker(FIXTURES / "fist_scroll.jsonl")))
    assert not _scrolls(events)


def test_pinch_is_never_a_thumb_pose() -> None:
    from handmode.gestures.thumbs import thumb_pose

    assert thumb_pose(_bent_pinch()) is None
    assert thumb_pose(make_hand((0.5, 0.5), "point", pinch=1.0)) is None


def test_cursor_steadies_while_closing_a_pinch() -> None:
    """Same hand movement: smaller cursor step when thumb and index are close."""

    def step(pinch: float) -> float:
        hands = [[make_hand((0.5, 0.5), "point", pinch=pinch)] for _ in range(10)]
        hands += [[make_hand((0.56, 0.5), "point", pinch=pinch)] for _ in range(1)]
        _, events = run(frames_of(hands), one_euro_min_cutoff=1000.0)  # no smoothing
        xs = [e.data["x"] for e in events if e.name == "cursor.move"]
        return xs[-1] - xs[-2]

    open_step, closing_step = step(0.0), step(0.75)  # 0.75 pinch: ratio about 0.5
    assert closing_step < open_step * 0.5


def _left(hand: Hand, dx: float = -0.3) -> Hand:
    """Same pose moved to the user's left side of the frame."""
    return Hand([(x + dx, y, z) for x, y, z in hand.landmarks], "Left", hand.score)


def test_two_hands_never_point_or_scroll() -> None:
    # Human rule (#24): two hands in view = zoom only. This replaces the earlier
    # "thumbs scroll with the other hand" behavior from #20.
    hands = [[make_hand((0.7, 0.5), "point"), _left(_thumb_hand("down"))] for _ in range(20)]
    engine, events = run(frames_of(hands))
    assert engine.modes.mode is Mode.IDLE
    assert not _scrolls(events) and "cursor.move" not in names(events)[2:]


def test_two_thumbs_up_scroll_fast() -> None:
    # the one exception to "two hands = zoom only": both thumbs the same way = 2x scroll
    hands = [
        [_thumb_hand("up", (0.75, 0.5)), _left(_thumb_hand("up", (0.3, 0.5)))] for _ in range(45)
    ]
    engine, events = run(frames_of(hands))
    assert engine.modes.mode is Mode.SCROLL
    assert _scrolls(events) and all(e.data["dy"] > 0 for e in _scrolls(events))


def test_thumbs_up_and_down_together_do_not_scroll() -> None:
    hands = [
        [_thumb_hand("up", (0.7, 0.5)), _left(_thumb_hand("down", (0.7, 0.5)))] for _ in range(20)
    ]
    _, events = run(frames_of(hands))
    assert not _scrolls(events)


def _peace(x: float) -> Hand:
    return Hand(hand_landmarks((x, 0.5), 0.12, (False, True, True, False, False)), "Right", 0.95)


def test_two_finger_swipe_right_switches_to_next_tab_once() -> None:
    hands = [[_peace(0.3)] for _ in range(5)]
    hands += [[_peace(0.3 + i * 0.12)] for i in range(1, 6)]
    hands += [[_peace(0.9)] for _ in range(5)]
    _, events = run(frames_of(hands))
    tabs = [e.data["direction"] for e in events if e.name == "tab.switch"]
    assert tabs == ["next"]


def test_two_finger_swipe_left_goes_to_previous_tab() -> None:
    hands = [[_peace(0.8)] for _ in range(5)]
    hands += [[_peace(0.8 - i * 0.12)] for i in range(1, 6)]
    _, events = run(frames_of(hands))
    assert [e.data["direction"] for e in events if e.name == "tab.switch"] == ["prev"]


def test_pointing_or_open_palm_swipe_never_switches_tabs() -> None:
    for pose in ("point", "open"):
        hands = [[make_hand((0.3 + i * 0.12, 0.5), pose)] for i in range(6)]
        _, events = run(frames_of(hands))
        assert "tab.switch" not in names(events), pose


def test_slow_two_finger_move_does_not_switch_tabs() -> None:
    hands = [[_peace(0.3 + i * 0.005)] for i in range(20)]
    _, events = run(frames_of(hands))
    assert "tab.switch" not in names(events)


def test_cursor_holds_still_during_two_finger_pose() -> None:
    hands = [[_peace(0.3 + i * 0.12)] for i in range(6)]
    _, events = run(frames_of(hands))
    assert "cursor.move" not in names(events)


def test_pinch_release_in_two_finger_pose_never_sticks_the_button() -> None:
    peace = (False, True, True, False, False)
    pinched = Hand(hand_landmarks((0.5, 0.5), 0.12, peace, pinch=1.0), "Right", 0.95)
    hands = [[_peace(0.5)] for _ in range(5)] + [[pinched] for _ in range(3)]
    hands += [[_peace(0.5)] for _ in range(5)]
    _, events = run(frames_of(hands))
    n = names(events)
    assert n.count("click.down") == 1 and n.count("click.up") == 1


def _interf(events: list[GestureEvent]) -> list[dict]:
    return [e.data for e in events if e.name == "hands.interference"]


def test_second_hand_mid_pinch_releases_click_and_stops_pointer() -> None:
    hands = [[make_hand((0.7, 0.5), "point")] for _ in range(5)]
    hands += [[make_hand((0.7, 0.5), "point", pinch=1.0)] for _ in range(3)]
    second = make_hand((0.2, 0.5), "point", handedness="Left")
    hands += [[make_hand((0.7 + i * 0.01, 0.5), "point", pinch=1.0), second] for i in range(15)]
    _, events = run(frames_of(hands))
    n = names(events)
    assert n.count("click.down") == 1 and n.count("click.up") == 1
    last_up = n.index("click.up")
    assert "cursor.move" not in n[last_up:]


def test_three_hands_block_everything_and_warn() -> None:
    a = make_hand((0.8, 0.5), "point")
    b = make_hand((0.5, 0.5), "point", handedness="Left")
    c = make_hand((0.2, 0.5), "open")
    hands = [[a] for _ in range(3)] + [[a, b, c] for _ in range(20)] + [[a] for _ in range(5)]
    engine, events = run(frames_of(hands))
    warn = _interf(events)
    assert warn[0] == {"active": True, "count": 3, "reason": "too_many"}
    assert warn[1]["active"] is False  # cleared when the extra hands leave
    start = names(events).index("hands.interference")
    end = len(events) - 1 - names(events)[::-1].index("hands.interference")
    assert "cursor.move" not in names(events)[start:end]


def test_two_same_side_hands_warn_after_300_ms() -> None:
    a = make_hand((0.8, 0.5), "point")
    b = make_hand((0.3, 0.5), "point")  # also "Right": two people
    hands = [[a, b] for _ in range(15)]
    _, events = run(frames_of(hands))
    warn = _interf(events)
    assert warn and warn[0]["reason"] == "same_side"
    assert events[names(events).index("hands.interference")].t >= 0.3


def test_one_mislabeled_frame_is_not_interference() -> None:
    a = make_hand((0.8, 0.5), "point")
    left = make_hand((0.3, 0.5), "open", handedness="Left")
    wrong = make_hand((0.3, 0.5), "open")  # same hand, label flipped for one frame
    hands = [[a, left] for _ in range(5)] + [[a, wrong]] + [[a, left] for _ in range(5)]
    _, events = run(frames_of(hands))
    assert not _interf(events)


def _long_pinch(moved: bool) -> list[HandFrame]:
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(10)]
    hands += [[make_hand((0.5, 0.5), "point", pinch=1.0)] for _ in range(24)]  # 0.8 s
    if moved:
        hands += [[make_hand((0.6, 0.5), "point", pinch=1.0)] for _ in range(6)]
    hands += [[make_hand((0.6 if moved else 0.5, 0.5), "point")] for _ in range(3)]
    return frames_of(hands)


def _moves_while_down(events: list[GestureEvent]) -> list[GestureEvent]:
    n = names(events)
    down, up = n.index("click.down"), n.index("click.up")
    return [e for e in events[down + 1 : up] if e.name == "cursor.move"]


def test_long_pinch_without_movement_stays_a_plain_click() -> None:
    _, events = run(_long_pinch(moved=False))
    assert names(events).count("click.down") == 1
    assert _moves_while_down(events) == []


def test_long_pinch_with_movement_becomes_a_drag() -> None:
    _, events = run(_long_pinch(moved=True))
    assert _moves_while_down(events)


def test_quick_pinch_with_movement_is_still_a_click() -> None:
    hands = [[make_hand((0.5, 0.5), "point")] for _ in range(10)]
    hands += [[make_hand((0.55 + 0.01 * i, 0.5), "point", pinch=1.0)] for i in range(6)]
    hands += [[make_hand((0.6, 0.5), "point")] for _ in range(3)]
    _, events = run(frames_of(hands))
    assert _moves_while_down(events) == []


def test_half_closed_pinch_hand_does_not_scroll() -> None:
    lm = list(_thumb_hand("up").landmarks)
    wx, wy, _ = lm[0]
    kx, ky, _ = lm[5]
    k = 1.1  # index tip only half closed: past the knuckle distance, not curled
    lm[8] = (wx + (kx - wx) * k, wy + (ky - wy) * k, 0.0)
    _, events = run(frames_of([[Hand(lm, "Right", 0.95)] for _ in range(40)]))
    assert not _scrolls(events)


def test_pose_shown_shorter_than_hold_time_fires_nothing() -> None:
    # two-finger swipe pose exists for only 3 frames (100 ms < gesture_hold_ms)
    hands = [[make_hand((0.3, 0.5), "point")] for _ in range(8)]
    hands += [[_peace(0.3 + i * 0.12)] for i in range(3)]
    hands += [[make_hand((0.7, 0.5), "point")] for _ in range(5)]
    _, events = run(frames_of(hands))
    assert "tab.switch" not in names(events)
