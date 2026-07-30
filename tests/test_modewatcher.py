"""ModeWatcher: applies each mode's assigned preset on every observed
desktop<->gamescope transition, unconditionally of grab_in_gamescope
(DMN-04, D-05/D-06, RESEARCH.md Pattern 3 / Pitfall 1).

Drives the watcher through its injected probe and the extracted _observe
decision rather than starting the thread and sleeping at the real 2.0s
POLL cadence -- that would be slow and flaky.
"""
from dataclasses import replace

from frickpad.glide import AppConfig, ConfigHolder, DEFAULT_PRESET, ModeWatcher


def make_holder(mode_presets, grab_in_gamescope=False, active_preset="custom1"):
    presets = {
        "custom1": replace(DEFAULT_PRESET, label="Custom 1", flick_threshold=1000.0),
        "custom2": replace(DEFAULT_PRESET, label="Custom 2", flick_threshold=2000.0),
        "custom3": replace(DEFAULT_PRESET, label="Custom 3", flick_threshold=3000.0),
    }
    cfg = AppConfig(
        active_preset=active_preset,
        mode_presets=mode_presets,
        presets=presets,
        grab_in_gamescope=grab_in_gamescope,
    )
    return ConfigHolder(cfg)


def effective_threshold(holder):
    _, preset = holder.snapshot()
    return preset.flick_threshold


def test_desktop_to_gamescope_applies_gamescope_assignment():
    holder = make_holder({"desktop": "custom1", "gamescope": "custom2"})
    watcher = ModeWatcher(holder, probe=lambda: False)
    watcher._observe("desktop")
    assert effective_threshold(holder) == 1000.0
    watcher._observe("gamescope")
    assert effective_threshold(holder) == 2000.0


def test_gamescope_to_desktop_applies_desktop_assignment():
    holder = make_holder({"desktop": "custom1", "gamescope": "custom2"})
    watcher = ModeWatcher(holder, probe=lambda: True)
    watcher._observe("gamescope")
    assert effective_threshold(holder) == 2000.0
    watcher._observe("desktop")
    assert effective_threshold(holder) == 1000.0


def test_null_assignment_leaves_effective_preset_unchanged_on_entry():
    holder = make_holder({"desktop": "custom1", "gamescope": None},
                          active_preset="custom3")
    watcher = ModeWatcher(holder, probe=lambda: False)
    watcher._observe("desktop")
    assert effective_threshold(holder) == 1000.0
    watcher._observe("gamescope")  # null assignment: opt-out, no change
    assert effective_threshold(holder) == 1000.0


def test_two_consecutive_observations_of_same_mode_apply_preset_once():
    holder = make_holder({"desktop": "custom1", "gamescope": "custom2"})
    watcher = ModeWatcher(holder, probe=lambda: False)
    watcher._observe("desktop")
    assert effective_threshold(holder) == 1000.0
    # Simulate something else (a subsequent transition, or test setup)
    # having moved the override -- a repeated observation of the same mode
    # must be a pure no-op and must not re-apply desktop's assignment.
    holder.set_mode_preset("custom3")
    watcher._observe("desktop")
    assert effective_threshold(holder) == 3000.0


def test_first_observation_after_construction_applies_assigned_preset():
    holder = make_holder({"desktop": "custom1", "gamescope": "custom2"},
                          active_preset="custom3")
    watcher = ModeWatcher(holder, probe=lambda: False)
    assert watcher._last_mode is None
    watcher._observe("desktop")
    assert effective_threshold(holder) == 1000.0


def test_applies_preset_with_grab_in_gamescope_false():
    # Guards RESEARCH.md Pitfall 1 / T-01-23: the watcher must not be gated
    # on grab_in_gamescope, the device's documented default.
    holder = make_holder({"desktop": "custom1", "gamescope": "custom2"},
                          grab_in_gamescope=False)
    watcher = ModeWatcher(holder, probe=lambda: True)
    watcher._observe("gamescope")
    assert effective_threshold(holder) == 2000.0


def test_reload_after_mode_application_clears_the_override():
    holder = make_holder({"desktop": "custom1", "gamescope": "custom2"})
    watcher = ModeWatcher(holder, probe=lambda: True)
    watcher._observe("gamescope")
    assert effective_threshold(holder) == 2000.0
    # A ConfigHolder.set (the SIGHUP writer's path) clears the mode
    # override -- a reloaded active_preset must take effect immediately.
    holder.set(replace(holder.get(), active_preset="custom3"))
    assert effective_threshold(holder) == 3000.0
