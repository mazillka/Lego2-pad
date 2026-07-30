"""Diagnostics CLI.

  sudo python3 -m frickpad.diag                          # list devices, IP status
  sudo python3 -m frickpad.diag --record /dev/input/eventN --out swipe.bin --seconds 10
"""
from __future__ import annotations

import argparse
import os
import select
import subprocess
import sys
import time

from frickpad import evdev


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
    try:
        deadline = time.time() + seconds
        n = 0
        print(f"Recording {path} for {seconds:.0f}s -> {out} ... move your finger now.")
        with open(out, "wb") as f:
            while True:
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                ready, _, _ = select.select([fd], [], [], remaining)
                if not ready:
                    break  # deadline hit with no data (silent device)
                buf = os.read(fd, evdev.EVENT_SIZE * 64)
                f.write(buf)
                n += len(buf) // evdev.EVENT_SIZE
    finally:
        os.close(fd)
    print(f"Recorded {n} events.")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="frickpad diagnostics")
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
