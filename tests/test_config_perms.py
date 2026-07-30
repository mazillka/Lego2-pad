"""Perms-preserving atomic writes -- gap G-01-5.

A root-context atomic config write (daemon migration/backup, or the
Decky plugin's save_config) must never silently re-own an existing
deck-owned config.json (or config.json.v1.bak) to root:root 0600, and
must never leave a freshly-created file owned by the writing process
instead of the containing directory's owner. This module proves both
write paths -- `frickpad.glide._apply_target_perms` (Task 1) and
`main._apply_target_perms` (Task 2) -- preserve an existing target's
mode/ownership, derive a new target's ownership from its parent
directory at 0644, tolerate a chown failure (the unprivileged-Mac
path) without aborting the write, and stay in parity with each other
(Task 3).
"""
import json
import os
import stat

import pytest

import frickpad.glide as g
import main as plugin  # plugin/main.py, importable via pytest.ini's pythonpath


def _mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


# --- Task 1: frickpad.glide._apply_target_perms, unit behaviors ---


def test_apply_target_perms_target_exists_0644_keeps_temp_at_0644(tmp_path):
    target = tmp_path / "config.json"
    target.write_text("{}")
    target.chmod(0o644)
    tmp = tmp_path / ".tmp-0644"
    tmp.write_text("{}")
    tmp.chmod(0o600)  # simulate mkstemp's default

    g._apply_target_perms(str(tmp), str(target))

    assert _mode(tmp) == 0o644


def test_apply_target_perms_target_exists_0600_preserves_0600_not_hardcoded_0644(tmp_path):
    target = tmp_path / "config.json"
    target.write_text("{}")
    target.chmod(0o600)
    tmp = tmp_path / ".tmp-0600"
    tmp.write_text("{}")
    tmp.chmod(0o644)  # start from the opposite of what we expect to prove

    g._apply_target_perms(str(tmp), str(target))

    assert _mode(tmp) == 0o600


def test_apply_target_perms_target_exists_chown_called_with_targets_uid_gid(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    target.write_text("{}")
    tmp = tmp_path / ".tmp"
    tmp.write_text("{}")

    calls = []
    monkeypatch.setattr(os, "chown", lambda path, uid, gid: calls.append((path, uid, gid)))

    g._apply_target_perms(str(tmp), str(target))

    st = os.stat(target)
    assert calls == [(str(tmp), st.st_uid, st.st_gid)]


def test_apply_target_perms_target_absent_ends_at_0644(tmp_path):
    target = tmp_path / "config.json"  # never created
    tmp = tmp_path / ".tmp-absent"
    tmp.write_text("{}")
    tmp.chmod(0o600)

    g._apply_target_perms(str(tmp), str(target))

    assert _mode(tmp) == 0o644


def test_apply_target_perms_target_absent_chown_called_with_parent_dir_uid_gid(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    tmp = tmp_path / ".tmp-absent2"
    tmp.write_text("{}")

    calls = []
    monkeypatch.setattr(os, "chown", lambda path, uid, gid: calls.append((path, uid, gid)))

    g._apply_target_perms(str(tmp), str(target))

    dir_st = os.stat(tmp_path)
    assert calls == [(str(tmp), dir_st.st_uid, dir_st.st_gid)]


def test_apply_target_perms_chown_permission_error_is_swallowed_mode_still_applied(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    target.write_text("{}")
    target.chmod(0o644)
    tmp = tmp_path / ".tmp-denied"
    tmp.write_text("{}")
    tmp.chmod(0o600)

    def _raise(*a, **kw):
        raise PermissionError("no perm on the Mac test box")

    monkeypatch.setattr(os, "chown", _raise)

    g._apply_target_perms(str(tmp), str(target))  # must not raise

    assert _mode(tmp) == 0o644


def test_apply_target_perms_chown_non_permission_oserror_is_also_swallowed(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    target.write_text("{}")
    tmp = tmp_path / ".tmp-oserror"
    tmp.write_text("{}")

    def _raise(*a, **kw):
        raise OSError("some other failure")

    monkeypatch.setattr(os, "chown", _raise)

    g._apply_target_perms(str(tmp), str(target))  # must not raise


# --- Task 1: end-to-end v1 -> v2 migration in a tmp dir ---


def _v1_document():
    return {
        "flick_threshold": 2500,
        "friction": 3.0,
        "speed_scale": 0.85,
        "tick": 0.01,
    }


def test_migration_preserves_preexisting_0644_config_mode(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps(_v1_document()))
    p.chmod(0o644)

    g.migrate_v1_to_v2(_v1_document(), str(p))

    assert _mode(p) == 0o644


def test_migration_preserves_preexisting_0664_config_mode_not_assumed_0644(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps(_v1_document()))
    p.chmod(0o664)

    g.migrate_v1_to_v2(_v1_document(), str(p))

    assert _mode(p) == 0o664


def test_migration_backup_file_lands_at_0644_not_mkstemps_0600(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps(_v1_document()))
    p.chmod(0o644)

    g.migrate_v1_to_v2(_v1_document(), str(p))

    backup = tmp_path / "config.json.v1.bak"
    assert backup.exists()
    assert _mode(backup) == 0o644


def test_migration_output_still_valid_json_and_loadable_after_perms_change(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps(_v1_document()))
    p.chmod(0o644)

    v2 = g.migrate_v1_to_v2(_v1_document(), str(p))

    on_disk = json.loads(p.read_text())
    assert on_disk == v2
    cfg = g.AppConfig.load(str(p))
    assert cfg.version == 2
    assert cfg.presets["custom1"].flick_threshold == 2500
    assert cfg.presets["custom1"].friction == 3.0
    assert cfg.presets["custom1"].speed_scale == 0.85


# --- Task 2: plugin's atomic_write_json target-absent hole ---


def _example_config():
    return {
        "version": 2,
        "active_preset": "custom1",
        "mode_presets": {"desktop": None, "gamescope": None},
        "presets": {
            "custom1": {
                "label": "Migrated", "flick_threshold": 2500, "friction": 3.0,
                "speed_scale": 0.85, "stop_speed": 40.0, "max_speed": 4000.0,
                "curve": 1.0, "tap_click_in_gamescope": True,
            },
            "custom2": {
                "label": "Custom 2", "flick_threshold": 1800, "friction": 6.0,
                "speed_scale": 1.0, "stop_speed": 40.0, "max_speed": 4000.0,
                "curve": 1.0, "tap_click_in_gamescope": True,
            },
            "custom3": {
                "label": "Custom 3", "flick_threshold": 1800, "friction": 6.0,
                "speed_scale": 1.0, "stop_speed": 40.0, "max_speed": 4000.0,
                "curve": 1.0, "tap_click_in_gamescope": True,
            },
        },
    }


def test_plugin_atomic_write_json_existing_0644_target_unchanged(tmp_path):
    target = tmp_path / "config.json"
    target.write_text(json.dumps(_example_config()))
    target.chmod(0o644)

    plugin.atomic_write_json(str(target), _example_config())

    assert _mode(target) == 0o644


def test_plugin_atomic_write_json_existing_0600_target_stays_0600(tmp_path):
    target = tmp_path / "config.json"
    target.write_text(json.dumps(_example_config()))
    target.chmod(0o600)

    plugin.atomic_write_json(str(target), _example_config())

    assert _mode(target) == 0o600


def test_plugin_atomic_write_json_target_absent_created_at_0644(tmp_path):
    target = tmp_path / "config.json"  # does not exist yet

    plugin.atomic_write_json(str(target), _example_config())

    assert _mode(target) == 0o644


def test_plugin_atomic_write_json_target_absent_chown_derived_from_parent_dir(tmp_path, monkeypatch):
    target = tmp_path / "config.json"

    calls = []
    real_chown = os.chown

    def _recording_chown(path, uid, gid):
        calls.append((path, uid, gid))
        # Best-effort call; tolerate failure the same way production does.
        try:
            real_chown(path, uid, gid)
        except OSError:
            pass

    monkeypatch.setattr(os, "chown", _recording_chown)

    plugin.atomic_write_json(str(target), _example_config())

    dir_st = os.stat(tmp_path)
    assert len(calls) == 1
    _, uid, gid = calls[0]
    assert (uid, gid) == (dir_st.st_uid, dir_st.st_gid)


def test_plugin_atomic_write_json_chown_permission_error_still_produces_valid_file(tmp_path, monkeypatch):
    target = tmp_path / "config.json"  # target-absent branch

    def _raise(*a, **kw):
        raise PermissionError("unprivileged")

    monkeypatch.setattr(os, "chown", _raise)

    data = _example_config()
    plugin.atomic_write_json(str(target), data)

    assert json.loads(target.read_text()) == data
    assert _mode(target) == 0o644


# --- Task 3: parity between the two duplicated implementations ---
#
# frickpad.glide._apply_target_perms and main._apply_target_perms are
# deliberate duplicates living in two separately-deployed trees that
# cannot import each other (the daemon ships as src/frickpad/, the
# plugin ships to ~/homebrew/plugins/frickpad/). This table drives both
# through the same scenarios and asserts identical observable outcomes
# (resulting mode, os.chown call arguments) -- not source text, which
# would fail on harmless comment/docstring differences -- so a future
# edit to one that changes behavior fails here loudly.

_IMPLS = pytest.mark.parametrize(
    "apply_perms",
    [g._apply_target_perms, plugin._apply_target_perms],
    ids=["frickpad.glide", "plugin.main"],
)


@_IMPLS
def test_parity_target_exists_0644_stays_0644(tmp_path, apply_perms):
    target = tmp_path / "config.json"
    target.write_text("{}")
    target.chmod(0o644)
    tmp = tmp_path / ".tmp"
    tmp.write_text("{}")
    tmp.chmod(0o600)

    apply_perms(str(tmp), str(target))

    assert _mode(tmp) == 0o644


@_IMPLS
def test_parity_target_exists_0600_preserved(tmp_path, apply_perms):
    target = tmp_path / "config.json"
    target.write_text("{}")
    target.chmod(0o600)
    tmp = tmp_path / ".tmp"
    tmp.write_text("{}")
    tmp.chmod(0o644)

    apply_perms(str(tmp), str(target))

    assert _mode(tmp) == 0o600


@_IMPLS
def test_parity_target_absent_ends_at_0644(tmp_path, apply_perms):
    target = tmp_path / "config.json"  # absent
    tmp = tmp_path / ".tmp"
    tmp.write_text("{}")
    tmp.chmod(0o600)

    apply_perms(str(tmp), str(target))

    assert _mode(tmp) == 0o644


@_IMPLS
def test_parity_target_absent_chown_uses_parent_dir_uid_gid(tmp_path, apply_perms, monkeypatch):
    target = tmp_path / "config.json"  # absent
    tmp = tmp_path / ".tmp"
    tmp.write_text("{}")

    calls = []
    monkeypatch.setattr(os, "chown", lambda path, uid, gid: calls.append((path, uid, gid)))

    apply_perms(str(tmp), str(target))

    dir_st = os.stat(tmp_path)
    assert calls == [(str(tmp), dir_st.st_uid, dir_st.st_gid)]


@_IMPLS
def test_parity_target_exists_chown_uses_targets_uid_gid(tmp_path, apply_perms, monkeypatch):
    target = tmp_path / "config.json"
    target.write_text("{}")
    tmp = tmp_path / ".tmp"
    tmp.write_text("{}")

    calls = []
    monkeypatch.setattr(os, "chown", lambda path, uid, gid: calls.append((path, uid, gid)))

    apply_perms(str(tmp), str(target))

    st = os.stat(target)
    assert calls == [(str(tmp), st.st_uid, st.st_gid)]


@_IMPLS
def test_parity_chown_denied_does_not_raise_and_mode_still_applied(tmp_path, apply_perms, monkeypatch):
    target = tmp_path / "config.json"
    target.write_text("{}")
    target.chmod(0o644)
    tmp = tmp_path / ".tmp"
    tmp.write_text("{}")
    tmp.chmod(0o600)

    monkeypatch.setattr(os, "chown", lambda *a, **kw: (_ for _ in ()).throw(PermissionError()))

    apply_perms(str(tmp), str(target))  # must not raise

    assert _mode(tmp) == 0o644
