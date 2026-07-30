import json

import pytest

from ggglide.glide import Config


def test_defaults():
    cfg = Config.load(None)
    assert cfg.flick_threshold == 1000.0
    assert cfg.friction == 3.0
    assert cfg.tick == 0.008
    assert cfg.device_filter == ""


def test_partial_override(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"friction": 5.5, "device_filter": "Touchpad"}))
    cfg = Config.load(str(p))
    assert cfg.friction == 5.5
    assert cfg.device_filter == "Touchpad"
    assert cfg.flick_threshold == 1000.0  # untouched default


def test_unknown_key_rejected(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"frictoin": 5.5}))
    with pytest.raises(ValueError, match="frictoin"):
        Config.load(str(p))
