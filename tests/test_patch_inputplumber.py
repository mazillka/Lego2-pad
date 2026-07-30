"""Tests for device/patch-inputplumber.py's --check dry-run mode.

device/ is not on pytest.ini's `pythonpath` (only `src plugin` are), so the
module is loaded by file path with importlib rather than a plain import.
The module's CONF/BACKUP constants are monkeypatched at tmp_path locations
for every test -- the real on-device paths (/usr/share/..., root-owned)
must never be touched from this suite.
"""
import importlib.util
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "device" / "patch-inputplumber.py"

_spec = importlib.util.spec_from_file_location("patch_inputplumber", SCRIPT_PATH)
patch_inputplumber = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(patch_inputplumber)


# The real shapes the two regexes in the module target: the commented
# "Block all evdev touchpads" group (blocked: true) plus the separate
# "  - touchpad" target line PATTERN/the second re.subn each remove.
UNPATCHED_FIXTURE = """\
input:
  devices:
  # Block all evdev touchpads
  # some other comment line
  - group: mouse
    blocked: true
    unique: false
    evdev:
      name: .{*Touchpad}.
      phys: something
target:
  - gamepad
  - touchpad
  - keyboard
"""

PATCHED_FIXTURE = """\
input:
  devices:
target:
  - gamepad
  - keyboard
"""

# Same meaning as UNPATCHED_FIXTURE's block entry (touchpad still blocked),
# but with `blocked`/`unique` reordered -- PATTERN requires that exact key
# order, so this format-drifted-but-still-blocking shape yields n_block == 0
# just like a genuinely-already-patched file (WR-04's flagged risk). The
# `- touchpad` target line is deliberately already absent so n_target == 0
# too, reproducing the exact "both counts zero" ambiguity the warning logic
# has to resolve.
DRIFTED_FORMAT_STILL_BLOCKED_FIXTURE = """\
input:
  devices:
  # Block all evdev touchpads
  - group: mouse
    unique: false
    blocked: true
    evdev:
      name: .{*Touchpad}.
      phys: something
target:
  - gamepad
  - keyboard
"""


@pytest.fixture
def conf(tmp_path, monkeypatch):
    """Points the module's CONF at a tmp_path file and BACKUP at a
    sibling tmp_path path, restoring nothing (module-level monkeypatch is
    reverted automatically at test teardown)."""
    def _make(text: str) -> Path:
        p = tmp_path / "50-legion_go_2.yaml"
        p.write_text(text)
        monkeypatch.setattr(patch_inputplumber, "CONF", str(p))
        monkeypatch.setattr(
            patch_inputplumber, "BACKUP", str(tmp_path / "50-legion_go_2.yaml.orig")
        )
        return p

    return _make


class _RecordingSubprocessRun:
    """Records every subprocess.run call it's asked to make. Guards the
    write-path tests so they never reach a real steamos-readonly/systemctl
    call."""

    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append(args[0] if args else kwargs.get("args"))

        class _Result:
            returncode = 0

        return _Result()


@pytest.fixture
def recording_run(monkeypatch):
    fake = _RecordingSubprocessRun()
    monkeypatch.setattr(patch_inputplumber.subprocess, "run", fake)
    return fake


# --- --check mode ---------------------------------------------------------


def test_check_mode_on_unpatched_config_returns_1_and_prints_blocked(
    conf, recording_run, capsys, monkeypatch
):
    conf(UNPATCHED_FIXTURE)
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py", "--check"])
    rc = patch_inputplumber.main()
    assert rc == 1
    assert "blocked" in capsys.readouterr().out
    assert recording_run.calls == []


def test_check_mode_on_patched_config_returns_0_and_prints_patched(
    conf, recording_run, capsys, monkeypatch
):
    conf(PATCHED_FIXTURE)
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py", "--check"])
    rc = patch_inputplumber.main()
    assert rc == 0
    assert "patched" in capsys.readouterr().out
    assert recording_run.calls == []


def test_check_mode_leaves_fixture_bytes_unchanged_and_creates_no_backup(
    conf, recording_run, monkeypatch
):
    path = conf(UNPATCHED_FIXTURE)
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py", "--check"])
    original = path.read_bytes()
    patch_inputplumber.main()
    assert path.read_bytes() == original
    assert not Path(patch_inputplumber.BACKUP).exists()


def test_check_mode_records_zero_subprocess_calls(conf, recording_run, monkeypatch):
    conf(UNPATCHED_FIXTURE)
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py", "--check"])
    patch_inputplumber.main()
    assert recording_run.calls == []


def test_check_mode_on_drifted_format_still_blocked_prints_distinct_warning(
    conf, recording_run, capsys, monkeypatch
):
    """WR-04: PATTERN not recognizing a reformatted-but-still-blocking entry
    must be logged distinctly from a genuinely-already-patched file, AND
    must surface as a distinct rc (2, "ambiguous") -- not the same rc (0)
    as a confirmed patch -- so device-side callers
    (plugin/main.py's _check_touchpad_blocked) can fail toward showing the
    repair banner instead of silently treating this as "patched"."""
    conf(DRIFTED_FORMAT_STILL_BLOCKED_FIXTURE)
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py", "--check"])
    rc = patch_inputplumber.main()
    out = capsys.readouterr().out
    assert rc == 2
    assert "ambiguous" in out
    assert "WARNING" in out
    assert "format may have drifted" in out
    assert recording_run.calls == []


def test_check_mode_missing_conf_returns_0_and_prints_absent(
    tmp_path, monkeypatch, recording_run, capsys
):
    monkeypatch.setattr(patch_inputplumber, "CONF", str(tmp_path / "does-not-exist.yaml"))
    monkeypatch.setattr(
        patch_inputplumber, "BACKUP", str(tmp_path / "does-not-exist.yaml.orig")
    )
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py", "--check"])
    rc = patch_inputplumber.main()
    assert rc == 0
    assert "absent" in capsys.readouterr().out
    assert recording_run.calls == []


# --- write path (no --check) ----------------------------------------------


def test_write_path_missing_conf_returns_0_without_raising(tmp_path, monkeypatch, recording_run):
    monkeypatch.setattr(patch_inputplumber, "CONF", str(tmp_path / "does-not-exist.yaml"))
    monkeypatch.setattr(
        patch_inputplumber, "BACKUP", str(tmp_path / "does-not-exist.yaml.orig")
    )
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py"])
    rc = patch_inputplumber.main()
    assert rc == 0
    assert recording_run.calls == []


def test_write_path_on_unpatched_config_patches_and_restarts(
    conf, recording_run, monkeypatch
):
    path = conf(UNPATCHED_FIXTURE)
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py"])
    rc = patch_inputplumber.main()
    assert rc == 0
    assert "  - touchpad" not in path.read_text()
    assert "blocked: true" not in path.read_text()
    assert Path(patch_inputplumber.BACKUP).exists()
    assert ["steamos-readonly", "disable"] in recording_run.calls
    assert ["steamos-readonly", "enable"] in recording_run.calls
    assert ["systemctl", "restart", "inputplumber"] in recording_run.calls


def test_write_path_on_already_patched_config_is_a_noop(conf, recording_run, monkeypatch):
    path = conf(PATCHED_FIXTURE)
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py"])
    original = path.read_bytes()
    rc = patch_inputplumber.main()
    assert rc == 0
    assert path.read_bytes() == original
    assert recording_run.calls == []


def test_write_path_on_drifted_format_still_blocked_returns_2_and_writes_nothing(
    conf, recording_run, capsys, monkeypatch
):
    """WR-01: the write path's ambiguous no-op must signal a distinct rc
    (2, mirroring --check's contract) rather than silently returning 0 --
    plugin/main.py's _run_inputplumber_patch depends on this rc to avoid
    reporting fix_touchpad as a successful repair when nothing was
    actually written."""
    path = conf(DRIFTED_FORMAT_STILL_BLOCKED_FIXTURE)
    monkeypatch.setattr(patch_inputplumber.sys, "argv", ["patch-inputplumber.py"])
    original = path.read_bytes()
    rc = patch_inputplumber.main()
    out = capsys.readouterr().out
    assert rc == 2
    assert path.read_bytes() == original
    assert not Path(patch_inputplumber.BACKUP).exists()
    assert recording_run.calls == []
    assert "ambiguous" in out
    assert "WARNING" in out
    assert "format may have drifted" in out


# --- compute_patch (pure helper) -------------------------------------------


def test_compute_patch_on_unpatched_fixture_reports_both_counts():
    out, n_block, n_target = patch_inputplumber.compute_patch(UNPATCHED_FIXTURE)
    assert n_block == 1
    assert n_target == 1
    assert "blocked: true" not in out
    assert "  - touchpad" not in out


def test_compute_patch_on_patched_fixture_reports_zero_counts():
    out, n_block, n_target = patch_inputplumber.compute_patch(PATCHED_FIXTURE)
    assert n_block == 0
    assert n_target == 0
    assert out == PATCHED_FIXTURE


def test_compute_patch_on_drifted_format_also_reports_zero_counts():
    """Confirms the drifted fixture actually reproduces PATTERN's
    false-negative failure mode (n_block == 0) rather than accidentally
    still matching -- the premise WR-04's warning logic depends on."""
    out, n_block, n_target = patch_inputplumber.compute_patch(
        DRIFTED_FORMAT_STILL_BLOCKED_FIXTURE
    )
    assert n_block == 0
    assert n_target == 0
    assert out == DRIFTED_FORMAT_STILL_BLOCKED_FIXTURE


# --- _looks_still_blocked_but_unrecognized (WR-04) -------------------------


def test_looks_still_blocked_but_unrecognized_false_on_genuinely_patched():
    assert patch_inputplumber._looks_still_blocked_but_unrecognized(PATCHED_FIXTURE) is False


def test_looks_still_blocked_but_unrecognized_true_on_unpatched():
    assert patch_inputplumber._looks_still_blocked_but_unrecognized(UNPATCHED_FIXTURE) is True


def test_looks_still_blocked_but_unrecognized_true_on_drifted_format():
    assert patch_inputplumber._looks_still_blocked_but_unrecognized(
        DRIFTED_FORMAT_STILL_BLOCKED_FIXTURE
    ) is True
