import json

from ggglide.glide import AppConfig


def test_defaults():
    cfg = AppConfig.load(None)
    preset = cfg.preset(cfg.active_preset)
    assert preset.flick_threshold == 1000.0
    assert preset.friction == 3.0
    assert cfg.tick == 0.008
    assert cfg.device_filter == ""


def test_partial_override(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "device_filter": "Touchpad",
        "presets": {"custom1": {"friction": 5.5}},
    }))
    cfg = AppConfig.load(str(p))
    preset = cfg.preset(cfg.active_preset)
    assert preset.friction == 5.5
    assert cfg.device_filter == "Touchpad"
    assert preset.flick_threshold == 1000.0  # untouched default


def test_no_flat_config_model_remains():
    import ggglide.glide as g
    assert not hasattr(g, "Config")
    cfg = AppConfig.load(None)
    assert not hasattr(cfg, "friction")
