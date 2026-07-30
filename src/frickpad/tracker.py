"""Touch event state machine: InputEvents in, Flick/CANCEL out. No I/O."""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

from frickpad import evdev
from frickpad.physics import flick_velocity

CANCEL = "cancel"
BUFFER_SECONDS = 0.1
_CANCEL_BUTTONS = {evdev.BTN_LEFT, evdev.BTN_RIGHT, evdev.BTN_MIDDLE}


@dataclass(frozen=True)
class Flick:
    vx: float
    vy: float


@dataclass(frozen=True)
class Tap:
    """Short, near-stationary touch — a click candidate (no button hardware)."""


class TouchTracker:
    def __init__(self, flick_threshold: float, window: float = 0.04,
                 tap_max_duration: float = 0.18, tap_max_distance: float = 30.0):
        self.flick_threshold = flick_threshold
        self.window = window
        self.tap_max_duration = tap_max_duration
        self.tap_max_distance = tap_max_distance
        self._samples: deque[tuple[float, float, float]] = deque()
        self._touching = False
        self._touch_start_ts: float | None = None
        self._first_sample: tuple[float, float] | None = None
        self._slot = 0
        self._seen_mt = False
        self._x: float | None = None
        self._y: float | None = None

    @property
    def is_touching(self) -> bool:
        """True while a finger is down (between BTN_TOUCH down and up).

        Read-only accessor over the existing private touch flag -- purely
        additive, no state-machine behaviour change. This is the idle gate
        glide.py's tracker-rebuild helper uses to make sure a config reload
        never disturbs a gesture already in progress (RESEARCH.md Pitfall 4).
        """
        return self._touching

    def feed(self, ev: evdev.InputEvent):
        if ev.type == evdev.EV_KEY:
            return self._feed_key(ev)
        if ev.type == evdev.EV_REL and ev.code in (evdev.REL_WHEEL, evdev.REL_HWHEEL):
            return CANCEL
        if ev.type == evdev.EV_ABS:
            self._feed_abs(ev)
            return None
        if ev.type == evdev.EV_SYN and ev.code == evdev.SYN_REPORT:
            self._feed_syn(ev)
            return None
        return None

    def _feed_key(self, ev: evdev.InputEvent):
        if ev.code == evdev.BTN_TOUCH:
            if ev.value == 1:
                self._touching = True
                self._touch_start_ts = ev.ts
                self._first_sample = None
                self._samples.clear()
                self._x = None
                self._y = None
                return CANCEL
            self._touching = False
            vx, vy = flick_velocity(list(self._samples), self.window)
            if self._first_sample is not None and self._samples:
                dx = self._samples[-1][1] - self._first_sample[0]
                dy = self._samples[-1][2] - self._first_sample[1]
                displacement = math.hypot(dx, dy)
            else:
                displacement = 0.0
            start_ts = self._touch_start_ts
            self._samples.clear()
            if math.hypot(vx, vy) >= self.flick_threshold:
                return Flick(vx, vy)
            if (start_ts is not None
                    and ev.ts - start_ts <= self.tap_max_duration
                    and displacement <= self.tap_max_distance):
                return Tap()
            return None
        if ev.code in _CANCEL_BUTTONS and ev.value == 1:
            return CANCEL
        return None

    def _feed_abs(self, ev: evdev.InputEvent) -> None:
        if ev.code == evdev.ABS_MT_SLOT:
            self._slot = ev.value
            return
        if ev.code in (evdev.ABS_MT_POSITION_X, evdev.ABS_MT_POSITION_Y):
            self._seen_mt = True
            if self._slot != 0:
                return
            if ev.code == evdev.ABS_MT_POSITION_X:
                self._x = float(ev.value)
            else:
                self._y = float(ev.value)
            return
        if not self._seen_mt:
            if ev.code == evdev.ABS_X:
                self._x = float(ev.value)
            elif ev.code == evdev.ABS_Y:
                self._y = float(ev.value)

    def _feed_syn(self, ev: evdev.InputEvent) -> None:
        if self._touching and self._x is not None and self._y is not None:
            if self._first_sample is None:
                self._first_sample = (self._x, self._y)
            self._samples.append((ev.ts, self._x, self._y))
            while self._samples and ev.ts - self._samples[0][0] > BUFFER_SECONDS:
                self._samples.popleft()
