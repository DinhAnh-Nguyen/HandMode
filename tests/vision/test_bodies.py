from pathlib import Path

from handmode.core.contracts import Body, Hand, HandFrame
from handmode.vision.bodies import assign_owners
from handmode.vision.fake_tracker import FakeTracker, read_frames, write_frames
from handmode.vision.synth import frame, make_hand

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_old_frames_load_without_bodies():
    for name in ("point_move", "pinch_basic", "fist_scroll", "tap_basic"):
        for f in FakeTracker(FIXTURES / f"{name}.jsonl"):
            assert f.bodies == []
            assert all(h.owner is None for h in f.hands)


def test_bodies_and_owners_roundtrip(tmp_path):
    body = Body(id=3, wrist_right=(0.4, 0.7), shoulder_left=(0.3, 0.5), face=(0.4, 0.3))
    hand = Hand(landmarks=make_hand((0.4, 0.7)).landmarks, handedness="Right", score=0.9, owner=3)
    path = tmp_path / "b.jsonl"
    write_frames(path, [HandFrame(t=0.0, hands=[hand], bodies=[body])])
    (back,) = read_frames(path)
    assert back.bodies == [body]
    assert back.hands[0].owner == 3


def test_rebase_keeps_bodies():
    f = next(iter(FakeTracker(FIXTURES / "two_people.jsonl", rebase_time=True)))
    assert len(f.bodies) == 2


def test_assign_owner_to_nearest_wrist():
    bodies = [
        Body(id=0, wrist_right=(0.25, 0.7)),
        Body(id=1, wrist_left=(0.75, 0.7), wrist_right=(0.65, 0.7)),
    ]
    left = make_hand((0.27, 0.68))
    right = make_hand((0.66, 0.7))
    owned = assign_owners([left, right], bodies, max_dist=0.2)
    assert [h.owner for h in owned] == [0, 1]


def test_assign_no_owner_when_too_far_or_no_bodies():
    far = make_hand((0.9, 0.1))
    assert assign_owners([far], [Body(id=0, wrist_right=(0.2, 0.8))], max_dist=0.2)[0].owner is None
    assert assign_owners([far], [], max_dist=0.2)[0].owner is None


def test_two_people_fixture_has_owned_hands():
    frames = list(FakeTracker(FIXTURES / "two_people.jsonl"))
    assert len(frames) > 30
    for f in frames:
        assert {b.id for b in f.bodies} == {0, 1}
        assert sorted(h.owner for h in f.hands) == [0, 1]


def test_one_person_two_hands_fixture():
    frames = list(FakeTracker(FIXTURES / "one_person_two_hands.jsonl"))
    for f in frames:
        assert len(f.bodies) == 1
        assert [h.owner for h in f.hands] == [0, 0]
        assert {h.handedness for h in f.hands} == {"Left", "Right"}


def test_synth_frame_accepts_bodies():
    f = frame(0.0, make_hand((0.5, 0.5)), bodies=[Body(id=0)])
    assert f.bodies[0].id == 0
