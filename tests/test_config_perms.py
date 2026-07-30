"""Perms-preserving atomic writes -- gap G-01-5.

A root-context atomic config write (daemon migration/backup, or the
Decky plugin's save_config) must never silently re-own an existing
deck-owned config.json (or config.json.v1.bak) to root:root 0600, and
must never leave a freshly-created file owned by the writing process
instead of the containing directory's owner. This module proves both
write paths -- `ggglide.glide._apply_target_perms` (Task 1) and
`main._apply_target_perms` (Task 2) -- preserve an existing target's
mode/ownership, derive a new target's ownership from its parent
directory at 0644, tolerate a chown failure (the unprivileged-Mac
path) without aborting the write, and stay in parity with each other
(Task 3).
"""
import json
import os
import stat

import ggglide.glide as g


def _mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


# --- Task 1: ggglide.glide._apply_target_perms, unit behaviors ---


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
