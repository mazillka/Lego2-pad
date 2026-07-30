"""Linux evdev protocol: event parsing, ioctl numbers, device scanning.

Binary layout assumes x86_64 Linux (struct input_event = 24 bytes).
Importable on any OS; nothing touches /dev at import time.
"""
from __future__ import annotations

import errno
import fcntl
import glob
import os
import struct
from dataclasses import dataclass, field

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


# ----- device scanning (Linux-only at call time) -----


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


# Name-based preference ranking for touchpad candidate selection (D-53).
# Lower is better. This is a small, deliberately conservative name
# heuristic (04-RESEARCH.md Assumption A1) -- not ioctl-based classification
# -- and it never excludes a candidate: is_touchpad above stays the sole
# hard gate on membership, this only orders survivors.
TOUCHPAD_PREFERENCE_BEST = 0
TOUCHPAD_PREFERENCE_NEUTRAL = 1
TOUCHPAD_PREFERENCE_WORST = 2

# Kept deliberately short and conservative: D-53 scopes this as a small,
# low-risk change, and a broad token list risks demoting a legitimately
# named touchpad on hardware nobody has tested.
_DEPRIORITIZED_NAME_TOKENS = ("touchscreen", "digitizer", "stylus")


def touchpad_preference(name: str) -> int:
    """Rank a device name for touchpad-candidate ordering; lower is better.

    Matching is a case-insensitive substring test only, never equality --
    the Legion Go 2's real touchpad name has irregular spacing ("  Legion
    Controller  Touchpad", see setup.md section 9). The winning token
    ("touchpad") is checked first, so a hypothetical name containing both
    it and a deprioritized token still ranks as a touchpad.
    """
    lowered = name.lower()
    if "touchpad" in lowered:
        return TOUCHPAD_PREFERENCE_BEST
    if any(token in lowered for token in _DEPRIORITIZED_NAME_TOKENS):
        return TOUCHPAD_PREFERENCE_WORST
    return TOUCHPAD_PREFERENCE_NEUTRAL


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
