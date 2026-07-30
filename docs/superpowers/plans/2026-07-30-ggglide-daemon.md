*This project was renamed to FrickPad on 2026-07-30; occurrences of the former name below refer to this project under that name, except the IOrot link, which points at the unrelated upstream.*

# ggglide Daemon (MVP) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pure-Python daemon for SteamOS (Legion Go 2) that gives the touchpad cursor inertia after a flick, plus a diagnostics CLI and deploy tooling.

**Architecture:** A small package `ggglide` with strict layering: `evdev.py` (kernel input protocol: struct parsing, ioctl numbers, device scanning), `physics.py` (pure math: velocity estimation, friction decay), `tracker.py` (pure state machine: events in → flick/cancel out), `uinput.py` (virtual mouse), `diag.py` (diagnostics CLI), `glide.py` (daemon wiring: threads + config). All physics and state-machine logic is testable on macOS; only device I/O requires the Linux device.

**Tech Stack:** Python ≥ 3.10, stdlib only at runtime. `pytest` for dev-time tests on macOS. `rsync`/`ssh` for deploy.

## Global Constraints

- Runtime code (`src/ggglide/*`) imports **stdlib only** — no pip dependencies (spec: must run on stock SteamOS Python).
- Target Python ≥ 3.10 (SteamOS 3.x ships ≥ 3.10); do not use `match` statements or 3.11+-only APIs.
- Binary layout assumes x86_64 Linux: `struct input_event` is 24 bytes, format `'llHHi'` (native alignment).
- The virtual mouse device MUST be named exactly `ggglide virtual mouse` (spec: user sets a flat accel profile for it by name in KDE).
- Modules must import cleanly on macOS (no `/dev` access at import time) — tests run on the dev machine.
- Every commit message follows `type: summary` (feat/test/docs/chore) and ends with the `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>` trailer.

## File Structure

```
src/ggglide/__init__.py     — empty package marker
src/ggglide/evdev.py        — event codes, InputEvent parse/pack, ioctl helpers, device scan
src/ggglide/physics.py      — flick_velocity(), glide_steps()  (pure functions)
src/ggglide/tracker.py      — TouchTracker state machine (pure, no I/O)
src/ggglide/uinput.py       — VirtualMouse (/dev/uinput)
src/ggglide/diag.py         — CLI: list devices, grab-probe, record stream
src/ggglide/glide.py        — Config + daemon main (reader thread + glider thread)
tests/test_evdev.py         — parse/pack, ioctl numbers, bitmask decode
tests/test_physics.py       — velocity + decay math
tests/test_tracker.py       — flick/cancel state machine
tests/test_config.py        — config load/defaults
deploy.sh                   — rsync to device
setup.md                    — device setup + manual test checklist
```

---

### Task 1: Package scaffolding + input_event parse/pack

**Files:**
- Create: `src/ggglide/__init__.py` (empty)
- Create: `src/ggglide/evdev.py`
- Create: `tests/test_evdev.py`
- Create: `pytest.ini`

**Interfaces:**
- Consumes: nothing (first task).
- Produces (used by every later task):
  - `InputEvent` — frozen dataclass, fields `ts: float`, `type: int`, `code: int`, `value: int`
  - `EVENT_SIZE: int = 24`, `EVENT_FORMAT: str = 'llHHi'`
  - `parse_events(buf: bytes) -> list[InputEvent]` — parses N×24 bytes; ignores a trailing partial record
  - `pack_event(ts: float, type_: int, code: int, value: int) -> bytes` — inverse of parse
  - Constants: `EV_SYN=0x00, EV_KEY=0x01, EV_REL=0x02, EV_ABS=0x03, SYN_REPORT=0, BTN_LEFT=0x110, BTN_RIGHT=0x111, BTN_MIDDLE=0x112, BTN_TOUCH=0x14a, BTN_TOOL_FINGER=0x145, REL_X=0x00, REL_Y=0x01, REL_WHEEL=0x08, REL_HWHEEL=0x06, ABS_X=0x00, ABS_Y=0x01, ABS_MT_SLOT=0x2f, ABS_MT_POSITION_X=0x35, ABS_MT_POSITION_Y=0x36, ABS_MT_TRACKING_ID=0x39`

- [ ] **Step 1: Create scaffolding**

`src/ggglide/__init__.py` — empty file. `pytest.ini`:

```ini
[pytest]
testpaths = tests
pythonpath = src
```

- [ ] **Step 2: Write the failing test**

`tests/test_evdev.py`:

```python
import struct

from ggglide import evdev


def make_raw(ts, type_, code, value):
    sec = int(ts)
    usec = int(round((ts - sec) * 1_000_000))
    return struct.pack(evdev.EVENT_FORMAT, sec, usec, type_, code, value)


def test_parse_single_event():
    raw = make_raw(12.5, evdev.EV_KEY, evdev.BTN_TOUCH, 1)
    events = evdev.parse_events(raw)
    assert len(events) == 1
    ev = events[0]
    assert ev.ts == 12.5
    assert ev.type == evdev.EV_KEY
    assert ev.code == evdev.BTN_TOUCH
    assert ev.value == 1


def test_parse_multiple_and_ignores_trailing_partial():
    raw = make_raw(1.0, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, 500)
    raw += make_raw(1.0, evdev.EV_SYN, evdev.SYN_REPORT, 0)
    raw += b"\x00" * 10  # partial record
    events = evdev.parse_events(raw)
    assert [e.code for e in events] == [evdev.ABS_MT_POSITION_X, evdev.SYN_REPORT]


def test_pack_roundtrip():
    raw = evdev.pack_event(3.25, evdev.EV_REL, evdev.REL_X, -7)
    ev = evdev.parse_events(raw)[0]
    assert (ev.ts, ev.type, ev.code, ev.value) == (3.25, evdev.EV_REL, evdev.REL_X, -7)


def test_negative_value_roundtrip():
    raw = evdev.pack_event(0.0, evdev.EV_REL, evdev.REL_Y, -32768)
    assert evdev.parse_events(raw)[0].value == -32768
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python3 -m pytest tests/test_evdev.py -v`
Expected: FAIL (ImportError / AttributeError — module doesn't exist yet)

- [ ] **Step 4: Write minimal implementation**

`src/ggglide/evdev.py`:

```python
"""Linux evdev protocol: event parsing, ioctl numbers, device scanning.

Binary layout assumes x86_64 Linux (struct input_event = 24 bytes).
Importable on any OS; nothing touches /dev at import time.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

EVENT_FORMAT = "llHHi"
EVENT_SIZE = struct.calcsize(EVENT_FORMAT)  # 24 on x86_64

# Event types
EV_SYN = 0x00
EV_KEY = 0x01
EV_REL = 0x02
EV_ABS = 0x03

SYN_REPORT = 0

# Keys / buttons
BTN_LEFT = 0x110
BTN_RIGHT = 0x111
BTN_MIDDLE = 0x112
BTN_TOOL_FINGER = 0x145
BTN_TOUCH = 0x14A

# Relative axes
REL_X = 0x00
REL_Y = 0x01
REL_HWHEEL = 0x06
REL_WHEEL = 0x08

# Absolute axes
ABS_X = 0x00
ABS_Y = 0x01
ABS_MT_SLOT = 0x2F
ABS_MT_POSITION_X = 0x35
ABS_MT_POSITION_Y = 0x36
ABS_MT_TRACKING_ID = 0x39


@dataclass(frozen=True)
class InputEvent:
    ts: float
    type: int
    code: int
    value: int


def parse_events(buf: bytes) -> list[InputEvent]:
    events = []
    for off in range(0, len(buf) - EVENT_SIZE + 1, EVENT_SIZE):
        sec, usec, type_, code, value = struct.unpack_from(EVENT_FORMAT, buf, off)
        events.append(InputEvent(sec + usec / 1_000_000, type_, code, value))
    return events


def pack_event(ts: float, type_: int, code: int, value: int) -> bytes:
    sec = int(ts)
    usec = int(round((ts - sec) * 1_000_000))
    return struct.pack(EVENT_FORMAT, sec, usec, type_, code, value)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python3 -m pytest tests/test_evdev.py -v`
Expected: 4 PASS

- [ ] **Step 6: Commit**

```bash
git add pytest.ini src/ggglide/__init__.py src/ggglide/evdev.py tests/test_evdev.py
git commit -m "feat: evdev event parsing and constants"
```

---

### Task 2: ioctl numbers + capability bitmask decode

**Files:**
- Modify: `src/ggglide/evdev.py` (append)
- Modify: `tests/test_evdev.py` (append)

**Interfaces:**
- Consumes: constants from Task 1.
- Produces (used by Tasks 4–6):
  - `ioc(dir_: int, type_: str, nr: int, size: int) -> int` — Linux `_IOC` macro; `dir_`: 0=none, 1=write, 2=read
  - `IOC_READ = 2`, `IOC_WRITE = 1`
  - `eviocgname(length: int) -> int`, `eviocgbit(ev_type: int, length: int) -> int` — ioctl numbers
  - `EVIOCGRAB: int` (== `0x40044590`)
  - `decode_bits(buf: bytes) -> set[int]` — set of bit indices set in a little-endian bitmask buffer

- [ ] **Step 1: Write the failing test**

Append to `tests/test_evdev.py`:

```python
def test_ioctl_numbers_match_kernel_headers():
    # Known-good values computed from linux/input.h and linux/uinput.h macros
    assert evdev.EVIOCGRAB == 0x40044590
    assert evdev.eviocgname(256) == 0x81004506
    assert evdev.eviocgbit(evdev.EV_KEY, 96) == 0x80604521
    # uinput numbers, used in Task 5
    assert evdev.ioc(evdev.IOC_WRITE, "U", 100, 4) == 0x40045564  # UI_SET_EVBIT
    assert evdev.ioc(0, "U", 1, 0) == 0x00005501  # UI_DEV_CREATE


def test_decode_bits():
    # bit 0 and bit 9 set: bytes 0b00000001, 0b00000010
    assert evdev.decode_bits(bytes([0b00000001, 0b00000010])) == {0, 9}
    assert evdev.decode_bits(b"\x00\x00") == set()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_evdev.py -v -k "ioctl or decode"`
Expected: FAIL with AttributeError

- [ ] **Step 3: Write minimal implementation**

Append to `src/ggglide/evdev.py`:

```python
# ----- ioctl plumbing (Linux _IOC macro) -----
IOC_WRITE = 1
IOC_READ = 2


def ioc(dir_: int, type_: str, nr: int, size: int) -> int:
    return (dir_ << 30) | (size << 16) | (ord(type_) << 8) | nr


def eviocgname(length: int) -> int:
    return ioc(IOC_READ, "E", 0x06, length)


def eviocgbit(ev_type: int, length: int) -> int:
    return ioc(IOC_READ, "E", 0x20 + ev_type, length)


EVIOCGRAB = ioc(IOC_WRITE, "E", 0x90, 4)


def decode_bits(buf: bytes) -> set[int]:
    bits = set()
    for byte_idx, byte in enumerate(buf):
        for bit in range(8):
            if byte & (1 << bit):
                bits.add(byte_idx * 8 + bit)
    return bits
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_evdev.py -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add src/ggglide/evdev.py tests/test_evdev.py
git commit -m "feat: ioctl number computation and capability bitmask decode"
```

---

### Task 3: Physics — flick velocity + glide decay

**Files:**
- Create: `src/ggglide/physics.py`
- Create: `tests/test_physics.py`

**Interfaces:**
- Consumes: nothing from other modules (pure math).
- Produces (used by Tasks 4 and 6):
  - `flick_velocity(samples: Sequence[tuple[float, float, float]], window: float = 0.04) -> tuple[float, float]` — samples are `(t, x, y)` in touchpad units; least-squares slope over samples within `window` seconds of the last sample; returns `(0.0, 0.0)` if fewer than 2 samples in window or time span < 5 ms
  - `glide_steps(vx: float, vy: float, *, friction: float, stop_speed: float, max_speed: float, tick: float) -> Iterator[tuple[int, int]]` — yields integer `(dx, dy)` per tick with fractional-remainder carry; initial speed clamped to `max_speed`; velocity decays by `exp(-friction * tick)` each tick; stops when speed < `stop_speed`; hard cap 2000 ticks

- [ ] **Step 1: Write the failing test**

`tests/test_physics.py`:

```python
import math

from ggglide.physics import flick_velocity, glide_steps


def linear_samples(vx, vy, n=10, dt=0.005, t0=100.0):
    return [(t0 + i * dt, vx * i * dt, vy * i * dt) for i in range(n)]


def test_flick_velocity_linear_motion():
    vx, vy = flick_velocity(linear_samples(1000.0, -400.0))
    assert math.isclose(vx, 1000.0, rel_tol=1e-6)
    assert math.isclose(vy, -400.0, rel_tol=1e-6)


def test_flick_velocity_uses_only_recent_window():
    # Old samples move fast, recent 40 ms are stationary -> velocity ~ 0
    old = [(100.0 + i * 0.005, 5000.0 * i * 0.005, 0.0) for i in range(5)]
    recent = [(100.2 + i * 0.005, 999.0, 0.0) for i in range(10)]
    vx, vy = flick_velocity(old + recent, window=0.04)
    assert abs(vx) < 1.0 and abs(vy) < 1.0


def test_flick_velocity_too_few_samples():
    assert flick_velocity([(1.0, 10.0, 10.0)]) == (0.0, 0.0)
    assert flick_velocity([]) == (0.0, 0.0)


def test_flick_velocity_zero_time_span():
    samples = [(1.0, 0.0, 0.0), (1.0, 50.0, 50.0)]
    assert flick_velocity(samples) == (0.0, 0.0)


def test_glide_steps_total_distance_matches_integral():
    # Integral of v0*exp(-f*t) dt from 0..inf = v0/f
    steps = list(glide_steps(1000.0, 0.0, friction=4.0,
                             stop_speed=10.0, max_speed=99999.0, tick=0.008))
    total_dx = sum(dx for dx, _ in steps)
    assert abs(total_dx - 1000.0 / 4.0) < 15.0  # tolerance: discrete + stop_speed cutoff
    assert all(dy == 0 for _, dy in steps)


def test_glide_steps_clamps_to_max_speed():
    fast = list(glide_steps(100000.0, 0.0, friction=4.0,
                            stop_speed=10.0, max_speed=2000.0, tick=0.008))
    capped = list(glide_steps(2000.0, 0.0, friction=4.0,
                              stop_speed=10.0, max_speed=2000.0, tick=0.008))
    assert sum(dx for dx, _ in fast) == sum(dx for dx, _ in capped)


def test_glide_steps_below_stop_speed_yields_nothing():
    assert list(glide_steps(5.0, 5.0, friction=4.0,
                            stop_speed=100.0, max_speed=2000.0, tick=0.008)) == []


def test_glide_steps_terminates_with_zero_friction():
    steps = list(glide_steps(1000.0, 0.0, friction=0.0,
                             stop_speed=10.0, max_speed=2000.0, tick=0.008))
    assert len(steps) == 2000  # hard cap prevents infinite glide


def test_glide_steps_carries_fractional_remainder():
    # 30 px/s at 8 ms tick = 0.24 px/tick; over many ticks pixels must not be lost
    steps = list(glide_steps(30.0, 0.0, friction=0.0,
                             stop_speed=1.0, max_speed=2000.0, tick=0.008))
    assert sum(dx for dx, _ in steps) >= 400  # ~0.24*2000=480 minus rounding slack
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_physics.py -v`
Expected: FAIL with ModuleNotFoundError

- [ ] **Step 3: Write minimal implementation**

`src/ggglide/physics.py`:

```python
"""Pure math for flick detection and glide decay. No I/O."""
from __future__ import annotations

import math
from typing import Iterator, Sequence

MAX_TICKS = 2000
MIN_SPAN = 0.005  # seconds; below this, velocity is noise


def flick_velocity(
    samples: Sequence[tuple[float, float, float]], window: float = 0.04
) -> tuple[float, float]:
    if len(samples) < 2:
        return (0.0, 0.0)
    t_last = samples[-1][0]
    recent = [s for s in samples if t_last - s[0] <= window]
    if len(recent) < 2:
        return (0.0, 0.0)
    ts = [s[0] for s in recent]
    if max(ts) - min(ts) < MIN_SPAN:
        return (0.0, 0.0)
    n = len(recent)
    mean_t = sum(ts) / n
    denom = sum((t - mean_t) ** 2 for t in ts)
    if denom == 0.0:
        return (0.0, 0.0)
    mean_x = sum(s[1] for s in recent) / n
    mean_y = sum(s[2] for s in recent) / n
    vx = sum((s[0] - mean_t) * (s[1] - mean_x) for s in recent) / denom
    vy = sum((s[0] - mean_t) * (s[2] - mean_y) for s in recent) / denom
    return (vx, vy)


def glide_steps(
    vx: float,
    vy: float,
    *,
    friction: float,
    stop_speed: float,
    max_speed: float,
    tick: float,
) -> Iterator[tuple[int, int]]:
    speed = math.hypot(vx, vy)
    if speed < stop_speed or speed == 0.0:
        return
    if speed > max_speed:
        scale = max_speed / speed
        vx, vy = vx * scale, vy * scale
        speed = max_speed
    decay = math.exp(-friction * tick)
    carry_x = carry_y = 0.0
    for _ in range(MAX_TICKS):
        if math.hypot(vx, vy) < stop_speed:
            return
        carry_x += vx * tick
        carry_y += vy * tick
        dx, dy = int(carry_x), int(carry_y)
        carry_x -= dx
        carry_y -= dy
        yield (dx, dy)
        vx *= decay
        vy *= decay
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_physics.py -v`
Expected: 9 PASS

- [ ] **Step 5: Commit**

```bash
git add src/ggglide/physics.py tests/test_physics.py
git commit -m "feat: flick velocity estimation and glide decay physics"
```

---

### Task 4: TouchTracker state machine

**Files:**
- Create: `src/ggglide/tracker.py`
- Create: `tests/test_tracker.py`

**Interfaces:**
- Consumes: `InputEvent` and event constants from `ggglide.evdev` (Task 1); `flick_velocity` from `ggglide.physics` (Task 3).
- Produces (used by Task 6):
  - `Flick` — frozen dataclass, fields `vx: float`, `vy: float` (touchpad units/sec)
  - `CANCEL: str = "cancel"` — sentinel returned to kill an active glide
  - `TouchTracker(flick_threshold: float, window: float = 0.04)` with method `feed(ev: InputEvent) -> Flick | str | None`:
    - `BTN_TOUCH value=1` → touching starts, buffer cleared, returns `CANCEL` (a new touch always kills a running glide)
    - `ABS_MT_SLOT` → tracks current slot; positions only recorded for slot 0
    - `ABS_MT_POSITION_X/Y` (fallback `ABS_X/Y` when no MT events seen) → pending position
    - `SYN_REPORT` while touching with known x and y → appends `(ts, x, y)` sample, prunes samples older than 100 ms
    - `BTN_TOUCH value=0` → computes velocity; returns `Flick` if `hypot(vx, vy) >= flick_threshold`, else `None`; buffer cleared
    - `BTN_LEFT/RIGHT/MIDDLE value=1` or any `REL_WHEEL/REL_HWHEEL` → returns `CANCEL`
    - anything else → `None`

- [ ] **Step 1: Write the failing test**

`tests/test_tracker.py`:

```python
from ggglide import evdev
from ggglide.tracker import CANCEL, Flick, TouchTracker


def ev(ts, type_, code, value):
    return evdev.InputEvent(ts, type_, code, value)


def swipe(tracker, t0=10.0, n=8, dt=0.005, vx=2000.0, vy=0.0, x0=100, y0=100):
    """Feed a touch-down, n moving frames, then release. Returns feed() result of release."""
    tracker.feed(ev(t0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    t = t0
    for i in range(n):
        t = t0 + i * dt
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, int(x0 + vx * i * dt)))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_Y, int(y0 + vy * i * dt)))
        tracker.feed(ev(t, evdev.EV_SYN, evdev.SYN_REPORT, 0))
    return tracker.feed(ev(t, evdev.EV_KEY, evdev.BTN_TOUCH, 0))


def test_fast_swipe_produces_flick():
    result = swipe(TouchTracker(flick_threshold=500.0), vx=2000.0)
    assert isinstance(result, Flick)
    assert result.vx > 1500.0
    assert abs(result.vy) < 200.0


def test_slow_swipe_produces_no_flick():
    assert swipe(TouchTracker(flick_threshold=500.0), vx=100.0) is None


def test_touch_down_cancels():
    tracker = TouchTracker(flick_threshold=500.0)
    assert tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1)) == CANCEL


def test_button_click_cancels():
    tracker = TouchTracker(flick_threshold=500.0)
    assert tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_LEFT, 1)) == CANCEL
    assert tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_LEFT, 0)) is None  # release: no


def test_scroll_cancels():
    tracker = TouchTracker(flick_threshold=500.0)
    assert tracker.feed(ev(1.0, evdev.EV_REL, evdev.REL_WHEEL, -1)) == CANCEL


def test_second_finger_slot_ignored():
    tracker = TouchTracker(flick_threshold=500.0)
    tracker.feed(ev(10.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    for i in range(8):
        t = 10.0 + i * 0.005
        # slot 0 stationary
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_SLOT, 0))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, 100))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_Y, 100))
        # slot 1 flying
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_SLOT, 1))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, 100 + i * 50))
        tracker.feed(ev(t, evdev.EV_SYN, evdev.SYN_REPORT, 0))
    result = tracker.feed(ev(10.04, evdev.EV_KEY, evdev.BTN_TOUCH, 0))
    assert result is None  # slot 0 didn't move -> no flick


def test_fallback_to_abs_xy_without_mt():
    tracker = TouchTracker(flick_threshold=500.0)
    tracker.feed(ev(10.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    t = 10.0
    for i in range(8):
        t = 10.0 + i * 0.005
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_X, int(100 + 2000 * i * 0.005)))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_Y, 100))
        tracker.feed(ev(t, evdev.EV_SYN, evdev.SYN_REPORT, 0))
    result = tracker.feed(ev(t, evdev.EV_KEY, evdev.BTN_TOUCH, 0))
    assert isinstance(result, Flick)


def test_second_swipe_not_polluted_by_first():
    tracker = TouchTracker(flick_threshold=500.0)
    assert isinstance(swipe(tracker, t0=10.0, vx=2000.0), Flick)
    assert swipe(tracker, t0=20.0, vx=100.0) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_tracker.py -v`
Expected: FAIL with ModuleNotFoundError

- [ ] **Step 3: Write minimal implementation**

`src/ggglide/tracker.py`:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_tracker.py -v`
Expected: 8 PASS

- [ ] **Step 5: Run full suite, then commit**

Run: `python3 -m pytest -v` — all green.

```bash
git add src/ggglide/tracker.py tests/test_tracker.py
git commit -m "feat: touch tracker state machine (flick/cancel detection)"
```

---

### Task 5: uinput virtual mouse

**Files:**
- Create: `src/ggglide/uinput.py`
- Modify: `tests/test_evdev.py` (append one packing test)

**Interfaces:**
- Consumes: `ioc`, `IOC_WRITE`, `pack_event`, `EV_*`/`REL_*`/`BTN_LEFT`, `SYN_REPORT` from `ggglide.evdev`.
- Produces (used by Task 6):
  - `pack_uinput_setup(name: str) -> bytes` — 92-byte `struct uinput_setup` (input_id: bustype=0x03 USB, vendor=0x6767, product=0x6767, version=1; name padded to 80 bytes; ff_effects_max=0)
  - `VirtualMouse(name: str = "ggglide virtual mouse")` — opens `/dev/uinput` in `__init__` (Linux only), methods `move(dx: int, dy: int) -> None` and `close() -> None`; context-manager support (`__enter__`/`__exit__`)

- [ ] **Step 1: Write the failing test**

Append to `tests/test_evdev.py`:

```python
def test_pack_uinput_setup_layout():
    from ggglide.uinput import pack_uinput_setup

    buf = pack_uinput_setup("ggglide virtual mouse")
    assert len(buf) == 92
    bustype, vendor, product, version = struct.unpack_from("<HHHH", buf, 0)
    assert bustype == 0x03
    name = buf[8:88].split(b"\x00", 1)[0].decode()
    assert name == "ggglide virtual mouse"
    assert struct.unpack_from("<I", buf, 88)[0] == 0  # ff_effects_max
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_evdev.py -v -k uinput`
Expected: FAIL with ModuleNotFoundError

- [ ] **Step 3: Write implementation**

`src/ggglide/uinput.py`:

```python
"""Virtual relative mouse via /dev/uinput. Linux-only at runtime,
importable anywhere (device opened in VirtualMouse.__init__, not at import)."""
from __future__ import annotations

import fcntl
import os
import struct
import time

from ggglide import evdev

UINPUT_MAX_NAME_SIZE = 80
UI_DEV_CREATE = evdev.ioc(0, "U", 1, 0)
UI_DEV_DESTROY = evdev.ioc(0, "U", 2, 0)
UI_DEV_SETUP = evdev.ioc(evdev.IOC_WRITE, "U", 3, 92)
UI_SET_EVBIT = evdev.ioc(evdev.IOC_WRITE, "U", 100, 4)
UI_SET_KEYBIT = evdev.ioc(evdev.IOC_WRITE, "U", 101, 4)
UI_SET_RELBIT = evdev.ioc(evdev.IOC_WRITE, "U", 102, 4)

BUS_USB = 0x03


def pack_uinput_setup(name: str) -> bytes:
    raw_name = name.encode()[: UINPUT_MAX_NAME_SIZE - 1]
    return struct.pack(
        "<HHHH80sI",
        BUS_USB, 0x6767, 0x6767, 1,
        raw_name.ljust(UINPUT_MAX_NAME_SIZE, b"\x00"),
        0,
    )


class VirtualMouse:
    def __init__(self, name: str = "ggglide virtual mouse"):
        self._fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self._fd, UI_SET_EVBIT, evdev.EV_REL)
            fcntl.ioctl(self._fd, UI_SET_RELBIT, evdev.REL_X)
            fcntl.ioctl(self._fd, UI_SET_RELBIT, evdev.REL_Y)
            # At least one button so libinput/KDE classify us as a pointer
            fcntl.ioctl(self._fd, UI_SET_EVBIT, evdev.EV_KEY)
            fcntl.ioctl(self._fd, UI_SET_KEYBIT, evdev.BTN_LEFT)
            fcntl.ioctl(self._fd, UI_DEV_SETUP, pack_uinput_setup(name))
            fcntl.ioctl(self._fd, UI_DEV_CREATE)
        except Exception:
            os.close(self._fd)
            raise

    def move(self, dx: int, dy: int) -> None:
        now = time.time()
        buf = (
            evdev.pack_event(now, evdev.EV_REL, evdev.REL_X, dx)
            + evdev.pack_event(now, evdev.EV_REL, evdev.REL_Y, dy)
            + evdev.pack_event(now, evdev.EV_SYN, evdev.SYN_REPORT, 0)
        )
        os.write(self._fd, buf)

    def close(self) -> None:
        try:
            fcntl.ioctl(self._fd, UI_DEV_DESTROY)
        finally:
            os.close(self._fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_evdev.py -v`
Expected: all PASS (VirtualMouse itself is device-verified in Task 8's checklist)

- [ ] **Step 5: Commit**

```bash
git add src/ggglide/uinput.py tests/test_evdev.py
git commit -m "feat: uinput virtual mouse"
```

---

### Task 6: Device scanning + diag CLI

**Files:**
- Modify: `src/ggglide/evdev.py` (append scanning)
- Create: `src/ggglide/diag.py`
- Modify: `tests/test_evdev.py` (append candidate-classification test)

**Interfaces:**
- Consumes: everything from Tasks 1–2.
- Produces (used by Task 7):
  - `DeviceInfo` — dataclass: `path: str`, `name: str`, `abs_codes: set[int]`, `key_codes: set[int]`; property `is_touchpad: bool` — True when `ABS_MT_POSITION_X` and `ABS_MT_POSITION_Y` in `abs_codes` **and** `BTN_TOUCH` in `key_codes`
  - `probe_device(fd: int, path: str) -> DeviceInfo` — reads name + EV_ABS/EV_KEY capability masks via ioctl
  - `scan_devices() -> list[DeviceInfo]` — probes every `/dev/input/event*`; skips devices that raise `OSError`
  - `grab_probe(fd: int) -> bool` — tries `EVIOCGRAB`; True if grab succeeded (releases immediately), False if `EBUSY` (someone else holds it)

- [ ] **Step 1: Write the failing test**

Append to `tests/test_evdev.py`:

```python
def test_deviceinfo_touchpad_classification():
    tp = evdev.DeviceInfo(
        path="/dev/input/event5", name="Touchpad",
        abs_codes={evdev.ABS_MT_POSITION_X, evdev.ABS_MT_POSITION_Y, evdev.ABS_X},
        key_codes={evdev.BTN_TOUCH, evdev.BTN_LEFT},
    )
    mouse = evdev.DeviceInfo(
        path="/dev/input/event6", name="Mouse",
        abs_codes=set(), key_codes={evdev.BTN_LEFT},
    )
    assert tp.is_touchpad
    assert not mouse.is_touchpad
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_evdev.py -v -k deviceinfo`
Expected: FAIL with AttributeError

- [ ] **Step 3: Write implementation**

Append to `src/ggglide/evdev.py`:

```python
# ----- device scanning (Linux-only at call time) -----
import errno
import fcntl
import glob
import os
from dataclasses import field


@dataclass
class DeviceInfo:
    path: str
    name: str
    abs_codes: set[int] = field(default_factory=set)
    key_codes: set[int] = field(default_factory=set)

    @property
    def is_touchpad(self) -> bool:
        return (
            ABS_MT_POSITION_X in self.abs_codes
            and ABS_MT_POSITION_Y in self.abs_codes
            and BTN_TOUCH in self.key_codes
        )


def probe_device(fd: int, path: str) -> DeviceInfo:
    name_buf = bytearray(256)
    fcntl.ioctl(fd, eviocgname(len(name_buf)), name_buf)
    name = name_buf.split(b"\x00", 1)[0].decode(errors="replace")

    abs_buf = bytearray(8)   # ABS_MAX=0x3f -> 8 bytes
    fcntl.ioctl(fd, eviocgbit(EV_ABS, len(abs_buf)), abs_buf)
    key_buf = bytearray(96)  # KEY_MAX=0x2ff -> 96 bytes
    fcntl.ioctl(fd, eviocgbit(EV_KEY, len(key_buf)), key_buf)

    return DeviceInfo(path, name, decode_bits(abs_buf), decode_bits(key_buf))


def scan_devices() -> list[DeviceInfo]:
    infos = []
    for path in sorted(glob.glob("/dev/input/event*")):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            continue
        try:
            infos.append(probe_device(fd, path))
        except OSError:
            pass
        finally:
            os.close(fd)
    return infos


def grab_probe(fd: int) -> bool:
    try:
        fcntl.ioctl(fd, EVIOCGRAB, 1)
    except OSError as e:
        if e.errno == errno.EBUSY:
            return False
        raise
    fcntl.ioctl(fd, EVIOCGRAB, 0)
    return True
```

`src/ggglide/diag.py`:

```python
"""Diagnostics CLI.

  sudo python3 -m ggglide.diag                          # list devices, IP status
  sudo python3 -m ggglide.diag --record /dev/input/eventN --out swipe.bin --seconds 10
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

from ggglide import evdev


def inputplumber_status() -> str:
    try:
        out = subprocess.run(
            ["systemctl", "is-active", "inputplumber"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
        return out or "unknown"
    except Exception:
        return "unknown (systemctl unavailable)"


def cmd_list() -> None:
    print(f"InputPlumber service: {inputplumber_status()}\n")
    for info in evdev.scan_devices():
        tag = "  <-- TOUCHPAD CANDIDATE" if info.is_touchpad else ""
        print(f"{info.path}: {info.name!r}{tag}")
        if info.is_touchpad:
            try:
                fd = os.open(info.path, os.O_RDONLY | os.O_NONBLOCK)
                try:
                    grabbed = "FREE" if evdev.grab_probe(fd) else "GRABBED by another process"
                finally:
                    os.close(fd)
            except OSError as e:
                grabbed = f"unreadable ({e})"
            print(f"    grab check: {grabbed}")
            print(f"    has ABS_MT_SLOT: {evdev.ABS_MT_SLOT in info.abs_codes}")


def cmd_record(path: str, out: str, seconds: float) -> None:
    fd = os.open(path, os.O_RDONLY)
    deadline = time.time() + seconds
    n = 0
    print(f"Recording {path} for {seconds:.0f}s -> {out} ... move your finger now.")
    with open(out, "wb") as f:
        while time.time() < deadline:
            buf = os.read(fd, evdev.EVENT_SIZE * 64)
            f.write(buf)
            n += len(buf) // evdev.EVENT_SIZE
    os.close(fd)
    print(f"Recorded {n} events.")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="ggglide diagnostics")
    p.add_argument("--record", metavar="DEVICE", help="record raw events from DEVICE")
    p.add_argument("--out", default="events.bin", help="output file for --record")
    p.add_argument("--seconds", type=float, default=10.0)
    args = p.parse_args(argv)
    if args.record:
        cmd_record(args.record, args.out, args.seconds)
    else:
        cmd_list()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run tests + smoke-check CLI parses on macOS**

Run: `python3 -m pytest -v` — all PASS.
Run: `python3 -m ggglide.diag --help` (from repo root with `PYTHONPATH=src`)
Expected: usage text prints, exit 0. (`cmd_list` itself only works on Linux — device checklist in Task 8.)

- [ ] **Step 5: Commit**

```bash
git add src/ggglide/evdev.py src/ggglide/diag.py tests/test_evdev.py
git commit -m "feat: device scanning and diagnostics CLI"
```

---

### Task 7: Config + daemon wiring

**Files:**
- Create: `src/ggglide/glide.py`
- Create: `tests/test_config.py`
- Create: `config.example.json`

**Interfaces:**
- Consumes: `scan_devices`, `parse_events`, `EVENT_SIZE`, `DeviceInfo` from `ggglide.evdev`; `TouchTracker`, `Flick`, `CANCEL` from `ggglide.tracker`; `glide_steps` from `ggglide.physics`; `VirtualMouse` from `ggglide.uinput`.
- Produces:
  - `Config` — dataclass with defaults: `flick_threshold=1000.0` (touchpad units/s), `friction=3.0` (1/s), `stop_speed=30.0` (px/s), `max_speed=8000.0` (px/s), `speed_scale=0.15` (touchpad units → px), `tick=0.008` (s), `device_filter=""` (substring of device name, empty = any touchpad)
  - `Config.load(path: str | None) -> Config` — `None` → defaults; JSON file may set any subset; unknown keys → `ValueError`
  - `main(argv) -> int` — CLI: `python3 -m ggglide.glide [--config PATH]`

- [ ] **Step 1: Write the failing test**

`tests/test_config.py`:

```python
import json

import pytest

from ggglide.glide import Config


def test_defaults():
    cfg = Config.load(None)
    assert cfg.flick_threshold == 1000.0
    assert cfg.friction == 3.0
    assert cfg.tick == 0.008
    assert cfg.device_filter == ""


def test_partial_override(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"friction": 5.5, "device_filter": "Touchpad"}))
    cfg = Config.load(str(p))
    assert cfg.friction == 5.5
    assert cfg.device_filter == "Touchpad"
    assert cfg.flick_threshold == 1000.0  # untouched default


def test_unknown_key_rejected(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"frictoin": 5.5}))
    with pytest.raises(ValueError, match="frictoin"):
        Config.load(str(p))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_config.py -v`
Expected: FAIL with ModuleNotFoundError

- [ ] **Step 3: Write implementation**

`src/ggglide/glide.py`:

```python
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
                    self.cancel()
                    break
                self._mouse.move(*step)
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
    return run_daemon(cfg)


if __name__ == "__main__":
    sys.exit(main())
```

`config.example.json`:

```json
{
  "flick_threshold": 1000.0,
  "friction": 3.0,
  "stop_speed": 30.0,
  "max_speed": 8000.0,
  "speed_scale": 0.15,
  "tick": 0.008,
  "device_filter": ""
}
```

- [ ] **Step 4: Run tests + smoke-check CLI**

Run: `python3 -m pytest -v` — all PASS.
Run: `PYTHONPATH=src python3 -m ggglide.glide --help`
Expected: usage text, exit 0.

- [ ] **Step 5: Commit**

```bash
git add src/ggglide/glide.py tests/test_config.py config.example.json
git commit -m "feat: config and daemon wiring (reader + glider threads)"
```

---

### Task 8: Deploy script + setup.md

**Files:**
- Create: `deploy.sh`
- Create: `setup.md`

**Interfaces:**
- Consumes: the whole repo layout from Tasks 1–7.
- Produces: `./deploy.sh` (env `GLIDE_HOST`, default `deck@steamdeck.local`) → rsyncs `src/`, `config.example.json`, `setup.md` to `~/ggglide/` on the device.

- [ ] **Step 1: Write deploy.sh**

```bash
#!/usr/bin/env bash
# Deploy ggglide sources to the device. Usage:
#   GLIDE_HOST=deck@192.168.1.42 ./deploy.sh
set -euo pipefail

HOST="${GLIDE_HOST:-deck@steamdeck.local}"

rsync -av --delete \
  src/ config.example.json setup.md \
  "$HOST:ggglide/"

echo
echo "Deployed to $HOST:~/ggglide/"
echo "Diagnostics:  ssh -t $HOST 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.diag'"
echo "Run daemon:   ssh -t $HOST 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.glide'"
```

Then: `chmod +x deploy.sh`

Note: rsync copies `src/` **contents** into `~/ggglide/`, so the package lands at `~/ggglide/ggglide/` and `PYTHONPATH=.` works.

- [ ] **Step 2: Write setup.md**

```markdown
# Legion Go 2 (SteamOS) — настройка и проверка ggglide

## 1. SSH на устройстве (разово)

В Desktop Mode, в Konsole:

    passwd                          # задать пароль пользователю deck, если не задан
    sudo systemctl enable --now sshd

Узнать IP: `ip -4 addr show wlan0 | grep inet`. С мака:

    ssh-copy-id deck@<IP>           # опционально, чтобы не вводить пароль

## 2. Деплой с мака

    GLIDE_HOST=deck@<IP> ./deploy.sh

## 3. Диагностика (первый запуск — обязательно)

    ssh -t deck@<IP> 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.diag'

Смотрим:
- есть ли строка `TOUCHPAD CANDIDATE` — и чьё это имя (физический тачпад
  или виртуальное устройство InputPlumber);
- `grab check: FREE` — если `GRABBED`, тачпад держит другой процесс
  (скорее всего InputPlumber) и события к нам могут не приходить;
- статус сервиса inputplumber.

Записать образец флика (10 секунд, сделать несколько быстрых свайпов):

    ssh -t deck@<IP> 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.diag \
        --record /dev/input/eventN --out swipe.bin --seconds 10'
    scp deck@<IP>:ggglide/swipe.bin tests/fixtures/

Файл пригодится как фикстура для тестов физики на маке.

## 4. Запуск демона

    ssh -t deck@<IP> 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.glide'

Конфиг: скопировать `config.example.json` в `config.json`, править, запускать
с `--config config.json`. Изменение конфига = перезапуск демона (Ctrl+C, снова).

## 5. Flat-профиль акселерации (разово)

Пока демон запущен (виртуальная мышь существует):
System Settings → Mouse & Touchpad → Mouse → выбрать устройство
**ggglide virtual mouse** → Pointer acceleration profile → **Flat**.
Без этого libinput применит свою кривую и физика будет неповторяемой.

## 6. Чек-лист ручной проверки

- [ ] Быстрый флик → курсор продолжает движение и плавно затухает.
- [ ] Медленное ведение пальца и обычное отпускание → никакой инерции.
- [ ] Во время глайда коснуться тачпада → курсор останавливается мгновенно.
- [ ] Во время глайда клик кнопкой → останавливается.
- [ ] Диагональный флик летит по диагонали, не по осям.
- [ ] Одинаковый флик → примерно одинаковый пробег (повторяемость).
- [ ] Усыпить/разбудить устройство → демон сам переподхватывает тачпад
      (в логе `device lost` → `using /dev/input/eventN`).
- [ ] Второй палец на тачпаде во время жеста не даёт ложных фликов.

## 7. Тюнинг под себя

- Флики срабатывают слишком легко/тяжело → `flick_threshold` (юниты тачпада/с).
- Курсор летит слишком далеко/близко → `friction` (больше = короче пробег).
- Слишком быстро/медленно летит → `speed_scale`.
```

- [ ] **Step 3: Verify deploy.sh syntax**

Run: `bash -n deploy.sh`
Expected: no output, exit 0.

- [ ] **Step 4: Commit**

```bash
git add deploy.sh setup.md
git commit -m "docs: deploy script and device setup guide"
```

---

## Post-plan: on-device bring-up (manual, with the user)

Not a coded task — after Task 8, walk the user through `setup.md` §1–§6 live:
1. Enable sshd on the device, deploy.
2. Run `diag.py`; interpret output together (physical touchpad vs InputPlumber emulation, grab status, stream smoothness from a recording).
3. If the stream is broken or grabbed: adjust InputPlumber config via override in `/etc/inputplumber/devices/` (decide based on what diag shows).
4. Run the daemon, set KDE flat profile, tune config values.
5. Bring `swipe.bin` back to `tests/fixtures/` and, if the recorded stream reveals tracker assumptions were wrong, fix with new fixture-driven tests.
