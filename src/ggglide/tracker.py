"""Touch event state machine: InputEvents in, Flick/CANCEL out. No I/O."""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

from ggglide import evdev
from ggglide.physics import flick_velocity

CANCEL = "cancel"
BUFFER_SECONDS = 0.1
_CANCEL_BUTTONS = {evdev.BTN_LEFT, evdev.BTN_RIGHT, evdev.BTN_MIDDLE}


@dataclass(frozen=True)
class Flick:
    vx: float
    vy: float


class TouchTracker:
    def __init__(self, flick_threshold: float, window: float = 0.04):
        self.flick_threshold = flick_threshold
        self.window = window
        self._samples: deque[tuple[float, float, float]] = deque()
        self._touching = False
        self._slot = 0
        self._seen_mt = False
        self._x: float | None = None
        self._y: float | None = None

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
                self._samples.clear()
                return CANCEL
            self._touching = False
            vx, vy = flick_velocity(list(self._samples), self.window)
            self._samples.clear()
            if math.hypot(vx, vy) >= self.flick_threshold:
                return Flick(vx, vy)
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
            self._samples.append((ev.ts, self._x, self._y))
            while self._samples and ev.ts - self._samples[0][0] > BUFFER_SECONDS:
                self._samples.popleft()
