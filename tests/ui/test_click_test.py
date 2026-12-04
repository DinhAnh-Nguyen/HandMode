import os

import pytest

from handmode.ui import click_test as ct

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_round_targets_in_bounds_and_spread():
    r = ct.Round(1920, 1080, "pinch", seed=1)
    assert len(r.targets) == ct.TARGETS
    for x, y in r.targets:
        assert ct.MARGIN <= x <= 1920 - ct.MARGIN and ct.MARGIN <= y <= 1080 - ct.MARGIN
    assert len(set(r.targets)) == ct.TARGETS


def test_hits_misses_and_timing():
    r = ct.Round(1920, 1080, "tap", seed=2)
    r.start(now=0.0)
    x, y = r.target
    assert not r.click(x + ct.RADIUS + 5, y, now=0.2)  # miss
    assert r.click(x + ct.RADIUS - 1, y, now=0.5)  # edge hit
    t = 0.5
    while not r.done:
        t += 0.4
        assert r.click(*r.target, now=t)
    res = r.result(t=123.0)
    assert res["targets"] == ct.TARGETS and res["misses"] == 1
    assert res["mean_ms"] == pytest.approx((500 + 400 * (ct.TARGETS - 1)) / ct.TARGETS, abs=0.1)
    assert not r.click(0, 0)  # done: ignored


def test_summarize_weights_by_targets_and_keeps_method_order():
    results = [
        {"method": "tap", "targets": 10, "misses": 2, "mean_ms": 800.0},
        {"method": "pinch", "targets": 10, "misses": 0, "mean_ms": 600.0},
        {"method": "pinch", "targets": 5, "misses": 3, "mean_ms": 900.0},
        {"method": "pinch", "targets": 0, "misses": 4, "mean_ms": 0.0},  # empty round ignored
    ]
    stats = ct.summarize(results)
    assert [s.method for s in stats] == list(ct.METHODS)
    pinch, tap, both = stats
    assert pinch.rounds == 2 and pinch.mean_ms == pytest.approx(700.0)
    assert pinch.miss_rate == pytest.approx(3 / 15)
    assert tap.miss_rate == pytest.approx(0.2) and both.rounds == 0
    assert ct.verdict(stats) == "Pinch works best for you so far."
    assert "another" in ct.verdict(ct.summarize(results[:1]))


def test_results_are_capped():
    out = []
    for i in range(ct.MAX_ROUNDS_KEPT + 5):
        out = ct.add_result(out, {"method": "pinch", "targets": 1, "misses": 0, "mean_ms": i})
    assert len(out) == ct.MAX_ROUNDS_KEPT and out[-1]["mean_ms"] == ct.MAX_ROUNDS_KEPT + 4


def test_window_round_saves_result(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from handmode.core.config import Config
    from handmode.ui.click_test_window import ClickTestWindow

    QApplication.instance() or QApplication([])
    cfg = Config(tmp_path / "s.json")
    cfg.set("click_method", "both")
    w = ClickTestWindow(cfg)
    w.resize(1280, 800)
    w.start()
    assert w.round is not None and w.round.method == "both"
    w.round.click(*w.round.target)
    w.stop()
    saved = cfg.get("click_test_results")
    assert len(saved) == 1 and saved[0]["method"] == "both" and saved[0]["targets"] == 1
    w.grab()  # chart paints
    w.close()
