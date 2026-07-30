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
