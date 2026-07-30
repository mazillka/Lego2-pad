"""frickpad daemon: touchpad flick -> cursor inertia.

  sudo python3 -m frickpad.glide [--config config.json]

Reader thread parses the touchpad stream through TouchTracker; Glider
thread plays glide_steps() into a uinput virtual mouse. Device loss
(sleep, InputPlumber re-creating nodes) triggers a rescan, not a crash.

Config is a v2 preset schema (AppConfig + Preset) held lock-free in a
ConfigHolder and hot-swapped on SIGHUP -- see install_sighup_reload().
"""
from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
import signal
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field, fields, replace

from frickpad import evdev
from frickpad.gamescope import gamescope_running
from frickpad.physics import glide_steps
from frickpad.tracker import CANCEL, Flick, Tap, TouchTracker
from frickpad.uinput import VirtualMouse

log = logging.getLogger("frickpad")


@dataclass(frozen=True)
class Preset:
    """Physics + tap-click feel for one glide preset."""

    label: str = "Custom"
    flick_threshold: float = 1000.0  # touchpad units/sec
    friction: float = 3.0            # 1/sec
    speed_scale: float = 0.15        # touchpad units -> pixels
    curve: float = 1.0               # 0.0 linear .. 1.0 exponential decay shape
    stop_speed: float = 30.0         # px/sec
    max_speed: float = 8000.0        # px/sec
    tap_click_in_gamescope: bool = True  # synthesize BTN_LEFT clicks on tap in
    # Game Mode: the pad has no click hardware and gamescope has no
    # tap-to-click (the desktop has KDE's -- never double it there).


# Fixed, stable preset ids -- Phase 2's RPC and Phase 3's dropdowns key off
# these exact strings. Never derive this tuple from a config file's contents
# (D-02).
PRESET_IDS = ("default", "custom1", "custom2", "custom3")

# The immutable "default" preset (D-02/D-04). These values mirror
# config.example.json's custom1 entry exactly (enforced by
# tests/test_config.py) -- this is a documented baseline, not the device's
# own tuning. The daemon never reads presets.default from the config file;
# AppConfig.preset("default") returns this constant directly, which is what
# makes immutability structural rather than a runtime check.
DEFAULT_PRESET = Preset(
    label="Default",
    flick_threshold=1000.0,
    friction=3.0,
    speed_scale=0.15,
    curve=1.0,
    stop_speed=30.0,
    max_speed=8000.0,
    tap_click_in_gamescope=True,
)

# Positional labels a custom slot gets when the file omits it or omits its
# own "label" -- shared by AppConfig.load (all its branches) and
# AppConfig.load_or_default's fallback.
_SLOT_LABELS = {"custom1": "Custom 1", "custom2": "Custom 2", "custom3": "Custom 3"}

# Inclusive low/high bounds for every field AppConfig.load range-checks.
# curve's range is fixed by design (D-07); the rest are a sized envelope
# around the two known real tuned configs (RESEARCH.md assumption A4) --
# wide enough for Phase 3's eventual sliders. These bounds apply only to
# values arriving through AppConfig.load: Preset/AppConfig themselves stay
# validation-free as plain constructors so tests and later phases can build
# in-memory objects freely.
BOUNDS: dict[str, tuple[float, float]] = {
    "flick_threshold": (100.0, 5000.0),
    "friction": (0.5, 10.0),
    "speed_scale": (0.01, 2.0),
    "curve": (0.0, 1.0),
    "stop_speed": (1.0, 200.0),
    "max_speed": (500.0, 20000.0),
    "tick": (0.001, 0.05),
    "tap_max_duration": (0.05, 1.0),
    "tap_max_distance": (1.0, 500.0),
}

_PRESET_FIELD_NAMES = {f.name for f in fields(Preset)}

# Fields that must be an actual bool, checked alongside BOUNDS for the
# numeric fields (WR-06) -- a truthy non-bool like "false" (a string) or 1
# would otherwise be accepted as-is and silently produce the opposite of
# the operator's evident intent at the field's use site.
_PRESET_BOOL_FIELDS = {"tap_click_in_gamescope"}
_GLOBAL_BOOL_FIELDS = {"grab_in_gamescope"}


def _check_bool(name: str, value) -> None:
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a boolean: {value!r}")

# v1 fields that migrate into a preset object vs. those that stay global
# (D-01). `curve` did not exist in v1 -- migrate_v1_to_v2 always sets it
# to 1.0 explicitly (D-07), so it is not listed here.
_V1_PRESET_FIELDS = ("flick_threshold", "friction", "speed_scale",
                      "stop_speed", "max_speed", "tap_click_in_gamescope")
_V1_GLOBAL_FIELDS = ("tick", "device_filter", "grab_in_gamescope",
                      "tap_max_duration", "tap_max_distance")


def _apply_target_perms(tmp: str, target: str) -> None:
    """Make `tmp` (a not-yet-replaced temp file) match the mode and
    ownership `target` will be expected to have once `os.replace(tmp,
    target)` lands -- applied BEFORE the replace so the file is never
    observable through its final path with the wrong owner or mode
    (gap G-01-5).

    If `target` exists, `tmp` is chmod'd to its exact mode (masked to
    the permission bits) and chown'd to its uid/gid -- preservation,
    never a hardcoded default, so an owner who deliberately narrowed
    config.json to 0600 keeps that. If `target` does not exist yet,
    `tmp` gets mode 0644 and the uid/gid of `target`'s containing
    directory, so a file a root-context writer creates fresh still
    ends up owned by the directory's (deck) owner rather than root.

    The chown call is best-effort: any OSError (PermissionError when
    running unprivileged, which is every Mac test run and any daemon
    invocation not running as root) is swallowed so the write still
    completes with the correct mode. Do not gate this on euid --
    attempting the call and tolerating failure keeps the same code
    path running on the device and under test (T-01-05)."""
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


def migrate_v1_to_v2(data: dict, path: str) -> dict:
    """Upgrade a parsed flat v1 config document to the v2 preset schema.

    Runs backup-first and atomically (D-03; T-01-14/T-01-15): the exact
    pre-migration bytes are durably written to `path + ".v1.bak"` via a
    same-directory temp file plus `os.replace` BEFORE anything else is
    written, so an interrupted migration can never lose physics the
    owner found by hand on real hardware. Only once that backup is in
    place does the upgraded v2 document get written to `path` the same
    atomic way. This is called from inside AppConfig.load, so migration
    is idempotent and self-healing on every daemon start rather than a
    one-shot script someone has to remember to run.

    Both writes route through `_apply_target_perms` before the replace
    (gap G-01-5): a root-context migration must not silently re-own
    `path`/`path + ".v1.bak"` to root:root 0600, which would lock the
    deck user out of the documented hand-edit + SIGHUP workflow (D-09).
    """
    directory = os.path.dirname(os.path.abspath(path)) or "."

    def _atomic_write(target: str, raw: bytes) -> None:
        # Same-directory temp file: os.replace is only atomic within a
        # filesystem, so a temp file elsewhere (e.g. the system temp
        # dir) would silently lose the atomicity guarantee.
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".frickpad-migrate-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
            _apply_target_perms(tmp, target)
            os.replace(tmp, target)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    # 1. Backup first. Re-reading the raw file bytes (rather than
    # re-serialising the already-parsed `data`) guarantees the backup is
    # byte-identical to what the owner actually had on disk.
    with open(path, "rb") as f:
        raw = f.read()
    backup_path = path + ".v1.bak"
    _atomic_write(backup_path, raw)

    # 2. Build the v2 document. custom1 carries the owner's tuning;
    # custom2/custom3 are empty slots seeded from DEFAULT_PRESET, ready
    # for later phases to write into.
    custom1 = {name: data.get(name, getattr(DEFAULT_PRESET, name))
               for name in _V1_PRESET_FIELDS}
    custom1["curve"] = 1.0  # D-07: bit-compatible with the pre-migration decay
    # Positional label, same as every other slot (D-59) -- sourced from
    # _SLOT_LABELS rather than a second hardcoded copy, so the two can
    # never drift.
    custom1["label"] = _SLOT_LABELS["custom1"]

    def _default_slot(label: str) -> dict:
        slot = {name: getattr(DEFAULT_PRESET, name) for name in _V1_PRESET_FIELDS}
        slot["curve"] = DEFAULT_PRESET.curve
        slot["label"] = label
        return slot

    v2 = {
        "version": 2,
        "active_preset": "custom1",
        # Auto-switching defaults to off after migration: v1 had no such
        # concept, so a user who never opted in should not find their
        # preset changing on a mode transition (RESEARCH.md A2).
        "mode_presets": {"desktop": None, "gamescope": None},
        "presets": {
            "custom1": custom1,
            "custom2": _default_slot("Custom 2"),
            "custom3": _default_slot("Custom 3"),
        },
    }
    for name in _V1_GLOBAL_FIELDS:
        if name in data:
            v2[name] = data[name]

    known_keys = set(_V1_PRESET_FIELDS) | set(_V1_GLOBAL_FIELDS) | {"version"}
    for key in sorted(set(data) - known_keys):
        log.info("unknown key %r in v1 config ignored during migration", key)

    # 3. Write the v2 document to `path` itself, same atomic pattern.
    _atomic_write(path, json.dumps(v2, indent=2).encode("utf-8"))
    log.info("migrated v1 config at %s to v2 -- pre-migration backup at %s",
              path, backup_path)

    return v2


def _check_bounds(name: str, value) -> None:
    """Raise ValueError if `value` is out of BOUNDS[name] -- never clamp.

    A clamped value would make the operator's number silently mean
    something other than what they wrote (T-01-08); the whole load is
    rejected instead, per D-08.
    """
    bounds = BOUNDS.get(name)
    if bounds is None:
        return
    low, high = bounds
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not (low <= value <= high):
        raise ValueError(f"{name} out of range [{low}, {high}]: {value!r}")


def _default_mode_presets() -> dict:
    return {"desktop": None, "gamescope": None}


def _default_presets() -> dict:
    """"custom1".."custom3" seeded from DEFAULT_PRESET -- mirrors what
    AppConfig.load(None) and load_or_default's exception fallback already
    build, so a bare AppConfig() satisfies the invariant .preset() relies
    on (self.presets always has all three custom slots) instead of being
    a KeyError footgun (WR-03)."""
    return {slot: replace(DEFAULT_PRESET, label=label)
            for slot, label in _SLOT_LABELS.items()}


@dataclass(frozen=True)
class AppConfig:
    """Whole-daemon config: globals + preset slots (v2 schema)."""

    version: int = 2
    active_preset: str = "custom1"
    mode_presets: dict = field(default_factory=_default_mode_presets)
    presets: dict = field(default_factory=_default_presets)  # "custom1".."custom3"
    tick: float = 0.008              # sec (~125 Hz)
    device_filter: str = ""          # substring of device name
    grab_in_gamescope: bool = False  # experimental: EVIOCGRAB touchpad in Game Mode.
    # On Legion Go 2 gamescope itself consumes the raw touchpad for its
    # cursor, so grabbing makes the pointer vanish -- leave off there.
    tap_max_duration: float = 0.18   # sec: longest touch that counts as a tap
    tap_max_distance: float = 30.0   # touchpad units: max travel for a tap

    def preset(self, preset_id: str) -> "Preset":
        if preset_id == "default":
            # Structural immutability: the on-disk value is never even
            # read (see DEFAULT_PRESET's docstring / D-02).
            return DEFAULT_PRESET
        return self.presets[preset_id]

    @classmethod
    def load(cls, path: str | None) -> "AppConfig":
        """Load and validate config.json (v2 schema).

        Two failure severities (D-08/D-09), never merged:
        - strict, raising ValueError (or letting json.JSONDecodeError
          through): corrupt/non-object JSON, an unknown active_preset or
          mode_presets id, an unknown presets slot id, or any bounded
          field outside BOUNDS -- the whole load is rejected, nothing
          partial is applied.
        - lenient, logging and continuing: an unrecognised key (top-level
          or inside a preset) is dropped with one log.info line; a
          recognised key that's absent is filled from the default.
        """
        if path is None:
            return cls(presets={
                slot: replace(DEFAULT_PRESET, label=label)
                for slot, label in _SLOT_LABELS.items()
            })
        with open(path) as f:
            data = json.load(f)

        if not isinstance(data, dict):
            raise ValueError(
                f"config.json top level must be a JSON object, got {type(data).__name__}")

        # A version-less or version-1 document is the flat v1 schema;
        # migrate it in place before continuing down the normal v2 path
        # with the returned dictionary (DMN-05). Any other version is a
        # strict failure -- guessing at an unknown future schema risks
        # mangling a file this daemon doesn't understand.
        version_in = data.get("version")
        # bool is a subclass of int in Python (True == 1), so it must be
        # rejected explicitly before the equality checks below -- otherwise
        # "version": true would silently pass version_in == 1 and be routed
        # through the v1 migration path (WR-05).
        if isinstance(version_in, bool):
            raise ValueError(f"unsupported config version: {version_in!r}")
        if version_in is None or version_in == 1:
            data = migrate_v1_to_v2(data, path)
        elif version_in != 2:
            raise ValueError(f"unsupported config version: {version_in!r}")

        # Lenient: an unrecognised top-level key is dropped and logged,
        # never fails the load (D-09). Uses the same dataclasses.fields()
        # diff the v1 loader used, only its consequence changes.
        known_top_keys = {f.name for f in fields(cls)}
        for key in sorted(set(data) - known_top_keys):
            log.info("unknown top-level config key %r ignored", key)

        active_preset = data.get("active_preset", "custom1")
        if active_preset not in PRESET_IDS:
            raise ValueError(f"unknown active_preset: {active_preset!r}")

        mode_presets_in = data.get("mode_presets", {}) or {}
        mode_presets = {}
        for mode in ("desktop", "gamescope"):
            value = mode_presets_in.get(mode)
            if value is not None and value not in PRESET_IDS:
                raise ValueError(f"unknown mode_presets.{mode}: {value!r}")
            mode_presets[mode] = value

        # "default" is never read from disk (D-02/D-04): a stray
        # presets.default key is dropped and reported, not treated as an
        # unknown-slot-id error. Any other slot id outside the three fixed
        # custom ids is strict -- the whole load is rejected (D-08).
        presets_raw = data.get("presets", {})
        if not isinstance(presets_raw, dict):
            raise ValueError(f"presets must be an object, got {type(presets_raw).__name__}")
        presets_data = dict(presets_raw)
        if "default" in presets_data:
            presets_data.pop("default")
            log.info("presets.default in config.json is ignored -- the "
                      "default preset is built in and cannot be overridden")
        invalid_slots = set(presets_data) - {"custom1", "custom2", "custom3"}
        if invalid_slots:
            raise ValueError(f"unknown preset id(s) in presets: {sorted(invalid_slots)!r}")

        presets = {}
        for slot, default_label in _SLOT_LABELS.items():
            slot_raw = presets_data.get(slot, {})
            if not isinstance(slot_raw, dict):
                raise ValueError(
                    f"presets.{slot} must be an object, got {type(slot_raw).__name__}")
            slot_data = dict(slot_raw)
            label = slot_data.pop("label", default_label)
            cleaned = {}
            for key, value in slot_data.items():
                if key not in _PRESET_FIELD_NAMES:
                    log.info("unknown key %r in presets.%s ignored", key, slot)
                    continue
                if key in _PRESET_BOOL_FIELDS:
                    _check_bool(key, value)
                else:
                    _check_bounds(key, value)
                cleaned[key] = value
            # Any field absent from the file (or the whole slot omitted)
            # is filled from DEFAULT_PRESET's physics values, not bare
            # Preset() defaults -- dataclasses.replace() does this for us.
            presets[slot] = replace(DEFAULT_PRESET, label=label, **cleaned)

        tick = data.get("tick", 0.008)
        _check_bounds("tick", tick)
        tap_max_duration = data.get("tap_max_duration", 0.18)
        _check_bounds("tap_max_duration", tap_max_duration)
        tap_max_distance = data.get("tap_max_distance", 30.0)
        _check_bounds("tap_max_distance", tap_max_distance)
        grab_in_gamescope = data.get("grab_in_gamescope", False)
        for name in _GLOBAL_BOOL_FIELDS:
            _check_bool(name, data.get(name, False))

        return cls(
            version=data.get("version", 2),
            active_preset=active_preset,
            mode_presets=mode_presets,
            presets=presets,
            tick=tick,
            device_filter=data.get("device_filter", ""),
            grab_in_gamescope=grab_in_gamescope,
            tap_max_duration=tap_max_duration,
            tap_max_distance=tap_max_distance,
        )

    @classmethod
    def load_or_default(cls, path: str | None) -> "AppConfig":
        """Non-raising startup load: on any failure, log and start on the
        built-in default preset instead of propagating the exception.

        D-08 describes only the reload case, where a prior in-memory
        config exists to keep. First startup has no such fallback -- and
        frickpad.service runs with Restart=on-failure/RestartSec=2, so
        raising here would crash-restart-loop the daemon (eventually
        halted by systemd's start limit) over a bad config file, leaving
        the touchpad with no inertia and no obvious cause. Starting on
        the documented baseline and logging the reason keeps the daemon
        standalone-correct. install_sighup_reload() intentionally keeps
        calling plain load() -- the reload path must keep the previous
        config, not substitute the baseline.
        """
        try:
            return cls.load(path)
        except Exception as e:
            log.error("config load failed at startup, starting on the "
                      "built-in default preset: %s", e)
            return cls(
                active_preset="default",
                presets={
                    slot: replace(DEFAULT_PRESET, label=label)
                    for slot, label in _SLOT_LABELS.items()
                },
            )


class ConfigHolder:
    """Holder for the live AppConfig + mode-preset override, deliberately
    free of any synchronisation primitive.

    Every method is a plain attribute read/write, GIL-atomic for a single
    reference -- a synchronisation primitive here (per the official signal
    module docs) risks deadlocking the SIGHUP handler against Glider or a
    watcher thread. Never mutate a held AppConfig in place; always replace
    the whole object.
    """

    def __init__(self, initial: AppConfig):
        self._cfg = initial
        self._mode_preset: str | None = None

    def get(self) -> AppConfig:
        return self._cfg

    def snapshot(self) -> tuple[AppConfig, Preset]:
        cfg = self._cfg  # read once so globals and preset stay coherent
        preset_id = self._mode_preset if self._mode_preset is not None else cfg.active_preset
        return cfg, cfg.preset(preset_id)

    def set(self, new: AppConfig) -> None:
        # Clear the override before swapping the config (IN-01): a
        # concurrent snapshot() landing between these two writes must never
        # observe the new cfg paired with the stale mode override.
        self._mode_preset = None  # D-05: manual/mode override lasts until next reload
        self._cfg = new

    def set_mode_preset(self, preset_id: str) -> None:
        self._mode_preset = preset_id


def install_sighup_reload(holder: ConfigHolder, path: str | None) -> None:
    """Register a SIGHUP handler that reloads path into holder in place.

    D-08 all-or-nothing: any exception while loading/validating is caught
    here and logged; the previously held AppConfig is left untouched. The
    handler never re-raises -- an escaping exception would surface at an
    arbitrary point in the main thread's normal execution.
    """
    if path is None:
        log.info("no config path set, SIGHUP reload not registered")
        return

    def _on_sighup(signum, frame):
        try:
            new_cfg = AppConfig.load(path)
        except Exception as e:
            log.error("SIGHUP reload rejected, keeping current config: %s", e)
            return
        holder.set(new_cfg)
        log.info("config reloaded via SIGHUP")

    signal.signal(signal.SIGHUP, _on_sighup)


class Glider(threading.Thread):
    """Plays glide step iterators into the virtual mouse until cancelled."""

    def __init__(self, mouse: VirtualMouse, holder: ConfigHolder):
        super().__init__(daemon=True, name="glider")
        self._mouse = mouse
        self._holder = holder
        self._lock = threading.Lock()
        self._wakeup = threading.Event()
        self._steps = None
        self._tick = None

    def start_glide(self, flick: Flick) -> None:
        cfg, preset = self._holder.snapshot()
        steps = glide_steps(
            flick.vx * preset.speed_scale,
            flick.vy * preset.speed_scale,
            friction=preset.friction,
            curve=preset.curve,
            stop_speed=preset.stop_speed,
            max_speed=preset.max_speed,
            tick=cfg.tick,
        )
        # Snapshot both the step iterator and its tick together under the
        # lock so an in-flight glide finishes under its original tick even
        # if a concurrent SIGHUP swaps the holder mid-flight (D-10).
        with self._lock:
            self._steps = steps
            self._tick = cfg.tick
        self._wakeup.set()

    def cancel(self) -> None:
        with self._lock:
            self._steps = None

    def is_active(self) -> bool:
        with self._lock:
            return self._steps is not None

    def run(self) -> None:
        while True:
            self._wakeup.wait()
            self._wakeup.clear()
            while True:
                with self._lock:
                    steps = self._steps
                    tick = self._tick
                if steps is None:
                    break
                step = next(steps, None)
                if step is None:
                    # Guard with identity compare to avoid clobbering concurrent start_glide
                    with self._lock:
                        if self._steps is steps:
                            self._steps = None
                    break
                # Re-check identity before move to avoid emitting extra steps after cancel
                with self._lock:
                    if self._steps is not steps:
                        break
                try:
                    self._mouse.move(*step)
                except OSError as e:
                    log.error("mouse.move failed: %s", e)
                    self.cancel()
                    break
                time.sleep(tick)


class GrabWatcher(threading.Thread):
    """Holds EVIOCGRAB on the touchpad while gamescope (Game Mode) is running
    AND grab_in_gamescope is enabled in the live config.

    In Game Mode Steam drives the cursor from the controller's hidraw
    stream; gamescope reading the raw evdev touchpad in parallel produces
    doubled input. Grabbing hides the node from gamescope's libinput while
    our own reader (same fd) keeps receiving events. On the desktop the
    grab is released so libinput/KWin handle the touchpad normally.

    Started unconditionally in run_daemon (like ModeWatcher) and reads
    holder.get().grab_in_gamescope on every poll rather than a snapshot
    taken at construction time, so a SIGHUP reload that flips the setting
    takes effect within one POLL interval without a daemon restart (WR-02).
    """

    POLL = 2.0

    def __init__(self, holder: ConfigHolder, probe=gamescope_running):
        super().__init__(daemon=True, name="grab-watcher")
        self._holder = holder
        self._probe = probe
        self._lock = threading.Lock()
        self._fd: int | None = None
        self._grabbed = False

    def set_fd(self, fd: int | None) -> None:
        with self._lock:
            self._fd = fd
            self._grabbed = False  # fresh fd starts ungrabbed

    def _poll_once(self) -> None:
        """One poll's worth of work, extracted so tests can drive it
        directly instead of starting the thread and sleeping through the
        real POLL cadence (mirrors ModeWatcher's _observe)."""
        want = self._holder.get().grab_in_gamescope and self._probe()
        with self._lock:
            fd = self._fd
            if fd is not None and want != self._grabbed:
                try:
                    fcntl.ioctl(fd, evdev.EVIOCGRAB, 1 if want else 0)
                    self._grabbed = want
                    log.info("touchpad grab %s (gamescope %s)",
                             "acquired" if want else "released",
                             "running" if want else "gone")
                except OSError as e:
                    log.warning("grab toggle failed: %s", e)

    def run(self) -> None:
        while True:
            self._poll_once()
            time.sleep(self.POLL)


class ModeWatcher(threading.Thread):
    """Applies each mode's assigned preset on every observed desktop<->
    gamescope transition (D-05/D-06), started unconditionally in
    run_daemon -- unlike GrabWatcher it has no grab_in_gamescope gate, so
    auto-switching works in the device's documented default configuration
    (RESEARCH.md Pattern 3 / Pitfall 1).

    Writes only through ConfigHolder.set_mode_preset, a single attribute
    only this thread ever writes -- it never reads the held AppConfig,
    edits a copy and writes the copy back, which would race a concurrent
    SIGHUP reload and could silently revert a config the owner just saved
    (T-01-19).
    """

    POLL = 2.0

    def __init__(self, holder: ConfigHolder, probe=gamescope_running):
        super().__init__(daemon=True, name="mode-watcher")
        self._holder = holder
        self._probe = probe
        self._last_mode: str | None = None  # None: first poll always counts
        # as a transition, so the daemon settles into the right preset
        # without waiting for the owner to switch modes.

    def _observe(self, mode: str) -> None:
        """Transition bookkeeping for one observed mode -- extracted so
        tests can drive it directly instead of starting the thread and
        waiting on wall-clock polls."""
        if mode == self._last_mode:
            return
        self._last_mode = mode
        preset_id = self._holder.get().mode_presets.get(mode)
        if preset_id is None:
            # D-06 opt-out: the transition is still recorded (above) so the
            # next transition is detected correctly, but the preset in
            # effect stays in effect.
            return
        self._holder.set_mode_preset(preset_id)
        log.info("mode -> %s, applying preset %s", mode, preset_id)

    def run(self) -> None:
        while True:
            mode = "gamescope" if self._probe() else "desktop"
            self._observe(mode)
            time.sleep(self.POLL)


def find_touchpad(cfg: AppConfig) -> evdev.DeviceInfo | None:
    """Select the best-ranked touchpad candidate (D-53).

    is_touchpad and cfg.device_filter both run first and are unchanged:
    device_filter is a manual override that narrows the candidate set
    before ranking, so a filtered candidate always wins even when an
    unfiltered one would rank better. Among survivors, only a strictly
    better rank replaces the current best, so equal-ranked candidates
    keep the first-in-scan-order winner rather than being re-sorted by
    path string (scan_devices sorts lexicographically -- event10 precedes
    event2 -- and a path-based tie-break would silently change today's
    choice on an unchanged device).
    """
    best: evdev.DeviceInfo | None = None
    best_rank: int | None = None
    for info in evdev.scan_devices():
        if not info.is_touchpad:
            continue
        if cfg.device_filter and cfg.device_filter not in info.name:
            continue
        rank = evdev.touchpad_preference(info.name)
        if best is None or rank < best_rank:
            best = info
            best_rank = rank
    return best


def _rebuild_tracker(tracker: TouchTracker,
                      snapshot: tuple[AppConfig, Preset]) -> TouchTracker:
    """Return the tracker read_loop should use for its next iteration.

    Side-effect free and testable without a real evdev stream. Never swaps
    in a replacement while tracker.is_touching -- a reload landing mid-
    gesture must not disturb the sample buffer a flick in progress needs to
    complete on (RESEARCH.md Pitfall 4; D-10 applied to the detection side
    of the same gesture). When idle, a replacement is built only if the
    snapshot's flick_threshold, tap_max_duration or tap_max_distance
    actually differ from the running tracker's, so an unchanged config
    causes no churn; all three values come from the same snapshot so the
    tracker can never be a mixture of two configs.
    """
    if tracker.is_touching:
        return tracker
    cfg, preset = snapshot
    if (tracker.flick_threshold == preset.flick_threshold
            and tracker.tap_max_duration == cfg.tap_max_duration
            and tracker.tap_max_distance == cfg.tap_max_distance):
        return tracker
    return TouchTracker(preset.flick_threshold,
                        tap_max_duration=cfg.tap_max_duration,
                        tap_max_distance=cfg.tap_max_distance)


def read_loop(fd: int, glider: Glider, mouse: VirtualMouse, holder: ConfigHolder) -> None:
    """Blocking-read the touchpad until the device disappears (OSError/EOF).

    Owns the TouchTracker for the life of the device connection so a
    reloaded threshold can reach it without a device reconnect: built fresh
    from holder.snapshot() on entry, then re-evaluated once per outer read
    iteration via _rebuild_tracker, which is gated on tracker.is_touching
    so a gesture already in flight is never disturbed.
    """
    suppress_tap = False  # a touch that killed a glide is a stop, not a click
    cfg, preset = holder.snapshot()
    tracker = TouchTracker(preset.flick_threshold,
                           tap_max_duration=cfg.tap_max_duration,
                           tap_max_distance=cfg.tap_max_distance)
    while True:
        buf = os.read(fd, evdev.EVENT_SIZE * 64)
        if not buf:
            return
        tracker = _rebuild_tracker(tracker, holder.snapshot())
        for ev in evdev.parse_events(buf):
            result = tracker.feed(ev)
            if result is CANCEL:
                if (ev.type == evdev.EV_KEY and ev.code == evdev.BTN_TOUCH
                        and ev.value == 1):
                    suppress_tap = glider.is_active()
                glider.cancel()
            elif isinstance(result, Flick):
                log.info("flick vx=%.0f vy=%.0f", result.vx, result.vy)
                glider.start_glide(result)
            elif isinstance(result, Tap):
                _, preset = holder.snapshot()
                if (preset.tap_click_in_gamescope and not suppress_tap
                        and gamescope_running()):
                    log.info("tap -> click")
                    try:
                        mouse.click()
                    except OSError as e:
                        log.error("mouse.click failed: %s", e)


def run_daemon(holder: ConfigHolder) -> int:
    with VirtualMouse() as mouse:
        glider = Glider(mouse, holder)
        glider.start()
        # GrabWatcher starts unconditionally (like ModeWatcher below) and
        # reads holder.get().grab_in_gamescope live on every poll, so a
        # SIGHUP reload that flips the setting takes effect without a
        # daemon restart (WR-02) -- it no longer needs a snapshot taken
        # here before the main loop begins.
        watcher = GrabWatcher(holder)
        watcher.start()
        # ModeWatcher starts unconditionally, with no dependence on
        # grab_in_gamescope: on this device gamescope itself consumes the
        # raw touchpad for its own cursor, so grab_in_gamescope stays false
        # by default -- gating auto-switching on that setting the way
        # GrabWatcher used to be gated would leave DMN-04 silently dead in
        # exactly the device's expected configuration (RESEARCH.md
        # Pitfall 1; T-01-23).
        mode_watcher = ModeWatcher(holder)
        mode_watcher.start()
        while True:
            cfg = holder.get()
            info = find_touchpad(cfg)
            if info is None:
                log.warning("no touchpad found, rescanning in 1s")
                time.sleep(1.0)
                continue
            log.info("using %s (%s)", info.path, info.name)
            try:
                fd = os.open(info.path, os.O_RDONLY)
            except OSError as e:
                log.warning("open failed: %s; rescanning in 1s", e)
                time.sleep(1.0)
                continue
            try:
                grabbed = evdev.grab_probe(fd)
                if not grabbed:
                    log.warning("device is EVIOCGRAB'd by another process; "
                                "we still read, but events may not flow")
                watcher.set_fd(fd)
                read_loop(fd, glider, mouse, holder)
            except OSError as e:
                log.warning("device lost (%s); rescanning in 1s", e)
            finally:
                watcher.set_fd(None)
                glider.cancel()
                os.close(fd)
            time.sleep(1.0)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="frickpad: touchpad cursor inertia daemon")
    p.add_argument("--config", help="path to JSON config")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    holder = ConfigHolder(AppConfig.load_or_default(args.config))
    # Register before run_daemon enters its blocking read loop: SIGHUP's
    # default disposition terminates the process, and a restart-that-looks-
    # like-a-reload would drop the in-flight glide and the touchpad grab.
    install_sighup_reload(holder, args.config)
    log.info("config: %s", holder.get())
    try:
        return run_daemon(holder)
    except KeyboardInterrupt:
        log.info("interrupted, exiting")
        return 0


if __name__ == "__main__":
    sys.exit(main())
