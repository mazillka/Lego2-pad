"""frickpad Decky plugin backend: thin remote for the frickpad systemd daemon.

Exposes exactly 3 RPC verbs to the frontend over decky-loader's WS RPC
transport:

  get_state()             -- read-only, lock-free: real systemd status +
                              the current config.json document + the
                              build's stamped version string, in one call.
  toggle_service(on)       -- start+enable / stop+disable frickpad.service.
  save_config(config)      -- atomic write of the full v2 config document,
                              then SIGHUP so the daemon reloads it.

The plugin never talks to the daemon process directly -- only through
`systemctl` (process control) and the shared config.json file (data). The
daemon remains the sole schema-validation authority; this backend does
structural checks only (D-16). No state is cached between calls: every
`get_state()` reads systemd and the config file fresh (BCK-02).

This module is stdlib-only (no pip, no requirements.txt -- SteamOS's root
filesystem is immutable and has no compiler). Every pure function below
(config_path, read_version, parse_show_output, service_state_from_props,
read_config, run_command, get_service_status) is importable without the
`decky` module so pytest can exercise it on the Mac (D-26); only the
`Plugin` class touches `decky`.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import tempfile

try:
    import decky
except ImportError:  # pragma: no cover -- absent when running under pytest on the Mac
    decky = None

log = logging.getLogger("frickpad-plugin")


def _log_info(msg: str) -> None:
    if decky is not None:
        decky.logger.info(msg)
    else:
        log.info(msg)


def _log_error(msg: str) -> None:
    if decky is not None:
        decky.logger.error(msg)
    else:
        log.error(msg)


def _log_debug(msg: str, *args) -> None:
    if decky is not None:
        decky.logger.debug(msg % args if args else msg)
    else:
        log.debug(msg, *args)


# --- Module constants -------------------------------------------------

SYSTEMCTL = "/usr/bin/systemctl"
UNIT = "frickpad"
SANITIZED_ENV = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C"}
SUBPROCESS_TIMEOUT = 5.0

CONFIG_PATH_ENV = "FRICKPAD_CONFIG_PATH"
DEFAULT_CONFIG_PATH = "/home/deck/frickpad/config.json"  # D-25

VERSION_FILENAME = "version.txt"

# Fixed, stable preset ids -- mirrors src/frickpad/glide.py's PRESET_IDS
# exactly (D-26's sync test keeps the two copies honest). Duplicated as
# data, not imported: the plugin ships as a separate directory tree on
# the device and cannot import the daemon package.
PRESET_IDS = ("default", "custom1", "custom2", "custom3")

# Mirrors src/frickpad/glide.py's DEFAULT_PRESET module constant field by
# field. Kept in sync by tests/test_plugin_backend.py's
# test_plugin_constants_match_daemon_constants.
DEFAULT_PRESET = {
    "label": "Default",
    "flick_threshold": 1000.0,
    "friction": 3.0,
    "speed_scale": 0.15,
    "curve": 1.0,
    "stop_speed": 30.0,
    "max_speed": 8000.0,
    "tap_click_in_gamescope": True,
}

# Preset ids that may appear as a *slot key* inside presets{} -- i.e. all
# fixed ids except "default", which is never a writable slot (D-02/D-18).
CUSTOM_PRESET_IDS = ("custom1", "custom2", "custom3")

# Recognized top-level keys of a v2 config document. Used only for a
# benign informational log line on save_config (mirroring the daemon's
# own lenient "unknown key ignored" logging) -- NEVER to reject a
# document. Rejecting an unrecognized top-level key here would make the
# plugin stricter than frickpad.glide.AppConfig.load, which drops one with
# a log line rather than failing the load.
KNOWN_TOP_LEVEL_KEYS = (
    "version", "active_preset", "mode_presets", "presets",
    "tick", "device_filter", "grab_in_gamescope",
    "tap_max_duration", "tap_max_distance",
)

# --- Install/uninstall constants (Phase 4, D-46/D-50) -------------------
#
# Same env-override-with-hardcoded-default pattern as CONFIG_PATH_ENV /
# DEFAULT_CONFIG_PATH above -- every deletion, copy and write target used
# by install_daemon/uninstall_daemon traces back to one of these, never to
# a value that arrives as an RPC argument (04-RESEARCH.md Pitfall 4).

DAEMON_DIR_ENV = "FRICKPAD_DAEMON_DIR"
DAEMON_DIR = "/home/deck/frickpad"

UNIT_FILE_PATH_ENV = "FRICKPAD_UNIT_FILE"
UNIT_FILE_PATH = "/etc/systemd/system/frickpad.service"

# Resolved against the plugin directory at call time (see payload_dir()),
# so the default has no leading slash -- it is a subdirectory, not an
# absolute path.
PAYLOAD_DIR_ENV = "FRICKPAD_PAYLOAD_DIR"
PAYLOAD_SUBDIR = "defaults/daemon"

KWRITECONFIG6 = "/usr/bin/kwriteconfig6"

KCMINPUTRC_PATH_ENV = "FRICKPAD_KCMINPUTRC_PATH"
KCMINPUTRC_PATH = "/home/deck/.config/kcminputrc"

# --- InputPlumber patch constants (Phase 4 Plan 2, D-46/D-47) -----------
#
# install_daemon's sixth step and fix_touchpad invoke the same vendored
# patch script via these two constants, so the install path and the
# repair path can never diverge (04-02-PLAN.md key_links).

PYTHON3 = "/usr/bin/python3"

# The write path disables/re-enables steamos-readonly and restarts
# inputplumber -- all comfortably exceed SUBPROCESS_TIMEOUT's 5s, so this
# mirrors INSTALL_TIMEOUT's longer, still-bounded budget.
PATCH_TIMEOUT = 60.0

# `enable --now` starts a real service (and stop/disable/daemon-reload are
# no faster) -- SUBPROCESS_TIMEOUT's 5s is too tight for these, so
# install/uninstall use their own longer budget (still bounded, never
# unbounded).
INSTALL_TIMEOUT = 30.0

# The daemon's uinput virtual mouse identity (src/frickpad/uinput.py's
# defaults) -- keys the KDE per-device flat pointer-acceleration profile.
# 26471 decimal == 0x6767, used for both the vendor and product group.
KDE_MOUSE_VENDOR_PRODUCT = "26471"
KDE_MOUSE_NAME = "frickpad virtual mouse"


# --- Pure functions (no decky, no self) --------------------------------


def config_path() -> str:
    """Resolve the config.json path: env override, else the daemon's
    hardcoded on-device path (D-25)."""
    return os.environ.get(CONFIG_PATH_ENV, DEFAULT_CONFIG_PATH)


def daemon_dir() -> str:
    """Resolve the daemon's on-device directory: env override, else the
    hardcoded default (D-46/D-50). The only signal get_state uses to
    distinguish "never installed" from "installed but stopped"
    (04-RESEARCH.md Pitfall 3)."""
    return os.environ.get(DAEMON_DIR_ENV, DAEMON_DIR)


def unit_file_path() -> str:
    """Resolve frickpad.service's on-device path: env override, else the
    hardcoded default. install_daemon/uninstall_daemon's only unit-file
    target -- never a value composed from RPC input."""
    return os.environ.get(UNIT_FILE_PATH_ENV, UNIT_FILE_PATH)


def kcminputrc_path() -> str:
    """Resolve the KDE kcminputrc path the flat-profile step writes to:
    env override, else the hardcoded on-device default."""
    return os.environ.get(KCMINPUTRC_PATH_ENV, KCMINPUTRC_PATH)


def payload_dir(plugin_dir: str) -> str:
    """Resolve the vendored daemon payload's directory: env override, else
    PAYLOAD_SUBDIR resolved against `plugin_dir` -- the same relative path
    build-payload.sh generates, deploy-plugin.sh rsyncs, and
    package-release.sh stages into the release ZIP."""
    override = os.environ.get(PAYLOAD_DIR_ENV)
    if override:
        return override
    return os.path.join(plugin_dir, PAYLOAD_SUBDIR)


def read_version(plugin_dir: str) -> str:
    """Return the stripped contents of version.txt in plugin_dir, or the
    literal "unknown" if the file is absent -- never raises."""
    path = os.path.join(plugin_dir, VERSION_FILENAME)
    try:
        with open(path) as f:
            return f.read().strip()
    except FileNotFoundError:
        return "unknown"


def parse_show_output(text: str) -> dict:
    """Parse one `PropertyName=value` line per line (systemctl show -p
    output) into a dict. Lines with no `=` are skipped; a value
    containing `=` keeps everything after the first separator."""
    result = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        result[key] = value
    return result


def service_state_from_props(props: dict) -> dict:
    """Map systemctl show -p properties to the fixed D-11 service shape:
    {"active": bool, "enabled": bool, "pid": int}. Never raises -- a
    missing or non-numeric MainPID resolves to pid: 0."""
    active = props.get("ActiveState") == "active"
    enabled = props.get("UnitFileState") == "enabled"
    try:
        pid = int(props.get("MainPID", "0"))
    except (TypeError, ValueError):
        pid = 0
    return {"active": active, "enabled": enabled, "pid": pid}


def read_config(path: str) -> dict:
    """Read and parse the config.json document unmodified. Raises
    FileNotFoundError if path is missing, json.JSONDecodeError if the
    contents are malformed -- callers (RPC verbs) catch these."""
    with open(path) as f:
        return json.load(f)


def _apply_target_perms(tmp: str, target: str) -> None:
    """Make `tmp` (a not-yet-replaced temp file) match the mode and
    ownership `target` will be expected to have once `os.replace(tmp,
    target)` lands -- applied BEFORE the replace so the file is never
    observable through its final path with the wrong owner or mode
    (gap G-01-5). Mirrors frickpad.glide._apply_target_perms (D-15):
    same signature, same branch structure, same tolerance of a failing
    chown -- the two cannot share a module since the daemon and the
    Decky plugin are separately deployed trees.

    If `target` exists, `tmp` is chmod'd to its exact mode (masked to
    the permission bits) and chown'd to its uid/gid -- preservation,
    never a hardcoded default, so an owner who deliberately narrowed
    config.json to 0600 keeps that. If `target` does not exist yet,
    `tmp` gets mode 0644 and the uid/gid of `target`'s containing
    directory, so a file created fresh by this root-flagged plugin
    still ends up owned by the directory's (deck) owner rather than
    root.

    The chown call is best-effort: any OSError (PermissionError when
    running unprivileged, as in the test suite) is swallowed so the
    write still completes with the correct mode."""
    try:
        st = os.stat(target)
    except FileNotFoundError:
        directory = os.path.dirname(os.path.abspath(target)) or "."
        dir_st = os.stat(directory)
        os.chmod(tmp, 0o644)
        try:
            os.chown(tmp, dir_st.st_uid, dir_st.st_gid)
        except OSError:
            pass
    else:
        os.chmod(tmp, st.st_mode & 0o777)
        try:
            os.chown(tmp, st.st_uid, st.st_gid)
        except OSError:
            pass


def atomic_write_json(path: str, data: dict) -> None:
    """Same-directory tempfile.mkstemp + os.replace, mirroring
    migrate_v1_to_v2's _atomic_write helper in src/frickpad/glide.py
    (D-15). The same-directory placement is load-bearing: os.replace is
    only atomic within one filesystem, so a temp file in the system temp
    dir would silently drop the guarantee. On any exception the temp file
    is unlinked (ignoring OSError) before re-raising -- the target is
    never touched unless the whole write succeeded.

    Preserves the target's existing mode and ownership across the
    replace (WR-04, gap G-01-5) via `_apply_target_perms`: mkstemp
    always creates its temp file as 0600 owned by the calling process,
    so without this the replaced file would silently narrow to
    root-only 0600 on every save -- the plugin backend runs with the
    "root" flag, so this broke `deck`'s ability to read config.json for
    on-device troubleshooting. If the target does not yet exist, mode
    defaults to 0644 and ownership is derived from the target's
    containing directory (gap G-01-5's remaining hole: previously
    ownership was left as whatever mkstemp already set, i.e. root). A
    chown failure (e.g. running unprivileged, as in the test suite) is
    swallowed -- best-effort only, never fatal to the write itself."""
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".frickpad-plugin-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        _apply_target_perms(tmp, path)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def validate_structural(config) -> str | None:
    """Structural-only check (D-16): shape and known-id membership,
    never numeric ranges. Returns None when acceptable, else a human-
    readable sentence naming the problem. frickpad.glide.AppConfig.load
    stays the single authority on whether a *value* is acceptable -- this
    function must never refuse a document the daemon would take, and
    never duplicates the daemon's numeric range table."""
    if not isinstance(config, dict):
        return f"config must be a JSON object, got {type(config).__name__}"

    unknown_top = sorted(set(config) - set(KNOWN_TOP_LEVEL_KEYS))
    if unknown_top:
        _log_info(
            "save_config received unrecognized top-level key(s) %r -- "
            "passed through unchanged; the daemon drops these the "
            "same way on its own reload" % (unknown_top,)
        )

    version = config.get("version")
    # bool is a subclass of int (True == 1) -- reject it explicitly before
    # the equality check or "version": true would silently pass as 2's
    # neighbour instead of being refused (mirrors AppConfig.load's own
    # guard against the same footgun).
    if isinstance(version, bool) or version != 2:
        return f"config.version must be the integer 2, got {version!r}"

    active_preset = config.get("active_preset")
    if active_preset not in PRESET_IDS:
        return f"unknown active_preset: {active_preset!r}"

    mode_presets = config.get("mode_presets")
    if mode_presets is not None:
        if not isinstance(mode_presets, dict):
            return f"mode_presets must be an object, got {type(mode_presets).__name__}"
        for mode in ("desktop", "gamescope"):
            if mode not in mode_presets:
                continue
            value = mode_presets[mode]
            if value is not None and value not in PRESET_IDS:
                return f"unknown mode_presets.{mode}: {value!r}"

    presets = config.get("presets")
    if presets is not None:
        if not isinstance(presets, dict):
            return f"presets must be an object, got {type(presets).__name__}"
        unknown_slots = sorted(set(presets) - set(PRESET_IDS))
        if unknown_slots:
            return f"unknown preset id(s) in presets: {unknown_slots!r}"
        for slot, value in presets.items():
            if not isinstance(value, dict):
                return f"presets.{slot} must be an object, got {type(value).__name__}"

    return None


def default_preset_violation(config: dict) -> str | None:
    """D-18: an incoming presets.default that differs from the canonical
    DEFAULT_PRESET constant aborts the whole save with an error string --
    never a silent strip. Returns None when presets.default is absent or
    matches the constant field for field. Assumes validate_structural has
    already confirmed presets.default (if present) is a dict."""
    presets = config.get("presets") or {}
    incoming = presets.get("default")
    if incoming is None:
        return None
    for field_name, value in DEFAULT_PRESET.items():
        if incoming.get(field_name) != value:
            return (
                "the 'default' preset cannot be modified -- "
                f"field {field_name!r} differs from the built-in default"
            )
    return None


# --- Install-step helpers (sync, filesystem-only) ------------------------
#
# Small, individually testable functions rather than one large install_daemon
# body (04-RESEARCH.md "Key insight"). Every deletion/copy/write target
# traces back to a daemon_dir()/unit_file_path()/payload_dir() resolver,
# never to a value composed from RPC input (Pitfall 4).


def _ensure_daemon_dir() -> None:
    """Create daemon_dir() (idempotent) and chown it to the uid/gid of its
    *parent* directory, mirroring _apply_target_perms's derive-from-parent
    rule (gap G-01-5 precedent) so a root-flagged install still yields a
    deck-owned tree. Best-effort chown: any OSError (e.g. running
    unprivileged, as in the test suite) is swallowed."""
    target = daemon_dir()
    os.makedirs(target, exist_ok=True)
    parent = os.path.dirname(os.path.abspath(target)) or "."
    try:
        dir_st = os.stat(parent)
        os.chown(target, dir_st.st_uid, dir_st.st_gid)
    except OSError:
        pass


def _chown_tree(path: str, uid: int, gid: int) -> None:
    """Recursively chown `path` (and everything beneath it, if it is a
    directory) to uid/gid, swallowing OSError exactly as
    _apply_target_perms does so the suite passes unprivileged."""
    try:
        os.chown(path, uid, gid)
    except OSError:
        pass
    if not os.path.isdir(path):
        return
    for root, dirs, files in os.walk(path):
        for name in dirs + files:
            try:
                os.chown(os.path.join(root, name), uid, gid)
            except OSError:
                pass


def _copy_payload_package(payload: str, target: str) -> None:
    """Place the payload's frickpad/ package under the daemon dir by
    replacing `<target>/frickpad` wholesale, then chown the resulting tree
    to `target`'s own owner (already established by _ensure_daemon_dir).

    `dst` is removed first (WR-03) rather than merged into via
    `copytree(..., dirs_exist_ok=True)`: a merge-copy never deletes a file
    present in `dst` but absent from a newer `src`, so a module renamed or
    removed in a later release would survive under `dst` forever across
    repeated "Install daemon" presses. This is safe against the
    re-press-must-never-destroy-tuning contract because `config.json` lives
    in `target` directly -- one level up from `dst` -- and is never touched
    by this function either way."""
    src = os.path.join(payload, "frickpad")
    dst = os.path.join(target, "frickpad")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    try:
        target_st = os.stat(target)
    except OSError:
        return
    _chown_tree(dst, target_st.st_uid, target_st.st_gid)


def _seed_default_config(payload: str, target: str) -> bool:
    """Write the payload's config.default.json to <target>/config.json via
    the existing atomic_write_json, but ONLY when the target config.json
    does not already exist -- a re-press of Install must never destroy
    existing tuning. Returns whether it wrote."""
    config_target = os.path.join(target, "config.json")
    if os.path.exists(config_target):
        return False
    with open(os.path.join(payload, "config.default.json")) as f:
        data = json.load(f)
    atomic_write_json(config_target, data)
    return True


def _install_unit(payload: str, unit_path: str) -> None:
    """Copy the payload's frickpad.service to `unit_path` and chmod it
    0644."""
    shutil.copy(os.path.join(payload, "frickpad.service"), unit_path)
    os.chmod(unit_path, 0o644)


# --- Async helpers -------------------------------------------------------


async def run_command(*argv: str, timeout: float = SUBPROCESS_TIMEOUT) -> tuple[int, str, str]:
    """Run argv as a list-form subprocess (no shell interpretation ever
    enabled), with a sanitized env and a bounded timeout (D-23). On
    timeout, kills the child and returns a non-zero code with a stderr
    string naming the timeout -- never leaves the child running.

    Also kills the child on `asyncio.CancelledError` (WR-01): if the outer
    `_run_command_with_timeout` circuit breaker ever cancels this call --
    e.g. because a rebound `_command_runner` bypassed this function's own
    timeout entirely -- the child must still be reaped here before the
    cancellation propagates, rather than leaking an orphaned root-owned
    process."""
    proc = await asyncio.create_subprocess_exec(
        *argv,
        env=SANITIZED_ENV,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.CancelledError:
        proc.kill()
        await proc.wait()
        raise
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return -1, "", f"command timed out after {timeout}s: {' '.join(argv)}"
    return proc.returncode, stdout.decode(), stderr.decode()


async def get_service_status() -> dict:
    """Query systemd for frickpad's real state via one machine-readable
    `systemctl show -p ...` call (D-12) and translate it through
    parse_show_output + service_state_from_props."""
    rc, out, err = await run_command(
        SYSTEMCTL, "show", UNIT,
        "-p", "ActiveState,SubState,UnitFileState,MainPID",
    )
    if rc != 0:
        return {
            "active": False, "enabled": False, "pid": 0,
            "error": err.strip() or "systemctl show failed",
        }
    props = parse_show_output(out)
    _log_debug("systemctl show %s -> %r", UNIT, props)
    return service_state_from_props(props)


# Single indirection point: toggle_service and save_config call through
# this module-level name (never run_command directly) so a test can
# rebind it to a recording fake without touching systemd. Plain module
# attribute, no DI framework, no class hierarchy.
_command_runner = run_command


async def _run_command_with_timeout(
    *argv: str, timeout: float | None = None
) -> tuple[int, str, str]:
    """Defense-in-depth wrapper around `_command_runner` (BCK-05): the real
    `run_command` already enforces its own timeout internally, but a test
    (or, in principle, any future rebinding of `_command_runner`) can bypass
    that internal timeout entirely. Wrapping every call site here means a
    command that never completes still returns within the effective timeout
    and releases whichever verb's `self._lock` it was called under, instead
    of holding the shared decky-loader event loop hostage indefinitely.

    `timeout` defaults to the *current* value of module-level
    SUBPROCESS_TIMEOUT, resolved at call time rather than baked in as an
    ordinary keyword default -- a plain `timeout: float = SUBPROCESS_TIMEOUT`
    would freeze the default at import time and silently stop honoring
    `monkeypatch.setattr(plugin, "SUBPROCESS_TIMEOUT", ...)` in tests (and
    any future runtime reconfiguration). install_daemon/uninstall_daemon
    pass INSTALL_TIMEOUT explicitly since `enable --now` starts a real
    service and 5s is too tight for it.

    The outer `asyncio.wait_for` deadline here is deliberately
    `effective_timeout + 1`, materially *larger* than the timeout passed
    into `_command_runner` (WR-01): `run_command` already enforces its own
    identical-duration internal timeout and kills the child on expiry, so
    giving this wrapper the same duration made the outer deadline fire
    first (its clock starts before `run_command` even reaches
    `create_subprocess_exec`), cancelling `run_command` before its own
    `except asyncio.TimeoutError` cleanup ever ran and leaking the real
    child process. Making this a strictly-larger last-resort circuit
    breaker means the inner timeout always wins the race under a real
    `run_command`; it only ever fires for a rebound `_command_runner` (e.g.
    in tests) that ignores its own `timeout` argument entirely."""
    effective_timeout = SUBPROCESS_TIMEOUT if timeout is None else timeout
    try:
        return await asyncio.wait_for(
            _command_runner(*argv, timeout=effective_timeout),
            timeout=effective_timeout + 1,
        )
    except asyncio.TimeoutError:
        return -1, "", f"command timed out after {effective_timeout}s: {' '.join(argv)}"


async def _write_kde_flat_profile() -> str | None:
    """D-46's KDE step: write the flat pointer-acceleration profile keyed to
    the daemon's virtual mouse via kwriteconfig6, then chown the resulting
    kcminputrc to its parent directory's owner. Best-effort by design
    (04-RESEARCH.md): asyncio.create_subprocess_exec raises FileNotFoundError
    when kwriteconfig6 is absent (any non-KDE host), so that OSError is
    caught here rather than propagated; a non-zero rc is treated the same
    way. Either failure mode returns a warning string instead of aborting
    the install. No qdbus6 reconfigure call: the backend has no session bus,
    and D-46 already states the profile takes effect at the next Desktop
    login. Returns None on success."""
    path = kcminputrc_path()
    try:
        rc, out, err = await _run_command_with_timeout(
            KWRITECONFIG6,
            "--file", path,
            "--group", "Libinput",
            "--group", KDE_MOUSE_VENDOR_PRODUCT,
            "--group", KDE_MOUSE_VENDOR_PRODUCT,
            "--group", KDE_MOUSE_NAME,
            "--key", "PointerAccelerationProfile", "1",
            timeout=INSTALL_TIMEOUT,
        )
    except OSError as e:
        return f"KDE flat pointer-acceleration profile skipped: {e}"
    if rc != 0:
        return (
            "KDE flat pointer-acceleration profile failed: "
            f"{err.strip() or 'kwriteconfig6 exited non-zero'}"
        )
    try:
        parent = os.path.dirname(os.path.abspath(path)) or "."
        parent_st = os.stat(parent)
        os.chown(path, parent_st.st_uid, parent_st.st_gid)
    except OSError:
        pass
    return None


async def _run_inputplumber_patch(plugin_dir: str) -> str | None:
    """D-46's sixth (final) install step and D-47's Fix touchpad repair
    verb share this one call site -- the same vendored
    device/patch-inputplumber.py script, same argv shape, so the install
    path and the repair path can never diverge (key_links). Resolves the
    script under payload_dir(plugin_dir) -- never from RPC input
    (T-04-07). Runs it in its default (write) mode via list-form argv
    under PATCH_TIMEOUT. Returns None on rc 0 (patched, or already-patched,
    or a clean "absent" skip on hardware without the Legion InputPlumber
    profile -- the script itself exits 0 for all three). Returns a
    distinct, human-readable warning string on rc 2 (WR-01: write mode's
    "ambiguous" case -- PATTERN matched zero touchpad-block entries but the
    loose secondary probe still sees a blocked:true/Touchpad fragment, so
    the script wrote nothing). This must never fall through to the
    generic non-zero branch below, whose message is built from stderr --
    the script only ever prints the ambiguous case to stdout, so letting
    it fall through would produce a generic, unhelpful "exited non-zero"
    message instead of telling the owner the config format changed and
    the touchpad was NOT actually unblocked. Returns a warning string
    carrying stderr on any other non-zero rc. Wrapped in try/except
    OSError for the same reason the KDE step is: a missing interpreter
    must not raise out of the caller."""
    script = os.path.join(payload_dir(plugin_dir), "patch-inputplumber.py")
    if not os.path.exists(script):
        return f"InputPlumber patch skipped: {script} not found"
    try:
        rc, out, err = await _run_command_with_timeout(
            PYTHON3, script, timeout=PATCH_TIMEOUT
        )
    except OSError as e:
        return f"InputPlumber patch skipped: {e}"
    if rc == 2:
        return (
            "InputPlumber patch could not verify the fix: the touchpad "
            "block config's file format appears to have drifted from "
            "what this script recognizes, so nothing was changed and the "
            "touchpad may still be blocked -- manual check required"
        )
    if rc != 0:
        return f"InputPlumber patch failed: {err.strip() or 'exited non-zero'}"
    return None


async def _check_touchpad_blocked(plugin_dir: str) -> bool:
    """D-47: read-only detection of the re-blocked touchpad state, used by
    get_state so the panel can surface the Fix touchpad banner regardless
    of whether the daemon is installed. Resolves the same staged script
    _run_inputplumber_patch uses and runs it in --check mode under
    SUBPROCESS_TIMEOUT (a single file read plus two regex passes -- it
    does not need PATCH_TIMEOUT's longer budget). Maps the script's rc 1
    ("blocked") AND rc 2 ("ambiguous" -- PATTERN found zero matches but the
    loose secondary probe still sees a blocked:true/Touchpad fragment,
    i.e. the config format may have drifted without the block itself
    having been lifted, WR-04) to True; only rc 0 ("patched"/"absent"), a
    missing script, or a failed call maps to False. This deliberately
    fails toward showing the repair banner on the ambiguous case rather
    than hiding it -- an undetectable-but-genuinely-unblocked state is
    the one case T-04-10's "don't nag" rule protects against, but rc 2 is
    never that case: it only fires when the loose probe still sees a
    blocking fragment, so silence there would mean inertia stays
    silently dead. Never re-implements the patch regex: the exit code is
    the whole contract (04-RESEARCH.md "Don't Hand-Roll")."""
    script = os.path.join(payload_dir(plugin_dir), "patch-inputplumber.py")
    if not os.path.exists(script):
        return False
    try:
        rc, out, err = await _run_command_with_timeout(
            PYTHON3, script, "--check", timeout=SUBPROCESS_TIMEOUT
        )
    except OSError:
        return False
    return rc in (1, 2)


# --- Plugin class (decky-touching) ---------------------------------------


class Plugin:
    async def _main(self) -> None:
        self._lock = asyncio.Lock()
        self._config_path = config_path()
        self._plugin_dir = os.path.dirname(os.path.abspath(__file__))
        self._version = read_version(self._plugin_dir)
        # Single-line, no interior newline -- deploy-plugin.sh's staleness
        # grep depends on this exact shape (D-20/D-22).
        _log_info(f"frickpad plugin backend starting, version={self._version}")
        # Deliberately does NOT touch frickpad.service in any way here --
        # no start, no enable, no restart. The daemon's uptime must never
        # be coupled to Decky's lifecycle.

    async def _unload(self) -> None:
        _log_info("frickpad plugin backend unloading")

    async def get_state(self) -> dict:
        """D-11: everything in one round-trip, read fresh every call --
        no cached or optimistically-predicted state (BCK-02). Never
        raises across the RPC boundary (D-13).

        `installed` is filesystem presence of daemon_dir(), never
        systemctl LoadState -- the only signal that separates "never
        installed" from "installed but stopped" (04-RESEARCH.md Pitfall
        3). read_config only runs when installed is true: before install
        there is no config.json to read, and calling read_config
        unconditionally would turn its FileNotFoundError into an ok:false
        response instead of the pre-install install-only view (D-44).

        `touchpad_blocked` is computed unconditionally -- not gated on
        `installed` -- because the InputPlumber block exists whether or
        not a daemon is present, so the Fix touchpad banner must render
        in both panel views (D-47)."""
        try:
            installed = os.path.isdir(daemon_dir())
            service = await get_service_status()
            config = read_config(self._config_path) if installed else None
            touchpad_blocked = await _check_touchpad_blocked(self._plugin_dir)
            return {
                "ok": True,
                "installed": installed,
                "version": self._version,
                "service": service,
                "config": config,
                "touchpad_blocked": touchpad_blocked,
            }
        except Exception as e:
            _log_error(f"get_state failed: {e}")
            return {"ok": False, "error": str(e)}

    async def toggle_service(self, on: bool) -> dict:
        """D-14: pairs start/stop with enable/disable so the owner's
        choice survives a reboot -- starting without enabling would mean
        the next reboot silently undoes it. Serialized against
        save_config via self._lock (D-24). Does not roll back a
        partially-applied pair and does not report an optimistic result:
        the frontend's next get_state is what tells the owner the truth
        (BCK-02). Never raises across the RPC boundary (D-13)."""
        async with self._lock:
            try:
                verbs = ("start", "enable") if on else ("stop", "disable")
                for verb in verbs:
                    rc, out, err = await _run_command_with_timeout(SYSTEMCTL, verb, UNIT)
                    if rc != 0:
                        return {
                            "ok": False,
                            "error": err.strip() or f"systemctl {verb} {UNIT} failed",
                        }
                return {"ok": True}
            except Exception as e:
                _log_error(f"toggle_service failed: {e}")
                return {"ok": False, "error": str(e)}

    async def fix_touchpad(self) -> dict:
        """D-47: the one-tap repair for a SteamOS update having re-blocked
        the touchpad. Runs the same vendored script install_daemon's
        sixth step uses, via the shared _run_inputplumber_patch call site
        -- the install path and the repair path can never diverge
        (key_links). Serialized against toggle_service/save_config/
        install_daemon/uninstall_daemon on the same self._lock. Unlike
        install_daemon's best-effort treatment of this same step, here a
        patch failure *is* the outcome the owner asked about, so it is
        reported as an error rather than folded into a warnings list.
        Never raises across the RPC boundary (D-13)."""
        async with self._lock:
            try:
                warning = await _run_inputplumber_patch(self._plugin_dir)
                if warning:
                    return {"ok": False, "error": warning}
                return {"ok": True}
            except Exception as e:
                _log_error(f"fix_touchpad failed: {e}")
                return {"ok": False, "error": str(e)}

    async def save_config(self, config: dict) -> dict:
        """D-17: the argument is the entire v2 document the frontend
        received from get_state and edited -- no key-path patching, no
        merge, no question of which side won on a conflicting field.
        Serialized against toggle_service via self._lock (D-24).
        Validation strictly precedes the write so a rejected document
        never touches disk; never raises across the RPC boundary
        (D-13)."""
        async with self._lock:
            try:
                err = validate_structural(config)
                if err:
                    return {"ok": False, "error": err}
                err = default_preset_violation(config)
                if err:
                    return {"ok": False, "error": err}
                atomic_write_json(self._config_path, config)
                # D-15: as root there is no PID bookkeeping to do --
                # kill -s HUP is the whole reload contract the daemon
                # already implements (install_sighup_reload).
                rc, out, err = await _run_command_with_timeout(
                    SYSTEMCTL, "kill", "-s", "HUP", UNIT)
                if rc != 0:
                    return {
                        "ok": False,
                        "error": err.strip() or "systemctl kill -s HUP failed",
                    }
                return {"ok": True}
            except Exception as e:
                _log_error(f"save_config failed: {e}")
                return {"ok": False, "error": str(e)}

    async def install_daemon(self) -> dict:
        """D-46's one-press bootstrap: copy the vendored daemon payload to
        daemon_dir(), seed a fresh config.json only if one doesn't already
        exist (a re-press must never destroy existing tuning), install the
        unit, daemon-reload + enable --now (both fatal on a non-zero rc),
        then the best-effort KDE flat-profile step and the best-effort
        InputPlumber unblock patch (D-46's sixth and final step).
        Serialized against toggle_service/save_config on the same
        self._lock. Never raises across the RPC boundary (D-13)."""
        async with self._lock:
            try:
                plugin_dir = os.path.dirname(os.path.abspath(__file__))
                payload = payload_dir(plugin_dir)
                target = daemon_dir()

                _ensure_daemon_dir()
                _copy_payload_package(payload, target)
                _seed_default_config(payload, target)
                _install_unit(payload, unit_file_path())

                rc, out, err = await _run_command_with_timeout(
                    SYSTEMCTL, "daemon-reload", timeout=INSTALL_TIMEOUT
                )
                if rc != 0:
                    return {
                        "ok": False,
                        "error": err.strip() or "systemctl daemon-reload failed",
                    }

                rc, out, err = await _run_command_with_timeout(
                    SYSTEMCTL, "enable", "--now", UNIT, timeout=INSTALL_TIMEOUT
                )
                if rc != 0:
                    return {
                        "ok": False,
                        "error": err.strip() or f"systemctl enable --now {UNIT} failed",
                    }

                warnings = []
                kde_warning = await _write_kde_flat_profile()
                if kde_warning:
                    warnings.append(kde_warning)

                # Sixth (final) step of D-46's bootstrap -- same call site
                # fix_touchpad uses (plan 04-02 Task 2), so the install
                # path and the repair path can never diverge.
                patch_warning = await _run_inputplumber_patch(plugin_dir)
                if patch_warning:
                    warnings.append(patch_warning)

                return {"ok": True, "warnings": warnings}
            except Exception as e:
                _log_error(f"install_daemon failed: {e}")
                return {"ok": False, "error": str(e)}

    async def uninstall_daemon(self) -> dict:
        """D-50: the explicit, full-wipe way out -- stop + disable the
        unit, remove the unit file, remove daemon_dir() including its
        config.json. Serialized against toggle_service/save_config/
        install_daemon on the same self._lock. Never raises across the
        RPC boundary (D-13).

        stop/disable/daemon-reload are non-fatal (systemd may legitimately
        report a unit that's already gone) and collected into `warnings`
        rather than aborting the wipe -- leaving ~/frickpad/ behind after
        the owner asked to remove it would be worse than a stale-unit
        warning. Absent unit file / absent daemon dir are both no-ops
        (guarded by an existence check), so calling this when nothing is
        installed still returns ok:true.

        Deliberately does NOT touch kcminputrc_path() or the InputPlumber
        config (D-51): the KDE entry is inert without the virtual mouse,
        and the InputPlumber patch is reverted by SteamOS updates anyway
        -- no root file surgery for zero user benefit. os.remove/
        shutil.rmtree's only arguments are unit_file_path() and
        daemon_dir(), never a value composed from RPC input or config
        content (04-RESEARCH.md Pitfall 4)."""
        async with self._lock:
            try:
                warnings = []

                rc, out, err = await _run_command_with_timeout(
                    SYSTEMCTL, "stop", UNIT, timeout=INSTALL_TIMEOUT
                )
                if rc != 0:
                    warnings.append(err.strip() or f"systemctl stop {UNIT} failed")

                rc, out, err = await _run_command_with_timeout(
                    SYSTEMCTL, "disable", UNIT, timeout=INSTALL_TIMEOUT
                )
                if rc != 0:
                    warnings.append(err.strip() or f"systemctl disable {UNIT} failed")

                unit_path = unit_file_path()
                if os.path.exists(unit_path):
                    os.remove(unit_path)

                rc, out, err = await _run_command_with_timeout(
                    SYSTEMCTL, "daemon-reload", timeout=INSTALL_TIMEOUT
                )
                if rc != 0:
                    warnings.append(err.strip() or "systemctl daemon-reload failed")

                target = daemon_dir()
                if os.path.isdir(target):
                    shutil.rmtree(target)

                return {"ok": True, "warnings": warnings}
            except Exception as e:
                _log_error(f"uninstall_daemon failed: {e}")
                return {"ok": False, "error": str(e)}

    # The daemon is deliberately independent of Decky (PROJECT.md's core
    # architecture constraint: "инерция не должна умирать вместе с
    # оверлеем" -- inertia must not die with the overlay). It runs as its
    # own systemd unit, owns its own config file, and keeps tuning the
    # owner set regardless of whether this plugin is installed at all. A
    # cleanup hook that stopped the service, disabled the unit, or deleted
    # the config on uninstall would silently undo the owner's tuning and
    # stop inertia the instant the plugin was removed from the Quick
    # Access Menu -- exactly the coupling this project exists to avoid.
    # Do not "fix" this into an active cleanup step; the no-op below is
    # the correct, deliberate behavior (T-02-04-01).
    async def _uninstall(self) -> None:
        _log_info(
            "plugin uninstalling -- the daemon and its saved tuning are "
            "intentionally left untouched"
        )
