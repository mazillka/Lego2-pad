import asyncio
import json
from pathlib import Path

import pytest

import main as plugin  # plugin/main.py, importable via pytest.ini's pythonpath
import ggglide.glide as daemon

EXAMPLE_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.example.json"


# --- parse_show_output ---


def test_parse_show_output_turns_four_line_block_into_dict():
    text = "ActiveState=active\nSubState=running\nUnitFileState=enabled\nMainPID=1234\n"
    assert plugin.parse_show_output(text) == {
        "ActiveState": "active",
        "SubState": "running",
        "UnitFileState": "enabled",
        "MainPID": "1234",
    }


def test_parse_show_output_skips_line_with_no_equals():
    text = "ActiveState=active\nnotakeyvalueline\nMainPID=1\n"
    result = plugin.parse_show_output(text)
    assert result == {"ActiveState": "active", "MainPID": "1"}


def test_parse_show_output_value_containing_equals_keeps_everything_after_first():
    text = "SomeKey=a=b=c\n"
    assert plugin.parse_show_output(text) == {"SomeKey": "a=b=c"}


# --- service_state_from_props ---


def test_service_state_from_props_active_state_active_maps_true():
    props = {"ActiveState": "active", "UnitFileState": "enabled", "MainPID": "1234"}
    assert plugin.service_state_from_props(props) == {
        "active": True,
        "enabled": True,
        "pid": 1234,
    }


@pytest.mark.parametrize("state", ["inactive", "failed", "activating"])
def test_service_state_from_props_non_active_states_map_false(state):
    props = {"ActiveState": state, "UnitFileState": "disabled", "MainPID": "0"}
    assert plugin.service_state_from_props(props)["active"] is False


@pytest.mark.parametrize("state", ["disabled", "masked", "static"])
def test_service_state_from_props_non_enabled_states_map_false(state):
    props = {"ActiveState": "inactive", "UnitFileState": state, "MainPID": "0"}
    assert plugin.service_state_from_props(props)["enabled"] is False


def test_service_state_from_props_pid_zero():
    props = {"ActiveState": "inactive", "UnitFileState": "disabled", "MainPID": "0"}
    assert plugin.service_state_from_props(props)["pid"] == 0


def test_service_state_from_props_pid_nonzero():
    props = {"ActiveState": "active", "UnitFileState": "enabled", "MainPID": "1234"}
    assert plugin.service_state_from_props(props)["pid"] == 1234


def test_service_state_from_props_missing_pid_defaults_to_zero():
    props = {"ActiveState": "active", "UnitFileState": "enabled"}
    assert plugin.service_state_from_props(props)["pid"] == 0


def test_service_state_from_props_non_numeric_pid_defaults_to_zero_not_raises():
    props = {"ActiveState": "active", "UnitFileState": "enabled", "MainPID": "not-a-number"}
    assert plugin.service_state_from_props(props)["pid"] == 0


# --- read_config ---


def test_read_config_returns_parsed_dict_unchanged(tmp_path):
    p = tmp_path / "config.json"
    data = json.loads(EXAMPLE_CONFIG_PATH.read_text())
    p.write_text(json.dumps(data))
    assert plugin.read_config(str(p)) == data


def test_read_config_missing_path_raises_filenotfounderror(tmp_path):
    p = tmp_path / "does-not-exist.json"
    with pytest.raises(FileNotFoundError):
        plugin.read_config(str(p))


def test_read_config_malformed_json_raises_jsondecodeerror(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{not valid json")
    with pytest.raises(json.JSONDecodeError):
        plugin.read_config(str(p))


# --- config_path ---


def test_config_path_returns_default_when_env_absent(monkeypatch):
    monkeypatch.delenv(plugin.CONFIG_PATH_ENV, raising=False)
    assert plugin.config_path() == plugin.DEFAULT_CONFIG_PATH


def test_config_path_returns_override_when_env_set(monkeypatch):
    monkeypatch.setenv(plugin.CONFIG_PATH_ENV, "/tmp/somewhere/config.json")
    assert plugin.config_path() == "/tmp/somewhere/config.json"


# --- read_version ---


def test_read_version_returns_stripped_contents(tmp_path):
    (tmp_path / plugin.VERSION_FILENAME).write_text("0.1.0+abc1234\n")
    assert plugin.read_version(str(tmp_path)) == "0.1.0+abc1234"


def test_read_version_missing_file_returns_unknown(tmp_path):
    assert plugin.read_version(str(tmp_path)) == "unknown"


# --- constants sync guard ---


def test_plugin_constants_match_daemon_constants():
    assert plugin.PRESET_IDS == daemon.PRESET_IDS
    for f in ("flick_threshold", "friction", "speed_scale", "curve",
              "stop_speed", "max_speed", "tap_click_in_gamescope"):
        assert plugin.DEFAULT_PRESET[f] == getattr(daemon.DEFAULT_PRESET, f), f


# --- run_command ---


def test_run_command_fast_argv_returns_zero_and_stdout():
    rc, out, err = asyncio.run(plugin.run_command("/bin/echo", "hello-plugin"))
    assert rc == 0
    assert out == "hello-plugin\n"
    assert err == ""


def test_run_command_timeout_returns_nonzero_and_names_timeout():
    rc, out, err = asyncio.run(
        plugin.run_command("/bin/sleep", "5", timeout=0.1)
    )
    assert rc != 0
    assert "timed out" in err


# --- toggle_service ---


class _RecordingRunner:
    """Fake replacement for `_command_runner`: records every argv tuple
    it's called with (in call order) and returns queued (rc, out, err)
    results in order, falling back to a bare success once the queue is
    exhausted. An optional delay lets ordering tests interleave two
    overlapping calls deterministically on the same event loop, without
    touching systemd."""

    def __init__(self, results=None, delay=0.0):
        self.calls = []
        self._results = list(results) if results is not None else []
        self._delay = delay

    async def __call__(self, *argv, timeout=None):
        self.calls.append(argv)
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._results:
            return self._results.pop(0)
        return (0, "", "")


async def _make_plugin():
    """A Plugin instance with just enough state for toggle_service/
    save_config to run -- bypasses _main() (which is decky-touching) the
    same way the rest of this file tests decky-free logic directly.

    Deliberately async: asyncio.Lock() must be constructed while a loop
    is running (required on Python < 3.10, which is what this Mac's
    system python3 is -- the device itself runs >=3.10 per CLAUDE.md, but
    the lock-construction requirement only gets stricter going forward,
    never looser, so building it inside a running loop is correct on
    both)."""
    p = plugin.Plugin()
    p._lock = asyncio.Lock()
    return p


def test_toggle_service_on_issues_start_then_enable(monkeypatch):
    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.toggle_service(True)

    result = asyncio.run(run())
    assert result == {"ok": True}
    assert fake.calls == [
        (plugin.SYSTEMCTL, "start", plugin.UNIT),
        (plugin.SYSTEMCTL, "enable", plugin.UNIT),
    ]


def test_toggle_service_off_issues_stop_then_disable(monkeypatch):
    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.toggle_service(False)

    result = asyncio.run(run())
    assert result == {"ok": True}
    assert fake.calls == [
        (plugin.SYSTEMCTL, "stop", plugin.UNIT),
        (plugin.SYSTEMCTL, "disable", plugin.UNIT),
    ]


def test_toggle_service_first_command_failure_short_circuits(monkeypatch):
    fake = _RecordingRunner(results=[(1, "", "start failed")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.toggle_service(True)

    result = asyncio.run(run())
    assert result["ok"] is False
    assert result["error"]
    assert fake.calls == [(plugin.SYSTEMCTL, "start", plugin.UNIT)]


def test_toggle_service_second_command_failure_returns_error(monkeypatch):
    fake = _RecordingRunner(results=[(0, "", ""), (1, "", "enable failed")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.toggle_service(True)

    result = asyncio.run(run())
    assert result["ok"] is False
    assert result["error"]
    assert len(fake.calls) == 2


def test_toggle_service_timeout_result_returns_ok_false_not_raises(monkeypatch):
    async def timeout_runner(*argv, timeout=None):
        return (-1, "", "command timed out after 5.0s: systemctl start ggglide")

    monkeypatch.setattr(plugin, "_command_runner", timeout_runner)

    async def run():
        p = await _make_plugin()
        return await p.toggle_service(True)

    result = asyncio.run(run())
    assert result["ok"] is False
    assert "timed out" in result["error"]


def test_toggle_service_overlapping_calls_do_not_interleave(monkeypatch):
    fake = _RecordingRunner(delay=0.01)
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run_both():
        p = await _make_plugin()
        await asyncio.gather(p.toggle_service(True), p.toggle_service(False))

    asyncio.run(run_both())
    assert fake.calls == [
        (plugin.SYSTEMCTL, "start", plugin.UNIT),
        (plugin.SYSTEMCTL, "enable", plugin.UNIT),
        (plugin.SYSTEMCTL, "stop", plugin.UNIT),
        (plugin.SYSTEMCTL, "disable", plugin.UNIT),
    ]
