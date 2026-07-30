"""ggglide daemon: touchpad flick -> cursor inertia.

  sudo python3 -m ggglide.glide [--config config.json]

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
import threading
import time
from dataclasses import dataclass, field, replace

from ggglide import evdev
from ggglide.gamescope import gamescope_running
from ggglide.physics import glide_steps
from ggglide.tracker import CANCEL, Flick, Tap, TouchTracker
from ggglide.uinput import VirtualMouse

log = logging.getLogger("ggglide")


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


def _default_mode_presets() -> dict:
    return {"desktop": None, "gamescope": None}


@dataclass(frozen=True)
class AppConfig:
    """Whole-daemon config: globals + preset slots (v2 schema)."""

    version: int = 2
    active_preset: str = "custom1"
    mode_presets: dict = field(default_factory=_default_mode_presets)
    presets: dict = field(default_factory=dict)  # "custom1".."custom3" only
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
        _slot_labels = {"custom1": "Custom 1", "custom2": "Custom 2", "custom3": "Custom 3"}
        if path is None:
            return cls(presets={
                slot: replace(DEFAULT_PRESET, label=label)
                for slot, label in _slot_labels.items()
            })
        with open(path) as f:
            data = json.load(f)

        active_preset = data.get("active_preset", "custom1")
        if active_preset not in PRESET_IDS:
            raise KeyError(f"unknown active_preset: {active_preset!r}")

        # Always materialise all three custom slots, even when the file
        # omits one -- preset() and the mode watcher index without a
        # KeyError. "default" is never read from disk (D-02/D-04): a stray
        # presets.default key is dropped and reported before the custom
        # slots are built.
        presets_data = dict(data.get("presets", {}))
        if "default" in presets_data:
            presets_data.pop("default")
            log.info("presets.default in config.json is ignored -- the "
                      "default preset is built in and cannot be overridden")

        presets = {}
        for slot, default_label in _slot_labels.items():
            slot_data = dict(presets_data.get(slot, {}))
            label = slot_data.pop("label", default_label)
            # Any field absent from the file (or the whole slot omitted)
            # is filled from DEFAULT_PRESET's physics values, not bare
            # Preset() defaults -- dataclasses.replace() does this for us.
            presets[slot] = replace(DEFAULT_PRESET, label=label, **slot_data)

        mode_presets_in = data.get("mode_presets", {})
        mode_presets = {
            "desktop": mode_presets_in.get("desktop"),
            "gamescope": mode_presets_in.get("gamescope"),
        }

        return cls(
            version=data.get("version", 2),
            active_preset=active_preset,
            mode_presets=mode_presets,
            presets=presets,
            tick=data.get("tick", 0.008),
            device_filter=data.get("device_filter", ""),
            grab_in_gamescope=data.get("grab_in_gamescope", False),
            tap_max_duration=data.get("tap_max_duration", 0.18),
            tap_max_distance=data.get("tap_max_distance", 30.0),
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
        self._cfg = new
        self._mode_preset = None  # D-05: manual/mode override lasts until next reload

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
    """Holds EVIOCGRAB on the touchpad while gamescope (Game Mode) is running.

    In Game Mode Steam drives the cursor from the controller's hidraw
    stream; gamescope reading the raw evdev touchpad in parallel produces
    doubled input. Grabbing hides the node from gamescope's libinput while
    our own reader (same fd) keeps receiving events. On the desktop the
    grab is released so libinput/KWin handle the touchpad normally.
    """

    POLL = 2.0

    def __init__(self):
        super().__init__(daemon=True, name="grab-watcher")
        self._lock = threading.Lock()
        self._fd: int | None = None
        self._grabbed = False

    def set_fd(self, fd: int | None) -> None:
        with self._lock:
            self._fd = fd
            self._grabbed = False  # fresh fd starts ungrabbed

    def run(self) -> None:
        while True:
            want = gamescope_running()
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
            time.sleep(self.POLL)


def find_touchpad(cfg: AppConfig) -> evdev.DeviceInfo | None:
    for info in evdev.scan_devices():
        if not info.is_touchpad:
            continue
        if cfg.device_filter and cfg.device_filter not in info.name:
            continue
        return info
    return None


def read_loop(fd: int, tracker: TouchTracker, glider: Glider,
              mouse: VirtualMouse, holder: ConfigHolder) -> None:
    """Blocking-read the touchpad until the device disappears (OSError/EOF)."""
    suppress_tap = False  # a touch that killed a glide is a stop, not a click
    while True:
        buf = os.read(fd, evdev.EVENT_SIZE * 64)
        if not buf:
            return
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
        watcher = None
        if holder.get().grab_in_gamescope:
            watcher = GrabWatcher()
            watcher.start()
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
                if watcher is not None:
                    watcher.set_fd(fd)
                cfg = holder.get()
                preset = cfg.preset(cfg.active_preset)
                tracker = TouchTracker(preset.flick_threshold,
                                       tap_max_duration=cfg.tap_max_duration,
                                       tap_max_distance=cfg.tap_max_distance)
                read_loop(fd, tracker, glider, mouse, holder)
            except OSError as e:
                log.warning("device lost (%s); rescanning in 1s", e)
            finally:
                if watcher is not None:
                    watcher.set_fd(None)
                glider.cancel()
                os.close(fd)
            time.sleep(1.0)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="ggglide: touchpad cursor inertia daemon")
    p.add_argument("--config", help="path to JSON config")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    holder = ConfigHolder(AppConfig.load(args.config))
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
