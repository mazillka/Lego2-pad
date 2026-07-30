"""v1 (flat) -> v2 (presets) config migration -- DMN-05.

Covers Task 1's full behaviour list: version detection (absent vs. 1 vs.
2 vs. unknown), the real device snapshot's exact tuning surviving into
custom1/globals, backup-first atomicity, the already-v2 no-op, the
unknown-key lenient path applied to a v1 file, and corrupt-JSON abort
leaving nothing on disk.
"""
import inspect
import json
from pathlib import Path

import pytest

import frickpad.glide as g
from frickpad.glide import AppConfig, DEFAULT_PRESET, migrate_v1_to_v2

DEVICE_CONFIG_PATH = (Path(__file__).resolve().parent.parent
                      / "device" / "config.legion-go-2.json")


def write_v1(tmp_path, data, name="config.json"):
    p = tmp_path / name
    p.write_text(json.dumps(data))
    return p


# --- version detection ---


def test_version_absent_is_detected_as_v1(tmp_path):
    p = write_v1(tmp_path, {"friction": 5.5})
    cfg = AppConfig.load(str(p))
    assert cfg.preset("custom1").friction == 5.5


def test_version_one_is_detected_as_v1(tmp_path):
    p = write_v1(tmp_path, {"version": 1, "friction": 5.5})
    cfg = AppConfig.load(str(p))
    assert cfg.preset("custom1").friction == 5.5


def test_version_three_raises_valueerror_naming_version(tmp_path):
    p = write_v1(tmp_path, {"version": 3, "active_preset": "custom1"})
    with pytest.raises(ValueError, match="3"):
        AppConfig.load(str(p))


# --- the real device snapshot survives migration exactly ---


def test_device_snapshot_migration_preserves_every_tuned_value(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(DEVICE_CONFIG_PATH.read_text())
    before = json.loads(DEVICE_CONFIG_PATH.read_text())

    cfg = AppConfig.load(str(p))
    preset = cfg.preset(cfg.active_preset)

    assert cfg.active_preset == "custom1"
    assert preset.label == "Custom 1"
    assert preset.label == g._SLOT_LABELS["custom1"]
    assert preset.flick_threshold == 2500.0
    assert preset.friction == 3.0
    assert preset.speed_scale == 0.85
    assert preset.stop_speed == 30.0
    assert preset.max_speed == 8000.0
    assert preset.curve == 1.0
    # Absent from the v1 snapshot -- must fall back to defaults.
    assert preset.tap_click_in_gamescope is True

    assert cfg.tick == 0.008
    assert cfg.device_filter == "Touchpad"
    assert cfg.grab_in_gamescope is False
    assert cfg.tap_max_duration == 0.18
    assert cfg.tap_max_distance == 30.0

    assert cfg.mode_presets == {"desktop": None, "gamescope": None}

    on_disk = json.loads(p.read_text())
    assert on_disk["version"] == 2

    backup = json.loads((tmp_path / "config.json.v1.bak").read_text())
    assert backup == before


def test_custom2_and_custom3_are_built_from_default_preset(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(DEVICE_CONFIG_PATH.read_text())
    cfg = AppConfig.load(str(p))

    custom2 = cfg.preset("custom2")
    custom3 = cfg.preset("custom3")
    assert custom2.label == "Custom 2"
    assert custom3.label == "Custom 3"
    for name in ("flick_threshold", "friction", "speed_scale", "curve",
                 "stop_speed", "max_speed", "tap_click_in_gamescope"):
        assert getattr(custom2, name) == getattr(DEFAULT_PRESET, name)
        assert getattr(custom3, name) == getattr(DEFAULT_PRESET, name)


def test_migrated_file_reloads_through_normal_v2_path_with_identical_values(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(DEVICE_CONFIG_PATH.read_text())
    first = AppConfig.load(str(p))
    second = AppConfig.load(str(p))
    assert first == second


# --- backup fidelity ---


def test_backup_holds_exact_pre_migration_document(tmp_path):
    data = {"flick_threshold": 1234.0, "friction": 4.0, "tick": 0.01}
    p = write_v1(tmp_path, data)
    AppConfig.load(str(p))
    backup = json.loads((tmp_path / "config.json.v1.bak").read_text())
    assert backup == data


# --- already-v2 is a no-op ---


def test_already_v2_file_untouched_no_backup(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({
        "version": 2, "active_preset": "custom1",
        "mode_presets": {"desktop": None, "gamescope": None},
        "presets": {}, "tick": 0.008, "device_filter": "",
        "grab_in_gamescope": False, "tap_max_duration": 0.18,
        "tap_max_distance": 30.0,
    }))
    before_bytes = p.read_bytes()
    AppConfig.load(str(p))
    assert p.read_bytes() == before_bytes
    assert not (tmp_path / "config.json.v1.bak").exists()


# --- unknown key on a v1 file ---


def test_v1_unknown_key_migrates_and_is_reported_and_dropped(tmp_path, caplog):
    p = write_v1(tmp_path, {"friction": 5.5, "mystery_field": 1})
    with caplog.at_level("INFO"):
        cfg = AppConfig.load(str(p))
    assert cfg.preset("custom1").friction == 5.5
    assert any("mystery_field" in r.getMessage() for r in caplog.records)
    on_disk = json.loads(p.read_text())
    assert "mystery_field" not in json.dumps(on_disk["presets"])


# --- corrupt input aborts before any write ---


def test_corrupt_v1_json_raises_before_any_write(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{not valid json")
    original = p.read_bytes()
    with pytest.raises(Exception):
        AppConfig.load(str(p))
    assert p.read_bytes() == original
    assert not (tmp_path / "config.json.v1.bak").exists()


# --- AppConfig.load(None) untouched by migration ---


def test_load_none_returns_defaults_and_touches_no_path():
    cfg = AppConfig.load(None)
    assert cfg.preset(cfg.active_preset).label == "Custom 1"


# --- atomic-write structural check ---


def test_migration_uses_atomic_replace():
    src = inspect.getsource(migrate_v1_to_v2)
    assert "os.replace" in src
    assert "NamedTemporaryFile" in src or "mkstemp" in src


# --- backstop: double-run idempotency ---


def test_running_migration_twice_produces_same_v2_document_and_stable_backup(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(DEVICE_CONFIG_PATH.read_text())

    AppConfig.load(str(p))
    first_v2 = json.loads(p.read_text())
    first_backup = json.loads((tmp_path / "config.json.v1.bak").read_text())

    # Second run loads the now-v2 file -- a no-op, not a re-migration.
    AppConfig.load(str(p))
    second_v2 = json.loads(p.read_text())
    second_backup = json.loads((tmp_path / "config.json.v1.bak").read_text())

    assert first_v2 == second_v2
    assert second_backup == first_backup  # not overwritten with v2 content
