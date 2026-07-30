"""Detect whether a gamescope (Game Mode) session is running. No I/O beyond /proc."""
from __future__ import annotations

import os


def gamescope_running(proc_root: str = "/proc") -> bool:
    for entry in os.listdir(proc_root):
        if not entry.isdigit():
            continue
        try:
            with open(os.path.join(proc_root, entry, "comm")) as f:
                if f.read().strip() == "gamescope":
                    return True
        except OSError:
            continue
    return False
