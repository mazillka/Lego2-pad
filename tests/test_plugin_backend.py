import asyncio
import inspect
import json
from pathlib import Path

import pytest

import main as plugin  # plugin/main.py, importable via pytest.ini's pythonpath
import frickpad.glide as daemon

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_CONFIG_PATH = REPO_ROOT / "config.example.json"
PAYLOAD_SERVICE_PATH = REPO_ROOT / "plugin" / "defaults" / "daemon" / "frickpad.service"
DEVICE_SERVICE_PATH = REPO_ROOT / "device" / "frickpad.service"
PAYLOAD_CONFIG_DEFAULT_PATH = REPO_ROOT / "plugin" / "defaults" / "daemon" / "config.default.json"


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


# --- daemon_dir / unit_file_path / kcminputrc_path / payload_dir ---


def test_daemon_dir_returns_default_when_env_absent(monkeypatch):
    monkeypatch.delenv(plugin.DAEMON_DIR_ENV, raising=False)
    assert plugin.daemon_dir() == plugin.DAEMON_DIR


def test_daemon_dir_returns_override_when_env_set(monkeypatch):
    monkeypatch.setenv(plugin.DAEMON_DIR_ENV, "/tmp/somewhere/frickpad")
    assert plugin.daemon_dir() == "/tmp/somewhere/frickpad"


def test_unit_file_path_returns_default_when_env_absent(monkeypatch):
    monkeypatch.delenv(plugin.UNIT_FILE_PATH_ENV, raising=False)
    assert plugin.unit_file_path() == plugin.UNIT_FILE_PATH


def test_unit_file_path_returns_override_when_env_set(monkeypatch):
    monkeypatch.setenv(plugin.UNIT_FILE_PATH_ENV, "/tmp/somewhere/frickpad.service")
    assert plugin.unit_file_path() == "/tmp/somewhere/frickpad.service"


def test_kcminputrc_path_returns_default_when_env_absent(monkeypatch):
    monkeypatch.delenv(plugin.KCMINPUTRC_PATH_ENV, raising=False)
    assert plugin.kcminputrc_path() == plugin.KCMINPUTRC_PATH


def test_kcminputrc_path_returns_override_when_env_set(monkeypatch):
    monkeypatch.setenv(plugin.KCMINPUTRC_PATH_ENV, "/tmp/somewhere/kcminputrc")
    assert plugin.kcminputrc_path() == "/tmp/somewhere/kcminputrc"


def test_payload_dir_resolves_against_plugin_dir_when_env_absent(monkeypatch):
    monkeypatch.delenv(plugin.PAYLOAD_DIR_ENV, raising=False)
    assert plugin.payload_dir("/some/plugin/dir") == "/some/plugin/dir/defaults/daemon"


def test_payload_dir_returns_override_when_env_set(monkeypatch):
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, "/tmp/somewhere/payload")
    assert plugin.payload_dir("/some/plugin/dir") == "/tmp/somewhere/payload"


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
    # A deliberately non-existent directory: get_state's
    # _check_touchpad_blocked(self._plugin_dir) call resolves
    # payload_dir(...)/patch-inputplumber.py against this and finds it
    # absent, returning False without any subprocess call -- harmless
    # default for every test that doesn't care about touchpad_blocked.
    p._plugin_dir = "/nonexistent-plugin-dir-for-tests"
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
        return (-1, "", "command timed out after 5.0s: systemctl start frickpad")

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


# --- validate_structural ---


def _example_config() -> dict:
    return json.loads(EXAMPLE_CONFIG_PATH.read_text())


def test_validate_structural_accepts_example_config():
    assert plugin.validate_structural(_example_config()) is None


@pytest.mark.parametrize("bad_doc", [
    {},
    {"version": 1, "active_preset": "custom1"},
    {"version": True, "active_preset": "custom1"},
])
def test_validate_structural_rejects_bad_version_naming_the_field(bad_doc):
    msg = plugin.validate_structural(bad_doc)
    assert msg
    assert "version" in msg


def test_validate_structural_rejects_unknown_active_preset_naming_it():
    data = _example_config()
    data["active_preset"] = "not-a-real-preset"
    msg = plugin.validate_structural(data)
    assert msg
    assert "not-a-real-preset" in msg


def test_validate_structural_rejects_unknown_preset_slot_naming_it():
    data = _example_config()
    data["presets"]["bogus"] = {"label": "Bogus"}
    msg = plugin.validate_structural(data)
    assert msg
    assert "bogus" in msg


def test_validate_structural_rejects_unknown_mode_preset_value_naming_it():
    data = _example_config()
    data["mode_presets"]["desktop"] = "not-a-real-preset"
    msg = plugin.validate_structural(data)
    assert msg
    assert "not-a-real-preset" in msg


def test_validate_structural_accepts_null_mode_presets():
    data = _example_config()
    data["mode_presets"] = {"desktop": None, "gamescope": None}
    assert plugin.validate_structural(data) is None


def test_validate_structural_accepts_friction_far_outside_daemon_range():
    # Proves the plugin does not duplicate the daemon's range enforcement:
    # a value the daemon would reject on reload still passes here.
    data = _example_config()
    data["presets"]["custom1"]["friction"] = 999999.0
    assert plugin.validate_structural(data) is None


# --- default_preset_violation ---


def test_default_preset_violation_none_when_absent():
    data = _example_config()
    assert "default" not in data.get("presets", {})
    assert plugin.default_preset_violation(data) is None


def test_default_preset_violation_none_when_matches_canonical_field_for_field():
    data = _example_config()
    data["presets"]["default"] = dict(plugin.DEFAULT_PRESET)
    assert plugin.default_preset_violation(data) is None


def test_default_preset_violation_message_when_a_field_differs():
    data = _example_config()
    tampered = dict(plugin.DEFAULT_PRESET)
    tampered["friction"] = 1.0
    data["presets"]["default"] = tampered
    msg = plugin.default_preset_violation(data)
    assert msg
    assert "default" in msg


# --- atomic_write_json ---


def test_atomic_write_json_round_trips_through_json_load(tmp_path):
    target = tmp_path / "config.json"
    data = _example_config()
    plugin.atomic_write_json(str(target), data)
    assert json.loads(target.read_text()) == data


def test_atomic_write_json_leaves_no_leftover_temp_file(tmp_path):
    target = tmp_path / "config.json"
    plugin.atomic_write_json(str(target), _example_config())
    leftovers = [p for p in tmp_path.iterdir() if p.name.startswith(".frickpad-plugin-")]
    assert leftovers == []


def test_atomic_write_json_failure_leaves_target_byte_unchanged_and_no_temp(tmp_path):
    target = tmp_path / "config.json"
    original = b'{"untouched": true}'
    target.write_bytes(original)
    with pytest.raises(TypeError):
        # A set is not JSON-serializable -- json.dump fails partway
        # through, after the temp file already exists.
        plugin.atomic_write_json(str(target), {"bad": {1, 2, 3}})
    assert target.read_bytes() == original
    leftovers = [p for p in tmp_path.iterdir() if p.name.startswith(".frickpad-plugin-")]
    assert leftovers == []


def test_atomic_write_json_output_loads_through_daemon_appconfig(tmp_path):
    target = tmp_path / "config.json"
    data = _example_config()
    plugin.atomic_write_json(str(target), data)
    loaded = daemon.AppConfig.load(str(target))
    assert loaded.active_preset == data["active_preset"]
    assert loaded.presets["custom1"].friction == data["presets"]["custom1"]["friction"]


# --- save_config ---


def test_save_config_invalid_document_writes_nothing_and_issues_no_command(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    target.write_text('{"untouched": true}')
    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        p._config_path = str(target)
        return await p.save_config({"version": 1})

    result = asyncio.run(run())
    assert result["ok"] is False
    assert result["error"]
    assert target.read_text() == '{"untouched": true}'
    assert fake.calls == []


def test_save_config_valid_document_writes_file_and_signals_reload(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    data = _example_config()
    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        p._config_path = str(target)
        return await p.save_config(data)

    result = asyncio.run(run())
    assert result == {"ok": True}
    assert json.loads(target.read_text()) == data
    assert fake.calls == [(plugin.SYSTEMCTL, "kill", "-s", "HUP", plugin.UNIT)]


def test_save_config_reload_command_failure_returns_error_but_file_stays_written(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    data = _example_config()
    fake = _RecordingRunner(results=[(1, "", "kill failed")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        p._config_path = str(target)
        return await p.save_config(data)

    result = asyncio.run(run())
    assert result["ok"] is False
    assert result["error"]
    assert json.loads(target.read_text()) == data


# --- Hammering: 20 interleaved mutating calls (BCK-05) ---


def _assert_no_interleaved_command_groups(calls):
    """Decompose a recorded argv list into per-call command groups and
    assert none is interleaved into another: a toggle group is always
    exactly (start, enable) or (stop, disable) as two consecutive
    entries; a save group is always exactly one (kill, ...) entry."""
    i = 0
    while i < len(calls):
        verb = calls[i][1]
        if verb in ("start", "stop"):
            assert i + 1 < len(calls), f"truncated toggle group at index {i}: {calls[i:]}"
            pair_verb = calls[i + 1][1]
            expected_pair = {"start": "enable", "stop": "disable"}[verb]
            assert pair_verb == expected_pair, (
                f"toggle group interleaved or malformed at index {i}: {calls[i:i + 2]}"
            )
            i += 2
        elif verb == "kill":
            i += 1
        else:
            raise AssertionError(f"unexpected command at index {i}: {calls[i]}")


def test_twenty_interleaved_mutating_calls_do_not_raise_or_interleave(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    target.write_text(json.dumps(_example_config()))

    fake = _RecordingRunner(delay=0.001)
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        p._config_path = str(target)

        coros = []
        for i in range(20):
            if i % 2 == 0:
                coros.append(p.toggle_service(i % 4 == 0))
            else:
                doc = _example_config()
                doc["_test_marker"] = i  # distinguishable per-save marker
                coros.append(p.save_config(doc))
        return await asyncio.gather(*coros)

    results = asyncio.run(run())

    assert len(results) == 20
    for r in results:
        assert isinstance(r, dict)
        assert "ok" in r
        assert r["ok"] is True

    _assert_no_interleaved_command_groups(fake.calls)

    # Submission order is preserved: the file left on disk carries the
    # last-submitted save's marker (i=19, the highest odd index) and
    # parses as a single valid JSON document, not a blend of two.
    on_disk = json.loads(target.read_text())
    assert on_disk["_test_marker"] == 19


# --- Reads are never blocked by a slow or stuck write (D-24) ---


def test_get_state_completes_while_mutating_verb_holds_lock(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    target.write_text(json.dumps(_example_config()))

    async def fake_run_command(*argv, timeout=None):
        return (0, "ActiveState=active\nSubState=running\nUnitFileState=enabled\nMainPID=1\n", "")

    monkeypatch.setattr(plugin, "run_command", fake_run_command)

    async def run():
        p = await _make_plugin()
        p._config_path = str(target)
        p._version = "test"

        release = asyncio.Event()

        async def blocking_runner(*argv, timeout=None):
            await release.wait()
            return (0, "", "")

        monkeypatch.setattr(plugin, "_command_runner", blocking_runner)

        toggle_task = asyncio.create_task(p.toggle_service(True))
        await asyncio.sleep(0.01)  # let toggle_task acquire the lock and block

        # get_state must complete before release is ever set -- proving
        # it never waited on self._lock.
        get_state_result = await asyncio.wait_for(p.get_state(), timeout=1.0)

        release.set()
        await toggle_task
        return get_state_result

    result = asyncio.run(run())
    assert result["ok"] is True


# --- A hung subprocess releases the lock via its timeout (BCK-05) ---


def test_never_returning_command_runner_releases_lock_via_timeout(monkeypatch):
    monkeypatch.setattr(plugin, "SUBPROCESS_TIMEOUT", 0.05)

    async def never_returning_runner(*argv, timeout=None):
        await asyncio.Event().wait()  # never set -- this call never completes

    async def run():
        p = await _make_plugin()
        monkeypatch.setattr(plugin, "_command_runner", never_returning_runner)

        loop = asyncio.get_event_loop()
        start = loop.time()
        result1 = await p.toggle_service(True)
        elapsed = loop.time() - start

        # A subsequent mutating call on the SAME plugin (same lock) still
        # acquires it -- the timeout released it rather than holding it.
        fake = _RecordingRunner()
        monkeypatch.setattr(plugin, "_command_runner", fake)
        result2 = await p.toggle_service(True)

        return result1, elapsed, result2, fake.calls

    result1, elapsed, result2, calls = asyncio.run(run())
    assert result1["ok"] is False
    # Roughly the (patched) configured timeout -- not the real 5s default,
    # and not stuck forever.
    assert elapsed < 2.0
    assert result2 == {"ok": True}
    assert calls == [
        (plugin.SYSTEMCTL, "start", plugin.UNIT),
        (plugin.SYSTEMCTL, "enable", plugin.UNIT),
    ]


# --- The real run_command's own timeout kills the child, not the outer
# _run_command_with_timeout circuit breaker racing it (WR-01) ---


def test_run_command_with_timeout_kills_real_child_via_inner_timeout(monkeypatch):
    """Drives the REAL `run_command` (not a rebound fake) through
    `_run_command_with_timeout` and asserts the subprocess is killed by
    `run_command`'s own internal timeout+kill, proving the outer wrapper's
    deadline never fires first and orphans the child (the WR-01 regression:
    identical outer/inner durations meant the outer `wait_for` cancelled the
    task before `run_command`'s own `except asyncio.TimeoutError` cleanup
    ever ran)."""
    monkeypatch.setattr(plugin, "_command_runner", plugin.run_command)

    class _FakeProc:
        def __init__(self):
            self.killed = False
            self.returncode = None

        async def communicate(self):
            await asyncio.Event().wait()  # never completes -- simulates a hang

        def kill(self):
            self.killed = True
            self.returncode = -9

        async def wait(self):
            return self.returncode

    fake_proc = _FakeProc()

    async def fake_create_subprocess_exec(*argv, **kwargs):
        return fake_proc

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_create_subprocess_exec)

    async def run():
        return await plugin._run_command_with_timeout(
            "/bin/sleep", "5", timeout=0.05
        )

    rc, out, err = asyncio.run(run())
    assert fake_proc.killed is True
    assert rc == -1
    assert "timed out" in err


# --- Vendored payload members (Phase 4, D-45/D-52) ---


def test_vendored_frickpad_service_is_byte_identical_to_device_copy():
    assert PAYLOAD_SERVICE_PATH.read_bytes() == DEVICE_SERVICE_PATH.read_bytes()


def test_config_default_json_loads_through_daemon_appconfig_without_migration(tmp_path):
    target = tmp_path / "config.json"
    target.write_text(PAYLOAD_CONFIG_DEFAULT_PATH.read_text())
    loaded = daemon.AppConfig.load(str(target))
    assert loaded.active_preset == "custom1"
    assert loaded.presets["custom1"].label == "Custom 1"
    assert loaded.presets["custom1"].flick_threshold == 2500.0
    assert loaded.presets["custom1"].speed_scale == 0.85
    # A migration would have written a sibling backup -- its absence proves
    # this document was accepted as a v2 document, not routed through
    # migrate_v1_to_v2 (04-RESEARCH.md Pitfall 2).
    assert not (tmp_path / "config.json.v1.bak").exists()


# --- install_daemon (Phase 4, D-46) ---


def _make_fake_payload(tmp_path: Path) -> Path:
    """A minimal payload directory shaped like plugin/defaults/daemon/,
    independent of whether build-payload.sh has been run -- a stub
    frickpad/ package (just enough to prove the copy happened), a real
    copy of device/frickpad.service, and a synthesized v2 config.default
    document."""
    payload = tmp_path / "payload"
    pkg = payload / "frickpad"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "glide.py").write_text("# stub daemon entry point\n")
    (payload / "frickpad.service").write_text(DEVICE_SERVICE_PATH.read_text())
    (payload / "config.default.json").write_text(json.dumps({
        "version": 2,
        "active_preset": "custom1",
        "mode_presets": {"desktop": None, "gamescope": None},
        "presets": {
            "custom1": {
                "label": "Custom 1", "flick_threshold": 2500.0, "friction": 3.0,
                "speed_scale": 0.85, "curve": 1.0, "stop_speed": 30.0,
                "max_speed": 8000.0, "tap_click_in_gamescope": True,
            },
        },
    }))
    return payload


def _set_install_env(monkeypatch, tmp_path: Path, payload: Path) -> None:
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, str(payload))
    monkeypatch.setenv(plugin.DAEMON_DIR_ENV, str(tmp_path / "daemon"))
    monkeypatch.setenv(plugin.UNIT_FILE_PATH_ENV, str(tmp_path / "frickpad.service"))
    monkeypatch.setenv(plugin.KCMINPUTRC_PATH_ENV, str(tmp_path / "kcminputrc"))


def test_install_daemon_copies_seeds_installs_unit_and_enables(tmp_path, monkeypatch):
    payload = _make_fake_payload(tmp_path)
    _set_install_env(monkeypatch, tmp_path, payload)
    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.install_daemon()

    result = asyncio.run(run())
    assert result["ok"] is True

    daemon_dir = tmp_path / "daemon"
    assert (daemon_dir / "frickpad" / "glide.py").exists()
    assert (daemon_dir / "config.json").exists()
    assert (tmp_path / "frickpad.service").exists()

    verbs = [call[1] for call in fake.calls]
    assert "daemon-reload" in verbs
    assert "enable" in verbs
    assert verbs.index("daemon-reload") < verbs.index("enable")


def test_install_daemon_rerun_with_smaller_payload_removes_stale_module(tmp_path, monkeypatch):
    """WR-03: a module removed/renamed in a newer payload must not survive
    under <daemon_dir>/frickpad after a re-press of Install -- a
    dirs_exist_ok=True copytree merge would never delete it."""
    payload = _make_fake_payload(tmp_path)
    _set_install_env(monkeypatch, tmp_path, payload)
    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.install_daemon()

    result1 = asyncio.run(run())
    assert result1["ok"] is True

    daemon_dir = tmp_path / "daemon"
    stale_module = daemon_dir / "frickpad" / "legacy_module.py"
    # Simulate a leftover file from an older payload -- not present in the
    # (unchanged) fake payload used for the second install below.
    stale_module.write_text("# should be removed by a fresh payload copy\n")
    assert stale_module.exists()

    result2 = asyncio.run(run())
    assert result2["ok"] is True

    assert not stale_module.exists()
    assert (daemon_dir / "frickpad" / "glide.py").exists()
    # config.json must survive untouched across the re-install.
    assert (daemon_dir / "config.json").exists()


def test_install_daemon_never_overwrites_existing_config(tmp_path, monkeypatch):
    payload = _make_fake_payload(tmp_path)
    _set_install_env(monkeypatch, tmp_path, payload)
    daemon_dir = tmp_path / "daemon"
    daemon_dir.mkdir(parents=True)
    sentinel = b'{"sentinel": true}'
    (daemon_dir / "config.json").write_bytes(sentinel)

    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.install_daemon()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert (daemon_dir / "config.json").read_bytes() == sentinel


def test_install_daemon_staged_patch_script_absent_still_ok_true_with_warning(tmp_path, monkeypatch):
    payload = _make_fake_payload(tmp_path)
    # No patch-inputplumber.py written into the fake payload -- deliberately
    # absent to exercise _run_inputplumber_patch's missing-script branch.
    _set_install_env(monkeypatch, tmp_path, payload)
    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.install_daemon()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert result["warnings"]
    daemon_dir = tmp_path / "daemon"
    assert (daemon_dir / "frickpad" / "glide.py").exists()
    assert (tmp_path / "frickpad.service").exists()


def test_install_daemon_patch_script_nonzero_rc_still_ok_true_with_warning(tmp_path, monkeypatch):
    payload = _make_fake_payload(tmp_path)
    (payload / "patch-inputplumber.py").write_text("#!/usr/bin/env python3\n")
    _set_install_env(monkeypatch, tmp_path, payload)
    fake = _RecordingRunner(results=[
        (0, "", ""),  # daemon-reload
        (0, "", ""),  # enable --now
        (0, "", ""),  # kwriteconfig6 (KDE flat-profile step)
        (1, "", "patch failed"),  # the InputPlumber patch call
    ])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.install_daemon()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert result["warnings"]
    daemon_dir = tmp_path / "daemon"
    assert (daemon_dir / "frickpad" / "glide.py").exists()
    assert (tmp_path / "frickpad.service").exists()


def test_install_daemon_patch_script_rc_2_ambiguous_still_ok_true_with_clear_warning(
    tmp_path, monkeypatch
):
    """WR-01: an ambiguous InputPlumber write-mode result (rc 2) during
    install must be treated the same way a non-zero rc already is --
    best-effort, non-fatal, folded into `warnings` -- an install that
    otherwise succeeded (unit installed, service enabled) must not be
    reported as a failure just because this last, best-effort step
    couldn't confirm the touchpad-unblock patch. The warning text itself
    must be the clear, non-generic ambiguous message, not a stderr-derived
    "exited non-zero" fallback."""
    payload = _make_fake_payload(tmp_path)
    (payload / "patch-inputplumber.py").write_text("#!/usr/bin/env python3\n")
    _set_install_env(monkeypatch, tmp_path, payload)
    fake = _RecordingRunner(results=[
        (0, "", ""),  # daemon-reload
        (0, "", ""),  # enable --now
        (0, "", ""),  # kwriteconfig6 (KDE flat-profile step)
        (2, "ambiguous ...", ""),  # the InputPlumber patch call
    ])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.install_daemon()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert result["warnings"]
    assert any("drifted" in w and "manual" in w for w in result["warnings"])
    daemon_dir = tmp_path / "daemon"
    assert (daemon_dir / "frickpad" / "glide.py").exists()
    assert (tmp_path / "frickpad.service").exists()


def test_install_daemon_enable_failure_returns_ok_false_with_stderr_not_raises(tmp_path, monkeypatch):
    payload = _make_fake_payload(tmp_path)
    _set_install_env(monkeypatch, tmp_path, payload)
    fake = _RecordingRunner(results=[(0, "", ""), (1, "", "enable failed")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.install_daemon()

    result = asyncio.run(run())
    assert result["ok"] is False
    assert "enable failed" in result["error"]


# --- get_state reports installed (Phase 4, D-11/D-44) ---


def test_get_state_absent_daemon_dir_reports_installed_false_ok_true(tmp_path, monkeypatch):
    monkeypatch.setenv(plugin.DAEMON_DIR_ENV, str(tmp_path / "does-not-exist"))

    async def fake_run_command(*argv, timeout=None):
        return (0, "ActiveState=inactive\nSubState=dead\nUnitFileState=disabled\nMainPID=0\n", "")

    monkeypatch.setattr(plugin, "run_command", fake_run_command)

    async def run():
        p = await _make_plugin()
        p._config_path = str(tmp_path / "config.json")  # never read since installed is False
        p._version = "test"
        return await p.get_state()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert result["installed"] is False
    assert result["config"] is None


def test_get_state_present_daemon_dir_reports_installed_true(tmp_path, monkeypatch):
    daemon_dir = tmp_path / "daemon"
    daemon_dir.mkdir()
    monkeypatch.setenv(plugin.DAEMON_DIR_ENV, str(daemon_dir))
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(_example_config()))

    async def fake_run_command(*argv, timeout=None):
        return (0, "ActiveState=active\nSubState=running\nUnitFileState=enabled\nMainPID=1\n", "")

    monkeypatch.setattr(plugin, "run_command", fake_run_command)

    async def run():
        p = await _make_plugin()
        p._config_path = str(config_path)
        p._version = "test"
        return await p.get_state()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert result["installed"] is True
    assert result["config"] == _example_config()


# --- _check_touchpad_blocked (Phase 4 Plan 2, D-47) ---


def test_check_touchpad_blocked_rc_1_is_true(tmp_path, monkeypatch):
    payload = _make_fake_payload(tmp_path)
    (payload / "patch-inputplumber.py").write_text("#!/usr/bin/env python3\n")
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, str(payload))
    fake = _RecordingRunner(results=[(1, "", "")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    result = asyncio.run(plugin._check_touchpad_blocked("/some/plugin/dir"))
    assert result is True
    assert len(fake.calls) == 1
    argv = fake.calls[0]
    assert argv[-1] == "--check"
    assert argv[0].startswith("/")


def test_check_touchpad_blocked_rc_2_is_true(tmp_path, monkeypatch):
    """WR-04: rc 2 ("ambiguous" -- the drifted-but-still-blocked case
    device/patch-inputplumber.py's --check mode now signals distinctly
    from rc 0) must also flip touchpad_blocked to True. Silently mapping
    this to False was the exact user-facing bug the finding flagged: the
    panel would hide the Fix touchpad banner even though a blocking
    fragment is still detected."""
    payload = _make_fake_payload(tmp_path)
    (payload / "patch-inputplumber.py").write_text("#!/usr/bin/env python3\n")
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, str(payload))
    fake = _RecordingRunner(results=[(2, "", "")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    result = asyncio.run(plugin._check_touchpad_blocked("/some/plugin/dir"))
    assert result is True


def test_check_touchpad_blocked_rc_0_is_false(tmp_path, monkeypatch):
    payload = _make_fake_payload(tmp_path)
    (payload / "patch-inputplumber.py").write_text("#!/usr/bin/env python3\n")
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, str(payload))
    fake = _RecordingRunner(results=[(0, "", "")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    result = asyncio.run(plugin._check_touchpad_blocked("/some/plugin/dir"))
    assert result is False


def test_check_touchpad_blocked_missing_script_is_false_no_call(tmp_path, monkeypatch):
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, str(tmp_path / "does-not-exist"))
    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    result = asyncio.run(plugin._check_touchpad_blocked("/some/plugin/dir"))
    assert result is False
    assert fake.calls == []


# --- get_state carries touchpad_blocked (Phase 4 Plan 2, D-47) ---


def test_get_state_carries_touchpad_blocked_when_not_installed(tmp_path, monkeypatch):
    monkeypatch.setenv(plugin.DAEMON_DIR_ENV, str(tmp_path / "does-not-exist"))
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, str(tmp_path / "no-payload-here"))

    async def fake_run_command(*argv, timeout=None):
        return (0, "ActiveState=inactive\nSubState=dead\nUnitFileState=disabled\nMainPID=0\n", "")

    monkeypatch.setattr(plugin, "run_command", fake_run_command)

    async def run():
        p = await _make_plugin()
        p._config_path = str(tmp_path / "config.json")
        p._version = "test"
        return await p.get_state()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert result["installed"] is False
    assert "touchpad_blocked" in result


# --- fix_touchpad (Phase 4 Plan 2, D-47) ---


def test_fix_touchpad_rc_0_returns_ok_true(tmp_path, monkeypatch):
    payload = _make_fake_payload(tmp_path)
    (payload / "patch-inputplumber.py").write_text("#!/usr/bin/env python3\n")
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, str(payload))
    fake = _RecordingRunner(results=[(0, "", "")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.fix_touchpad()

    result = asyncio.run(run())
    assert result == {"ok": True}


def test_fix_touchpad_rc_1_returns_ok_false_with_stderr(tmp_path, monkeypatch):
    payload = _make_fake_payload(tmp_path)
    (payload / "patch-inputplumber.py").write_text("#!/usr/bin/env python3\n")
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, str(payload))
    fake = _RecordingRunner(results=[(1, "", "patch failed on device")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.fix_touchpad()

    result = asyncio.run(run())
    assert result["ok"] is False
    assert "patch failed on device" in result["error"]


def test_fix_touchpad_rc_2_returns_ok_false_with_clear_ambiguous_message(tmp_path, monkeypatch):
    """WR-01: device/patch-inputplumber.py's write mode now returns rc 2
    (mirroring --check's ambiguous contract) instead of silently
    succeeding when the drifted-format-but-possibly-still-blocked case is
    hit -- nothing is written to the config in that case, so fix_touchpad
    must report ok:False with a clear, non-generic message rather than
    ok:True, otherwise the frontend would toast "Touchpad unblocked" for a
    repair that changed nothing on disk (the exact bug this finding
    flagged)."""
    payload = _make_fake_payload(tmp_path)
    (payload / "patch-inputplumber.py").write_text("#!/usr/bin/env python3\n")
    monkeypatch.setenv(plugin.PAYLOAD_DIR_ENV, str(payload))
    # rc 2, empty stderr -- matches the real script, which only ever
    # prints the ambiguous-case message to stdout, never stderr.
    fake = _RecordingRunner(results=[(2, "ambiguous ...", "")])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.fix_touchpad()

    result = asyncio.run(run())
    assert result["ok"] is False
    assert "drifted" in result["error"]
    assert "manual" in result["error"]
    # Must not fall back to the generic "exited non-zero" message that an
    # empty stderr would otherwise produce.
    assert "exited non-zero" not in result["error"]


# --- uninstall_daemon: full wipe, system tweaks left alone (Phase 4, D-50/D-51) ---


def _set_uninstall_env(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv(plugin.DAEMON_DIR_ENV, str(tmp_path / "daemon"))
    monkeypatch.setenv(plugin.UNIT_FILE_PATH_ENV, str(tmp_path / "frickpad.service"))
    monkeypatch.setenv(plugin.KCMINPUTRC_PATH_ENV, str(tmp_path / "kcminputrc"))


def test_uninstall_daemon_removes_unit_and_daemon_dir_stop_before_disable(tmp_path, monkeypatch):
    _set_uninstall_env(monkeypatch, tmp_path)
    daemon_dir = tmp_path / "daemon"
    (daemon_dir / "frickpad").mkdir(parents=True)
    (daemon_dir / "frickpad" / "glide.py").write_text("# stub\n")
    (daemon_dir / "config.json").write_text(json.dumps(_example_config()))
    unit_path = tmp_path / "frickpad.service"
    unit_path.write_text(DEVICE_SERVICE_PATH.read_text())

    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.uninstall_daemon()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert not daemon_dir.exists()
    assert not unit_path.exists()

    verbs = [call[1] for call in fake.calls]
    assert "stop" in verbs
    assert "disable" in verbs
    assert verbs.index("stop") < verbs.index("disable")


def test_uninstall_daemon_with_nothing_installed_is_a_no_op_success(tmp_path, monkeypatch):
    _set_uninstall_env(monkeypatch, tmp_path)
    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.uninstall_daemon()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert not (tmp_path / "daemon").exists()
    assert not (tmp_path / "frickpad.service").exists()


def test_uninstall_daemon_leaves_kcminputrc_untouched(tmp_path, monkeypatch):
    _set_uninstall_env(monkeypatch, tmp_path)
    kcminputrc = tmp_path / "kcminputrc"
    sentinel = b"[Libinput][26471][26471][frickpad virtual mouse]\nPointerAccelerationProfile=1\n"
    kcminputrc.write_bytes(sentinel)

    fake = _RecordingRunner()
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.uninstall_daemon()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert kcminputrc.read_bytes() == sentinel


def test_uninstall_daemon_unit_command_failure_still_removes_daemon_dir_with_warnings(tmp_path, monkeypatch):
    _set_uninstall_env(monkeypatch, tmp_path)
    daemon_dir = tmp_path / "daemon"
    daemon_dir.mkdir(parents=True)
    (daemon_dir / "config.json").write_text(json.dumps(_example_config()))

    fake = _RecordingRunner(results=[
        (1, "", "stop failed"),
        (1, "", "disable failed"),
    ])
    monkeypatch.setattr(plugin, "_command_runner", fake)

    async def run():
        p = await _make_plugin()
        return await p.uninstall_daemon()

    result = asyncio.run(run())
    assert result["ok"] is True
    assert not daemon_dir.exists()
    assert result["warnings"]


# --- Uninstall is a deliberate, provable no-op (T-02-04-01) ---


def test_uninstall_source_does_not_reference_daemon_assets():
    source = inspect.getsource(plugin.Plugin._uninstall)
    assert plugin.DEFAULT_CONFIG_PATH not in source
    assert "config.json" not in source
    assert plugin.UNIT not in source
    assert "_command_runner" not in source
    assert plugin.DAEMON_DIR not in source
    assert plugin.UNIT_FILE_PATH not in source
    assert "uninstall_daemon" not in source


def test_uninstall_leaves_config_file_untouched(tmp_path):
    target = tmp_path / "config.json"
    original = b'{"untouched": true}'
    target.write_bytes(original)

    async def run():
        p = await _make_plugin()
        p._config_path = str(target)
        await p._uninstall()

    asyncio.run(run())
    assert target.read_bytes() == original
