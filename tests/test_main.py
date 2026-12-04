from handmode.__main__ import hand_frame_event
from handmode.core.contracts import HandFrame
from handmode.vision.synth import make_hand


def test_hand_frame_event_matches_contract_v4() -> None:
    e = hand_frame_event(HandFrame(t=1.5, hands=[make_hand((0.5, 0.5), "point")]))
    assert e.name == "hand.frame" and e.t == 1.5
    hand = e.data["hands"][0]
    assert hand["handedness"] == "Right" and len(hand["landmarks"]) == 21
    assert all(len(p) == 2 for p in hand["landmarks"])


def test_hand_frame_event_empty_when_no_hands() -> None:
    assert hand_frame_event(HandFrame(t=0.0, hands=[])).data == {"hands": []}
