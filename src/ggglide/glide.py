"""ggglide daemon: touchpad flick -> cursor inertia.

  sudo python3 -m ggglide.glide [--config config.json]

Reader thread parses the touchpad stream through TouchTracker; Glider
thread plays glide_steps() into a uinput virtual mouse. Device loss
(sleep, InputPlumber re-creating nodes) triggers a rescan, not a crash.
"""
from __future__ import annotations

import argparse
import dataclasses
import fcntl
import json
import logging
import os
import sys
import threading
import time
from dataclasses import dataclass

from ggglide import evdev
from ggglide.gamescope import gamescope_running
from ggglide.physics import glide_steps
from ggglide.tracker import CANCEL, Flick, Tap, TouchTracker
from ggglide.uinput import VirtualMouse

log = logging.getLogger("ggglide")


@dataclass
class Config:
    flick_threshold: float = 1000.0  # touchpad units/sec
    friction: float = 3.0            # 1/sec
    stop_speed: float = 30.0         # px/sec
    max_speed: float = 8000.0        # px/sec
    speed_scale: float = 0.15        # touchpad units -> pixels
    tick: float = 0.008              # sec (~125 Hz)
    device_filter: str = ""          # substring of device name
    grab_in_gamescope: bool = False  # experimental: EVIOCGRAB touchpad in Game Mode.
    # On Legion Go 2 gamescope itself consumes the raw touchpad for its
    # cursor, so grabbing makes the pointer vanish — leave off there.
    tap_click_in_gamescope: bool = True  # synthesize BTN_LEFT clicks on tap in
    # Game Mode: the pad has no click hardware and gamescope has no
    # tap-to-click (the desktop has KDE's — never double it there).
    tap_max_duration: float = 0.18   # sec: longest touch that counts as a tap
    tap_max_distance: float = 30.0   # touchpad units: max travel for a tap

    @classmethod
    def load(cls, path: str | None) -> "Config":
        if path is None:
            return cls()
        with open(path) as f:
            data = json.load(f)
        known = {f.name for f in dataclasses.fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown config keys: {sorted(unknown)}")
        return cls(**data)


class Glider(threading.Thread):
    """Plays glide step iterators into the virtual mouse until cancelled."""

    def __init__(self, mouse: VirtualMouse, cfg: Config):
        super().__init__(daemon=True, name="glider")
        self._mouse = mouse
        self._cfg = cfg
        self._lock = threading.Lock()
        self._wakeup = threading.Event()
        self._steps = None

    def start_glide(self, flick: Flick) -> None:
        cfg = self._cfg
        steps = glide_steps(
            flick.vx * cfg.speed_scale,
            flick.vy * cfg.speed_scale,
            friction=cfg.friction,
            stop_speed=cfg.stop_speed,
            max_speed=cfg.max_speed,
            tick=cfg.tick,
        )
        with self._lock:
            self._steps = steps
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
                time.sleep(self._cfg.tick)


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


def find_touchpad(cfg: Config) -> evdev.DeviceInfo | None:
    for info in evdev.scan_devices():
        if not info.is_touchpad:
            continue
        if cfg.device_filter and cfg.device_filter not in info.name:
            continue
        return info
    return None


def read_loop(fd: int, tracker: TouchTracker, glider: Glider,
              mouse: VirtualMouse, cfg: Config) -> None:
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
                if (cfg.tap_click_in_gamescope and not suppress_tap
                        and gamescope_running()):
                    log.info("tap -> click")
                    try:
                        mouse.click()
                    except OSError as e:
                        log.error("mouse.click failed: %s", e)


def run_daemon(cfg: Config) -> int:
    with VirtualMouse() as mouse:
        glider = Glider(mouse, cfg)
        glider.start()
        watcher = None
        if cfg.grab_in_gamescope:
            watcher = GrabWatcher()
            watcher.start()
        while True:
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
                tracker = TouchTracker(cfg.flick_threshold,
                                       tap_max_duration=cfg.tap_max_duration,
                                       tap_max_distance=cfg.tap_max_distance)
                read_loop(fd, tracker, glider, mouse, cfg)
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
    cfg = Config.load(args.config)
    log.info("config: %s", cfg)
    try:
        return run_daemon(cfg)
    except KeyboardInterrupt:
        log.info("interrupted, exiting")
        return 0


if __name__ == "__main__":
    sys.exit(main())
