"""Detect whether a gamescope (Game Mode) session is running. No I/O beyond /proc."""
from __future__ import annotations

import os

# The compositor's comm differs across builds: plain X11-backend runs as
# "gamescope", the Wayland backend (SteamOS 3.8 on Legion Go 2) as
# "gamescope-wl". Session wrapper scripts ("start-gamescope", comm is
# 15-char truncated) must NOT match.
_COMPOSITOR_NAMES = {"gamescope", "gamescope-wl"}


def gamescope_running(proc_root: str = "/proc") -> bool:
    for entry in os.listdir(proc_root):
        if not entry.isdigit():
            continue
        try:
            with open(os.path.join(proc_root, entry, "comm")) as f:
                if f.read().strip() in _COMPOSITOR_NAMES:
                    return True
        except OSError:
            continue
    return False
