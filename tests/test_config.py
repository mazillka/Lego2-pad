import json
from pathlib import Path

from ggglide.glide import AppConfig, DEFAULT_PRESET, PRESET_IDS

EXAMPLE_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.example.json"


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


def test_preset_ids_are_fixed_and_ordered():
    assert tuple(PRESET_IDS) == ("default", "custom1", "custom2", "custom3")


def test_default_preset_is_immutable_module_constant(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2,
        "active_preset": "custom1",
        "presets": {"default": {"friction": 99.0}},
    }))
    cfg = AppConfig.load(str(p))
    assert cfg.preset("default") == DEFAULT_PRESET
    assert cfg.preset("default").friction == 3.0  # on-disk value has no effect


def test_load_with_no_presets_key_uses_positional_default_labels():
    cfg = AppConfig.load(None)
    assert cfg.preset("custom1").label == "Custom 1"
    assert cfg.preset("custom2").label == "Custom 2"
    assert cfg.preset("custom3").label == "Custom 3"
    assert cfg.preset("custom1").friction == DEFAULT_PRESET.friction


def test_omitted_custom_slot_materialised_from_default_preset(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2,
        "active_preset": "custom1",
        "presets": {"custom1": {"friction": 5.5}},
    }))
    cfg = AppConfig.load(str(p))
    custom2 = cfg.preset("custom2")
    assert custom2.label == "Custom 2"
    assert custom2.friction == DEFAULT_PRESET.friction
    assert custom2.max_speed == DEFAULT_PRESET.max_speed


def test_config_example_json_matches_default_preset_field_by_field():
    data = json.loads(EXAMPLE_CONFIG_PATH.read_text())
    custom1 = data["presets"]["custom1"]
    for field_name in ("flick_threshold", "friction", "speed_scale", "curve",
                       "stop_speed", "max_speed"):
        assert custom1[field_name] == getattr(DEFAULT_PRESET, field_name), field_name


def test_config_example_json_is_v2_with_no_default_key():
    data = json.loads(EXAMPLE_CONFIG_PATH.read_text())
    assert data["version"] == 2
    assert "default" not in data["presets"]
    assert sorted(data["presets"]) == ["custom1", "custom2", "custom3"]


def test_config_example_json_loads_and_resolves_default_preset():
    cfg = AppConfig.load(str(EXAMPLE_CONFIG_PATH))
    assert cfg.preset("default") == DEFAULT_PRESET
