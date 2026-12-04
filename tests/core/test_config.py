import json

from handmode.core.config import DEFAULTS, Config


def test_defaults_include_v1_schema():
    for key in ["click_method", "pinch_down", "pinch_up", "tap_scale_jump", "camera_index"]:
        assert key in DEFAULTS


def test_load_merges_old_file_with_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"pinch_down": 0.2}), encoding="utf-8")
    cfg = Config().load(path)
    assert cfg.get("pinch_down") == 0.2
    assert cfg.get("pinch_up") == DEFAULTS["pinch_up"]


def test_set_notifies_and_save_roundtrips(tmp_path):
    cfg = Config(tmp_path / "sub" / "settings.json")
    seen = []
    cfg.on_change(lambda k, v: seen.append((k, v)))
    cfg.set("click_method", "tap")
    cfg.set("click_method", "tap")  # no change, no event
    cfg.save()
    assert seen == [("click_method", "tap")]
    assert Config().load(tmp_path / "sub" / "settings.json").get("click_method") == "tap"


def test_corrupt_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert Config().load(path).get("enabled") is True
