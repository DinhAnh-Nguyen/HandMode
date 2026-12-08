"""Person lock (#55): the wake hand's body is locked, other bodies are ignored."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from handmode.core.contracts import Body, GestureEvent, Hand, HandFrame, Mode
from handmode.gestures.engine import GestureEngine
from handmode.vision.fake_tracker import FakeTracker
from handmode.vision.synth import make_hand
from tests.gestures.test_engine import Cfg, names

FIXTURES = Path(__file__).parent.parent / "fixtures"
DT = 1 / 30


def frame(i: int, hands: list[Hand], body_ids: tuple[int, ...] = (0, 1)) -> HandFrame:
    return HandFrame(t=i * DT, hands=hands, bodies=[Body(id=b) for b in body_ids])


def drive(frames: list[HandFrame], **cfg: object) -> tuple[GestureEngine, list[GestureEvent]]:
    out: list[GestureEvent] = []
    engine = GestureEngine(Cfg(**cfg), out.append)
    for f in frames:
        engine.process(f)
    return engine, out


def point(x: float, owner: int | None, side: str = "Right") -> Hand:
    return replace(make_hand((x, 0.5), "point", handedness=side), owner=owner)


def lock_events(events: list[GestureEvent]) -> list[dict]:
    return [e.data for e in events if e.name == "person.lock"]


def fixture_frames(name: str) -> list[HandFrame]:
    return [replace(f, t=i * DT) for i, f in enumerate(FakeTracker(FIXTURES / name))]


def test_wake_hand_claims_the_lock_and_announces_it() -> None:
    _, ev = drive([frame(i, [point(0.3, 0)]) for i in range(5)])
    assert lock_events(ev) == [{"locked": True, "body": 0}]


def test_foreign_hand_is_ignored_while_locked() -> None:
    frames = [frame(i, [point(0.3, 0)]) for i in range(5)]
    frames += [frame(5 + i, [point(0.3, 0), point(0.8 - i * 0.01, 1)]) for i in range(10)]
    engine, ev = drive(frames)
    assert engine.modes.mode is Mode.POINTER
    assert "hands.interference" not in names(ev)
    moves = [e.data["x"] for e in ev if e.name == "cursor.move"]
    assert max(moves) - min(moves) < 0.05  # cursor stayed on person 0's hand


def test_lock_releases_after_owner_missing_too_long() -> None:
    frames = [frame(i, [point(0.3, 0)]) for i in range(5)]
    frames += [frame(5 + i, [], body_ids=(1,)) for i in range(int(3.2 / DT))]
    _, ev = drive(frames)
    assert lock_events(ev)[-1] == {"locked": False, "body": None}


def test_lock_survives_short_absence() -> None:
    frames = [frame(i, [point(0.3, 0)]) for i in range(5)]
    frames += [frame(5 + i, [], body_ids=(1,)) for i in range(int(1.0 / DT))]
    frames += [frame(100 + i, [point(0.3, 0)]) for i in range(3)]
    _, ev = drive(frames)
    assert lock_events(ev) == [{"locked": True, "body": 0}]


def test_release_time_is_a_setting() -> None:
    frames = [frame(i, [point(0.3, 0)]) for i in range(5)]
    frames += [frame(5 + i, [], body_ids=(1,)) for i in range(int(1.2 / DT))]
    _, ev = drive(frames, lock_release_ms=1000)
    assert lock_events(ev)[-1]["locked"] is False


def test_someone_else_can_take_over_after_release() -> None:
    frames = [frame(i, [point(0.3, 0)]) for i in range(5)]
    frames += [frame(5 + i, [], body_ids=(1,)) for i in range(int(3.2 / DT))]
    base = 5 + int(3.2 / DT)
    frames += [frame(base + i, [point(0.8, 1)], body_ids=(1,)) for i in range(5)]
    _, ev = drive(frames)
    assert lock_events(ev)[-1] == {"locked": True, "body": 1}


def test_two_people_one_hand_each_never_zoom() -> None:
    _, ev = drive(fixture_frames("two_people.jsonl"))
    assert "zoom" not in names(ev)
    assert not any(e.name == "mode.changed" and e.data["new"] == "ZOOM" for e in ev)


def test_one_person_two_hands_is_not_interference() -> None:
    _, ev = drive(fixture_frames("one_person_two_hands.jsonl"))
    assert "hands.interference" not in names(ev)


def test_unowned_hand_while_locked_is_interference() -> None:
    frames = [frame(i, [point(0.3, 0)]) for i in range(5)]
    frames += [frame(5 + i, [point(0.3, 0), point(0.8, None)]) for i in range(15)]
    _, ev = drive(frames)
    intf = [e.data for e in ev if e.name == "hands.interference"]
    assert intf and intf[0]["active"] is True


def test_setting_off_keeps_old_behaviour() -> None:
    frames = [frame(i, [point(0.3, 0), point(0.8, 1)]) for i in range(15)]
    _, ev = drive(frames, person_lock_enabled=False)
    assert lock_events(ev) == []
    assert any(e.name == "hands.interference" for e in ev)  # same_side rule, as before


def test_no_bodies_keeps_old_behaviour() -> None:
    frames = [HandFrame(t=i * DT, hands=[point(0.3, 0), point(0.8, 1)]) for i in range(15)]
    _, ev = drive(frames)
    assert lock_events(ev) == []
    assert any(e.name == "hands.interference" for e in ev)


def test_panic_off_works_and_clears_lock() -> None:
    cfg = Cfg()
    out: list[GestureEvent] = []
    engine = GestureEngine(cfg, out.append)
    for i in range(5):
        engine.process(frame(i, [point(0.3, 0)]))
    cfg.values["enabled"] = False
    engine.process(frame(6, [point(0.3, 0)]))
    assert engine.modes.mode is Mode.OFF
    assert lock_events(out)[-1]["locked"] is False


def test_dropped_foreign_hand_publishes_person_ignored_rate_limited() -> None:
    frames = [frame(i, [point(0.3, 0)]) for i in range(5)]
    frames += [frame(5 + i, [point(0.3, 0), point(0.8, 1)]) for i in range(10)]
    _, ev = drive(frames)
    assert names(ev).count("person.ignored") == 1  # 10 frames (0.33 s): one event
    frames2 = frames + [frame(15 + i, [point(0.3, 0), point(0.8, 1)]) for i in range(60)]
    _, ev2 = drive(frames2)
    assert names(ev2).count("person.ignored") >= 2  # again after the rate-limit window


def test_no_person_ignored_without_foreign_hand() -> None:
    _, ev = drive([frame(i, [point(0.3, 0)]) for i in range(10)])
    assert "person.ignored" not in names(ev)


def body_frame(i: int, hand: Hand, face: tuple[float, float] = (0.5, 0.2)) -> HandFrame:
    body = Body(id=0, shoulder_left=(0.7, 0.4), shoulder_right=(0.3, 0.4), face=face)
    return HandFrame(t=i * DT, hands=[hand], bodies=[body])


def pointing_at(x: float, y: float) -> Hand:
    return replace(make_hand((x, y), "point"), owner=0)


def back_of_hand(hand: Hand) -> Hand:
    """Mirror the synthetic hand so its back faces the camera, like a hand touching
    the face (the synthetic hand shows its palm side)."""
    cx = hand.landmarks[0][0]
    return replace(hand, landmarks=[(2 * cx - x, y, z) for x, y, z in hand.landmarks])


def touching_face(x: float, y: float) -> Hand:
    return back_of_hand(pointing_at(x, y))


def test_nose_scratch_fires_nothing() -> None:
    # hand near the face (above the shoulder line): wake and cursor never happen
    engine, ev = drive([body_frame(i, touching_face(0.5, 0.25)) for i in range(40)])
    assert engine.modes.mode is Mode.IDLE
    assert not {"cursor.move", "person.lock"} & set(names(ev))


def test_hand_above_shoulders_but_off_face_still_works() -> None:
    # a low webcam puts the whole working area above the shoulders (real_punch)
    _, ev = drive([body_frame(i, pointing_at(0.9, 0.15)) for i in range(40)])
    assert "cursor.move" in names(ev)


def test_pointing_below_shoulders_still_works() -> None:
    engine, ev = drive([body_frame(i, pointing_at(0.5, 0.7)) for i in range(40)])
    assert engine.modes.mode is Mode.POINTER
    assert "cursor.move" in names(ev)


def test_face_zone_radius_is_a_setting() -> None:
    frames = [body_frame(i, touching_face(0.5, 0.7), face=(0.5, 0.6)) for i in range(40)]
    _, ev = drive(frames)
    assert "cursor.move" not in names(ev)
    _, ev = drive(frames, face_zone_radius=0.0)
    assert "cursor.move" in names(ev)


def test_face_zone_hand_still_drives_the_cursor_but_cannot_click() -> None:
    # awake and pointing below the shoulders, then the hand moves up to the face
    frames = [body_frame(i, pointing_at(0.5, 0.7)) for i in range(20)]
    pinch = back_of_hand(replace(make_hand((0.5, 0.25), "point", pinch=1.0), owner=0))
    frames += [body_frame(20 + i, pinch) for i in range(20)]
    _, ev = drive(frames)
    late = [e for e in ev if e.t >= 20 * DT]
    assert any(e.name == "cursor.move" for e in late)
    assert not {"click.down", "click.up"} & set(names(late))


def pinch_in_front_of_face() -> list[HandFrame]:
    # awake below the shoulders, then point and pinch with the hand over the face
    # (clicking a button at the top of the screen), palm side toward the camera
    open_ = pointing_at(0.5, 0.25)
    pinched = replace(make_hand((0.5, 0.25), "point", pinch=1.0), owner=0)
    hands = [pointing_at(0.5, 0.7)] * 20 + [open_] * 10 + [pinched] * 10 + [open_] * 10
    return [body_frame(i, h) for i, h in enumerate(hands)]


def test_pinch_in_front_of_face_with_palm_showing_clicks() -> None:
    _, ev = drive(pinch_in_front_of_face())
    assert "click.down" in names(ev)


def test_face_zone_back_facing_is_a_setting() -> None:
    _, ev = drive(pinch_in_front_of_face(), face_zone_back_facing=-1.0)
    assert "click.down" not in names(ev)


def test_unowned_hand_can_wake_without_claiming_a_lock() -> None:
    hand = replace(make_hand((0.3, 0.5), "point"), owner=None)
    engine, ev = drive([frame(i, [hand]) for i in range(8)])
    assert engine.modes.mode is Mode.POINTER
    assert lock_events(ev) == []


def test_unowned_hand_is_not_dropped_while_unlocked() -> None:
    owned = replace(make_hand((0.3, 0.5), "point"), owner=0, score=0.5)
    stray = replace(make_hand((0.8, 0.5), "point", handedness="Left"), owner=None, score=0.9)
    engine, _ = drive([frame(i, [owned, stray]) for i in range(3)])
    assert len(engine._hands) == 2


def test_person_ignored_interval_is_a_setting() -> None:
    frames = [frame(i, [point(0.3, 0)]) for i in range(5)]
    frames += [frame(5 + i, [point(0.3, 0), point(0.8, 1)]) for i in range(70)]
    _, ev = drive(frames, person_ignored_interval_s=0.1)
    assert names(ev).count("person.ignored") > 3
