import inspect
import json
from pathlib import Path

import pytest

import frickpad.glide as g
from frickpad.glide import AppConfig, BOUNDS, DEFAULT_PRESET, PRESET_IDS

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
        "version": 2,
        "device_filter": "Touchpad",
        "presets": {"custom1": {"friction": 5.5}},
    }))
    cfg = AppConfig.load(str(p))
    preset = cfg.preset(cfg.active_preset)
    assert preset.friction == 5.5
    assert cfg.device_filter == "Touchpad"
    assert preset.flick_threshold == 1000.0  # untouched default


def test_no_flat_config_model_remains():
    import frickpad.glide as g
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


# --- Task 2: all-or-nothing validation, two failure severities ---


def test_corrupt_json_raises(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text("{not valid json")
    with pytest.raises(Exception):
        AppConfig.load(str(p))


def test_unknown_active_preset_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"version": 2, "active_preset": "custmo1"}))
    with pytest.raises(ValueError, match="custmo1"):
        AppConfig.load(str(p))


def test_unknown_mode_presets_value_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "mode_presets": {"desktop": None, "gamescope": "custmo1"},
    }))
    with pytest.raises(ValueError, match="custmo1"):
        AppConfig.load(str(p))


def test_null_mode_presets_value_accepted_and_preserved(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "mode_presets": {"desktop": None, "gamescope": None},
    }))
    cfg = AppConfig.load(str(p))
    assert cfg.mode_presets == {"desktop": None, "gamescope": None}


def test_out_of_range_friction_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": {"friction": -5.0}},
    }))
    with pytest.raises(ValueError, match="friction"):
        AppConfig.load(str(p))


def test_out_of_range_curve_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": {"curve": 1.5}},
    }))
    with pytest.raises(ValueError, match="curve"):
        AppConfig.load(str(p))


def test_out_of_range_speed_scale_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": {"speed_scale": 0.0}},
    }))
    with pytest.raises(ValueError, match="speed_scale"):
        AppConfig.load(str(p))


def test_stray_top_level_key_ignored_and_logged(tmp_path, caplog):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1", "totally_unknown_key": 42,
    }))
    with caplog.at_level("INFO"):
        cfg = AppConfig.load(str(p))
    assert cfg.active_preset == "custom1"
    assert any("totally_unknown_key" in r.getMessage() for r in caplog.records)


def test_stray_preset_key_ignored_and_logged(tmp_path, caplog):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": {"friction": 5.5, "mystery_field": 1}},
    }))
    with caplog.at_level("INFO"):
        cfg = AppConfig.load(str(p))
    assert cfg.preset("custom1").friction == 5.5
    assert any("mystery_field" in r.getMessage() for r in caplog.records)


def test_preset_missing_stop_speed_defaults_from_default_preset(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": {"friction": 5.5}},
    }))
    cfg = AppConfig.load(str(p))
    assert cfg.preset("custom1").stop_speed == DEFAULT_PRESET.stop_speed


def test_toplevel_json_list_raises_valueerror_not_typeerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps([1, 2, 3]))
    with pytest.raises(ValueError):
        AppConfig.load(str(p))


def test_load_or_default_returns_baseline_and_logs_on_invalid_file(tmp_path, caplog):
    p = tmp_path / "cfg.json"
    p.write_text("{not valid json")
    with caplog.at_level("ERROR"):
        cfg = AppConfig.load_or_default(str(p))
    assert cfg.active_preset == "default"
    assert cfg.preset(cfg.active_preset) == DEFAULT_PRESET
    assert any(r.levelname == "ERROR" for r in caplog.records)


def test_main_uses_load_or_default_at_startup():
    assert "load_or_default" in inspect.getsource(g.main)


def test_install_sighup_reload_still_uses_plain_load():
    assert "load_or_default" not in inspect.getsource(g.install_sighup_reload)


def test_null_presets_raises_valueerror_not_typeerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1", "presets": None,
    }))
    with pytest.raises(ValueError, match="presets"):
        AppConfig.load(str(p))


def test_non_dict_presets_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1", "presets": [1, 2, 3],
    }))
    with pytest.raises(ValueError, match="presets"):
        AppConfig.load(str(p))


def test_non_dict_preset_slot_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": 42},
    }))
    with pytest.raises(ValueError, match="custom1"):
        AppConfig.load(str(p))


def test_null_preset_slot_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": None},
    }))
    with pytest.raises(ValueError, match="custom1"):
        AppConfig.load(str(p))


def test_string_tap_click_in_gamescope_raises_valueerror(tmp_path):
    # WR-06: a non-empty string is truthy in Python, so "false" would
    # silently mean enabled without this check.
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": {"tap_click_in_gamescope": "false"}},
    }))
    with pytest.raises(ValueError, match="tap_click_in_gamescope"):
        AppConfig.load(str(p))


def test_int_tap_click_in_gamescope_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": {"tap_click_in_gamescope": 1}},
    }))
    with pytest.raises(ValueError, match="tap_click_in_gamescope"):
        AppConfig.load(str(p))


def test_bool_tap_click_in_gamescope_accepted(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "presets": {"custom1": {"tap_click_in_gamescope": False}},
    }))
    cfg = AppConfig.load(str(p))
    assert cfg.preset("custom1").tap_click_in_gamescope is False


def test_string_grab_in_gamescope_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1", "grab_in_gamescope": "false",
    }))
    with pytest.raises(ValueError, match="grab_in_gamescope"):
        AppConfig.load(str(p))


def test_int_grab_in_gamescope_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1", "grab_in_gamescope": 1,
    }))
    with pytest.raises(ValueError, match="grab_in_gamescope"):
        AppConfig.load(str(p))


def test_version_true_raises_valueerror_not_treated_as_v1(tmp_path):
    # WR-05: bool is a subclass of int in Python (True == 1); "version":
    # true must not silently pass through the v1 migration path.
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"version": True, "active_preset": "custom1"}))
    with pytest.raises(ValueError, match="version"):
        AppConfig.load(str(p))
    assert not (p.parent / "cfg.json.v1.bak").exists()


def test_version_false_raises_valueerror(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"version": False, "active_preset": "custom1"}))
    with pytest.raises(ValueError, match="version"):
        AppConfig.load(str(p))


def test_bare_appconfig_default_presets_satisfy_preset_invariant():
    # WR-03: a bare AppConfig() (e.g. an in-memory placeholder built by a
    # future caller) must not KeyError on .preset("custom1") the way an
    # empty-dict default would.
    cfg = AppConfig()
    assert cfg.preset("custom1").label == "Custom 1"
    assert cfg.preset("custom2").label == "Custom 2"
    assert cfg.preset("custom3").label == "Custom 3"
    for slot in ("custom1", "custom2", "custom3"):
        assert cfg.preset(slot).friction == DEFAULT_PRESET.friction
        assert cfg.preset(slot).flick_threshold == DEFAULT_PRESET.flick_threshold


def test_bounds_table_complete():
    assert BOUNDS["curve"] == (0.0, 1.0)
    required = {"flick_threshold", "friction", "speed_scale", "curve",
                "stop_speed", "max_speed", "tick", "tap_max_duration",
                "tap_max_distance"}
    assert required <= set(BOUNDS)
