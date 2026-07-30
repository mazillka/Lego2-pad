#!/usr/bin/env python3
"""Free the Legion Go 2 touchpad from InputPlumber's evdev grab.

Removes the `blocked: true` evdev touchpad entry from the stock
50-legion_go_2.yaml so the raw touchpad (ABS_MT) is visible to libinput
and to the frickpad daemon. Idempotent; safe to re-run after a SteamOS
update wipes /usr/share. Requires root. Keeps a one-time backup next to
this script.

Note: this build of InputPlumber (0.78.0) loads /etc/inputplumber/devices.d
configs *in addition to* /usr/share ones — same-name files do not shadow —
so the stock file itself must be edited.
"""
import os
import re
import shutil
import subprocess
import sys

CONF = "/usr/share/inputplumber/devices/50-legion_go_2.yaml"
BACKUP = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "50-legion_go_2.yaml.orig")

PATTERN = re.compile(
    r"  # Block all evdev touchpads\n"
    r"(?:  #[^\n]*\n)*"
    r"  - group: mouse\n"
    r"    blocked: true\n"
    r"    unique: false\n"
    r"    evdev:\n"
    r"      name: .\{\*Touchpad\}.\n"
    r"(?:      [^\n]*\n)*"
)


def main() -> int:
    src = open(CONF).read()
    out, n_block = PATTERN.subn("", src)
    # Also drop IP's virtual touchpad target: Steam receiving touches as a
    # separate device produces a parasitic second input stream in Game Mode
    # (cursor-icon flapping, tap haptics) alongside the raw evdev touchpad.
    out, n_target = re.subn(r"^  - touchpad\n", "", out, flags=re.M)
    if n_block == 0 and n_target == 0:
        print("already patched — nothing to change")
        return 0
    if not os.path.exists(BACKUP):
        shutil.copy(CONF, BACKUP)
    subprocess.run(["steamos-readonly", "disable"], check=True)
    try:
        open(CONF, "w").write(out)
    finally:
        subprocess.run(["steamos-readonly", "enable"], check=True)
    subprocess.run(["systemctl", "restart", "inputplumber"], check=True)
    print(f"patched {CONF} (touchpad block entries: {n_block}, "
          f"touchpad targets: {n_target}), inputplumber restarted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
