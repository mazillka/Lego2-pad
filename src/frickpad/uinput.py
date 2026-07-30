"""Virtual relative mouse via /dev/uinput. Linux-only at runtime,
importable anywhere (device opened in VirtualMouse.__init__, not at import)."""
from __future__ import annotations

import fcntl
import os
import struct
import time

from frickpad import evdev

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
    def __init__(self, name: str = "frickpad virtual mouse"):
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

    def click(self) -> None:
        """Left-button press + release at the current cursor position."""
        now = time.time()
        os.write(self._fd,
                 evdev.pack_event(now, evdev.EV_KEY, evdev.BTN_LEFT, 1)
                 + evdev.pack_event(now, evdev.EV_SYN, evdev.SYN_REPORT, 0))
        time.sleep(0.015)  # some UIs debounce zero-length presses
        now = time.time()
        os.write(self._fd,
                 evdev.pack_event(now, evdev.EV_KEY, evdev.BTN_LEFT, 0)
                 + evdev.pack_event(now, evdev.EV_SYN, evdev.SYN_REPORT, 0))

    def close(self) -> None:
        try:
            fcntl.ioctl(self._fd, UI_DEV_DESTROY)
        finally:
            os.close(self._fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
