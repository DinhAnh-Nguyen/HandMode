import numpy as np

from handmode.core.contracts import HandFrame
from handmode.vision.features import FeatureExtractor
from handmode.vision.synth import make_hand
from tools.debug_view import DebugView, feature_lines


def test_render_draws_hand_and_text_without_camera() -> None:
    img = np.zeros((480, 640, 3), np.uint8)
    frame = HandFrame(t=0.0, hands=[make_hand((0.5, 0.5), "point")])
    out = DebugView().render(img, frame, prompt="Point")
    assert out.shape == img.shape and out.any()
    assert not img.any()  # input frame is not modified


def test_feature_lines_show_label_pinch_and_fingers() -> None:
    hand = make_hand((0.5, 0.5), "fist")
    lines = feature_lines(hand, FeatureExtractor()(hand, 0.0))
    assert lines[0].startswith("Right score=")
    assert "pinch=" in lines[1] and "fingers(T I M R P)=00000 fist=True" in lines[2]
