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


def compute_patch(src: str) -> tuple[str, int, int]:
    """Pure decision function: given the config file's text, return the
    rewritten text plus the two substitution counts. Both the --check
    dry-run path and the real write path call this so the regex rule
    exists in exactly one place (D-46/T-04-08)."""
    out, n_block = PATTERN.subn("", src)
    # Also drop IP's virtual touchpad target: Steam receiving touches as a
    # separate device produces a parasitic second input stream in Game Mode
    # (cursor-icon flapping, tap haptics) alongside the raw evdev touchpad.
    out, n_target = re.subn(r"^  - touchpad\n", "", out, flags=re.M)
    return out, n_block, n_target


def _looks_still_blocked_but_unrecognized(src: str) -> bool:
    """WR-04: PATTERN requires an exact literal shape (indentation, comment
    lines, key order) around the touchpad block entry. If a future
    SteamOS/InputPlumber release reformats that entry without changing its
    *meaning* (e.g. reorders `blocked`/`unique`, adds a blank line),
    `compute_patch` returns n_block == 0 -- indistinguishable, by that
    count alone, from the genuinely-already-patched case.

    This is a deliberately loose, format-tolerant secondary probe: it
    flags a `blocked: true` line within a bounded distance of a
    `Touchpad`-naming evdev matcher, regardless of exact whitespace,
    comment placement, or key order. It is NEVER used to decide whether to
    patch or to report "blocked" -- only to let callers log a distinct
    warning instead of silently claiming "patched" when the exact-match
    regex simply failed to recognize a reformatted-but-still-blocking
    entry (04-RESEARCH.md / VERIFY-phase-04.md Check 7's flagged risk)."""
    return bool(re.search(
        r"blocked:\s*true[\s\S]{0,300}?Touchpad|Touchpad[\s\S]{0,300}?blocked:\s*true",
        src,
    ))


def main() -> int:
    check = "--check" in sys.argv[1:]

    if not os.path.exists(CONF):
        # Hardware without a Legion InputPlumber profile has nothing to
        # unblock -- a clean skip, not a failure, in either mode (D-46).
        print("absent")
        return 0

    if check:
        # Read-only: no write, no backup, no steamos-readonly, no systemctl.
        #
        # --check rc contract (WR-04, deliberate 3-value signal, tested):
        #   0 -- confirmed patched (or hardware without a profile, above)
        #   1 -- confirmed blocked
        #   2 -- ambiguous: PATTERN matched zero touchpad-block entries, but
        #        the loose secondary probe still sees a blocked:true/Touchpad
        #        fragment -- the config format may have drifted out from
        #        under PATTERN without the block itself having been lifted.
        #        Device-side callers (plugin/main.py's _check_touchpad_blocked)
        #        must treat rc 2 the same as rc 1 -- fail toward showing the
        #        repair banner, not toward silently hiding it, since an
        #        undetectable-but-possibly-still-blocked state is exactly the
        #        case where staying silent means inertia stays silently dead.
        src = open(CONF).read()
        _out, n_block, n_target = compute_patch(src)
        if n_block == 0 and n_target == 0:
            if _looks_still_blocked_but_unrecognized(src):
                # Distinct rc (2) AND a distinct, greppable WARNING string,
                # so both the device-side caller (rc) and a `journalctl`
                # grep (stdout) can tell "confirmed patched" apart from
                # "regex didn't recognize this file's format" (WR-04).
                print(
                    "ambiguous (WARNING: PATTERN matched zero touchpad-block "
                    "entries, but a blocked:true/Touchpad fragment is still "
                    "present -- config format may have drifted; treating as "
                    "possibly still blocked until verified)"
                )
                return 2
            print("patched")
            return 0
        print("blocked")
        return 1

    # Write-mode rc contract (WR-01, mirrors --check's 3-value contract
    # above): 0 -- confirmed patched, wrote the file (or hardware without a
    # profile, handled above). 2 -- ambiguous: PATTERN matched zero
    # touchpad-block entries, but the loose secondary probe still sees a
    # blocked:true/Touchpad fragment -- nothing was written, and the caller
    # (plugin/main.py's _run_inputplumber_patch) must NOT treat this as a
    # successful fix; it must surface it as a failure/warning so a repair
    # action never claims to have unblocked a touchpad it never touched.
    src = open(CONF).read()
    out, n_block, n_target = compute_patch(src)
    if n_block == 0 and n_target == 0:
        if _looks_still_blocked_but_unrecognized(src):
            print(
                "ambiguous (WARNING: a blocked:true/Touchpad fragment is "
                "still present but PATTERN did not match it -- config "
                "format may have drifted; nothing was written, manual "
                "check required)"
            )
            return 2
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
