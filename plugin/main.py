"""ggglide Decky plugin backend: thin remote for the ggglide systemd daemon.

Exposes exactly 3 RPC verbs to the frontend over decky-loader's WS RPC
transport:

  get_state()             -- read-only, lock-free: real systemd status +
                              the current config.json document + the
                              build's stamped version string, in one call.
  toggle_service(on)       -- start+enable / stop+disable ggglide.service.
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

try:
    import decky
except ImportError:  # pragma: no cover -- absent when running under pytest on the Mac
    decky = None

log = logging.getLogger("ggglide-plugin")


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


# --- Module constants -------------------------------------------------

SYSTEMCTL = "/usr/bin/systemctl"
UNIT = "ggglide"
SANITIZED_ENV = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C"}
SUBPROCESS_TIMEOUT = 5.0

CONFIG_PATH_ENV = "GGGLIDE_CONFIG_PATH"
DEFAULT_CONFIG_PATH = "/home/deck/ggglide/config.json"  # D-25

VERSION_FILENAME = "version.txt"

# Fixed, stable preset ids -- mirrors src/ggglide/glide.py's PRESET_IDS
# exactly (D-26's sync test keeps the two copies honest). Duplicated as
# data, not imported: the plugin ships as a separate directory tree on
# the device and cannot import the daemon package.
PRESET_IDS = ("default", "custom1", "custom2", "custom3")

# Mirrors src/ggglide/glide.py's DEFAULT_PRESET module constant field by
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


# --- Pure functions (no decky, no self) --------------------------------


def config_path() -> str:
    """Resolve the config.json path: env override, else the daemon's
    hardcoded on-device path (D-25)."""
    return os.environ.get(CONFIG_PATH_ENV, DEFAULT_CONFIG_PATH)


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


# --- Async helpers -------------------------------------------------------


async def run_command(*argv: str, timeout: float = SUBPROCESS_TIMEOUT) -> tuple[int, str, str]:
    """Run argv as a list-form subprocess (no shell interpretation ever
    enabled), with a sanitized env and a bounded timeout (D-23). On
    timeout, kills the child and returns a non-zero code with a stderr
    string naming the timeout -- never leaves the child running."""
    proc = await asyncio.create_subprocess_exec(
        *argv,
        env=SANITIZED_ENV,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return -1, "", f"command timed out after {timeout}s: {' '.join(argv)}"
    return proc.returncode, stdout.decode(), stderr.decode()


async def get_service_status() -> dict:
    """Query systemd for ggglide's real state via one machine-readable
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
    log.debug("systemctl show %s -> %r", UNIT, props)
    return service_state_from_props(props)


# Single indirection point: toggle_service and save_config call through
# this module-level name (never run_command directly) so a test can
# rebind it to a recording fake without touching systemd. Plain module
# attribute, no DI framework, no class hierarchy.
_command_runner = run_command


# --- Plugin class (decky-touching) ---------------------------------------


class Plugin:
    async def _main(self) -> None:
        self._lock = asyncio.Lock()
        self._config_path = config_path()
        plugin_dir = os.path.dirname(os.path.abspath(__file__))
        self._version = read_version(plugin_dir)
        # Single-line, no interior newline -- deploy-plugin.sh's staleness
        # grep depends on this exact shape (D-20/D-22).
        _log_info(f"ggglide plugin backend starting, version={self._version}")
        # Deliberately does NOT touch ggglide.service in any way here --
        # no start, no enable, no restart. The daemon's uptime must never
        # be coupled to Decky's lifecycle.

    async def _unload(self) -> None:
        _log_info("ggglide plugin backend unloading")

    async def get_state(self) -> dict:
        """D-11: everything in one round-trip, read fresh every call --
        no cached or optimistically-predicted state (BCK-02). Never
        raises across the RPC boundary (D-13)."""
        try:
            service = await get_service_status()
            config = read_config(self._config_path)
            return {
                "ok": True,
                "version": self._version,
                "service": service,
                "config": config,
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
                    rc, out, err = await _command_runner(SYSTEMCTL, verb, UNIT)
                    if rc != 0:
                        return {
                            "ok": False,
                            "error": err.strip() or f"systemctl {verb} {UNIT} failed",
                        }
                return {"ok": True}
            except Exception as e:
                _log_error(f"toggle_service failed: {e}")
                return {"ok": False, "error": str(e)}
