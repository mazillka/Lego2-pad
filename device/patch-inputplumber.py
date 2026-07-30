#!/usr/bin/env python3
"""Free the Legion Go 2 touchpad from InputPlumber's evdev grab.

Removes the `blocked: true` evdev touchpad entry from the stock
50-legion_go_2.yaml so the raw touchpad (ABS_MT) is visible to libinput
and to the ggglide daemon. Idempotent; safe to re-run after a SteamOS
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
    out, n = PATTERN.subn("", src)
    if n == 0:
        print("already patched — touchpad block entry not present")
        return 0
    if not os.path.exists(BACKUP):
        shutil.copy(CONF, BACKUP)
    subprocess.run(["steamos-readonly", "disable"], check=True)
    try:
        open(CONF, "w").write(out)
    finally:
        subprocess.run(["steamos-readonly", "enable"], check=True)
    subprocess.run(["systemctl", "restart", "inputplumber"], check=True)
    print(f"patched {CONF} (removed {n} touchpad block entry), inputplumber restarted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
