"""ggglide daemon: touchpad flick -> cursor inertia.

  sudo python3 -m ggglide.glide [--config config.json]

Reader thread parses the touchpad stream through TouchTracker; Glider
thread plays glide_steps() into a uinput virtual mouse. Device loss
(sleep, InputPlumber re-creating nodes) triggers a rescan, not a crash.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import os
import sys
import threading
import time
from dataclasses import dataclass

from ggglide import evdev
from ggglide.physics import glide_steps
from ggglide.tracker import CANCEL, Flick, TouchTracker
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


def find_touchpad(cfg: Config) -> evdev.DeviceInfo | None:
    for info in evdev.scan_devices():
        if not info.is_touchpad:
            continue
        if cfg.device_filter and cfg.device_filter not in info.name:
            continue
        return info
    return None


def read_loop(fd: int, tracker: TouchTracker, glider: Glider) -> None:
    """Blocking-read the touchpad until the device disappears (OSError/EOF)."""
    while True:
        buf = os.read(fd, evdev.EVENT_SIZE * 64)
        if not buf:
            return
        for ev in evdev.parse_events(buf):
            result = tracker.feed(ev)
            if result is CANCEL:
                glider.cancel()
            elif isinstance(result, Flick):
                log.info("flick vx=%.0f vy=%.0f", result.vx, result.vy)
                glider.start_glide(result)


def run_daemon(cfg: Config) -> int:
    with VirtualMouse() as mouse:
        glider = Glider(mouse, cfg)
        glider.start()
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
                read_loop(fd, TouchTracker(cfg.flick_threshold), glider)
            except OSError as e:
                log.warning("device lost (%s); rescanning in 1s", e)
            finally:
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
