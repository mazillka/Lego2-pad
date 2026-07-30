"""End-to-end proof: SIGHUP reload swaps config for the next flick without a
restart, an in-flight glide finishes under its original parameters, and a
corrupt reload is rejected wholesale while the daemon stays alive.
"""
import json
import os
import signal
import time

from frickpad.glide import AppConfig, ConfigHolder, Glider, install_sighup_reload
from frickpad.physics import glide_steps
from frickpad.tracker import Flick
from tests.test_glider import FakeMouse


def _write_config(path, friction, curve=1.0, tick=0.001, stop_speed=200.0):
    data = {
        "version": 2,
        "active_preset": "custom1",
        "mode_presets": {"desktop": None, "gamescope": None},
        "presets": {
            "custom1": {
                "label": "Test",
                "flick_threshold": 1000.0,
                "friction": friction,
                "speed_scale": 1.0,
                "curve": curve,
                "stop_speed": stop_speed,
                "max_speed": 8000.0,
                "tap_click_in_gamescope": True,
            },
        },
        "tick": tick,
        "device_filter": "",
        "grab_in_gamescope": False,
        "tap_max_duration": 0.18,
        "tap_max_distance": 30.0,
    }
    path.write_text(json.dumps(data))


def test_sighup_reload_changes_next_flick(tmp_path):
    """Editing config.json and delivering a real SIGHUP changes the next
    flick's glide -- no restart, same holder, same process."""
    p = tmp_path / "cfg.json"
    _write_config(p, friction=1.0)  # low friction -> long glide

    holder = ConfigHolder(AppConfig.load(str(p)))

    def next_glide_len():
        cfg, preset = holder.snapshot()
        steps = glide_steps(
            1000.0 * preset.speed_scale, 0.0,
            friction=preset.friction, curve=preset.curve,
            stop_speed=preset.stop_speed, max_speed=preset.max_speed,
            tick=cfg.tick,
        )
        return len(list(steps))

    before_len = next_glide_len()

    _write_config(p, friction=9.0)  # much higher friction -> shorter glide

    install_sighup_reload(holder, str(p))
    # Assert registration BEFORE sending, so a missing registration fails
    # this assertion instead of killing the pytest process outright.
    assert signal.getsignal(signal.SIGHUP) is not signal.SIG_DFL

    os.kill(os.getpid(), signal.SIGHUP)
    time.sleep(0.2)  # let delivery + handler run

    cfg, preset = holder.snapshot()
    assert preset.friction == 9.0

    after_len = next_glide_len()
    assert after_len < before_len


def test_glide_in_flight_survives_reload(tmp_path):
    """A glide already in flight when the config swaps completes under its
    original parameters -- byte-identical to a control run with no swap."""
    p = tmp_path / "cfg.json"
    _write_config(p, friction=9.0)

    # Control run: no swap at all.
    control_holder = ConfigHolder(AppConfig.load(str(p)))
    control_mouse = FakeMouse()
    control_glider = Glider(control_mouse, control_holder)
    control_glider.start()
    control_glider.start_glide(Flick(vx=1000.0, vy=0.0))
    time.sleep(0.3)
    control_moves = list(control_mouse.moves)
    assert control_moves, "control glide should have produced moves"

    # Same starting config, but the holder is swapped to very different
    # parameters immediately after the glide starts.
    swap_holder = ConfigHolder(AppConfig.load(str(p)))
    swap_mouse = FakeMouse()
    swap_glider = Glider(swap_mouse, swap_holder)
    swap_glider.start()
    swap_glider.start_glide(Flick(vx=1000.0, vy=0.0))
    _write_config(p, friction=1.0, curve=0.0)
    swap_holder.set(AppConfig.load(str(p)))
    time.sleep(0.3)

    assert list(swap_mouse.moves) == control_moves


def test_reload_rejects_corrupt_json_and_keeps_previous_config(tmp_path):
    """A SIGHUP whose config file is corrupt JSON leaves the previously
    loaded AppConfig in effect and the process alive; rejection is logged."""
    p = tmp_path / "cfg.json"
    _write_config(p, friction=3.0)

    holder = ConfigHolder(AppConfig.load(str(p)))
    install_sighup_reload(holder, str(p))

    p.write_text("{not valid json")

    os.kill(os.getpid(), signal.SIGHUP)
    time.sleep(0.2)

    cfg, preset = holder.snapshot()
    assert preset.friction == 3.0  # previous config survives untouched
