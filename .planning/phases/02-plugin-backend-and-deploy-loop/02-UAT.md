---
status: testing
phase: 02-plugin-backend-and-deploy-loop
source: [02-VERIFICATION.md]
started: 2026-07-30T16:10:00Z
updated: 2026-07-30T16:10:00Z
---

## Current Test

number: 1
name: Real deploy + staleness verdict
expected: |
  Run ./deploy-plugin.sh against the device (deck@192.168.50.76). Build syncs to ~/homebrew/plugins/ggglide,
  plugin_loader restarts, ggglide appears in the QAM plugin list, and the script prints DEPLOYED == BUILT.
  A second build+deploy produces a new stamp and a fresh matching verdict.
awaiting: user response

## Tests

### 1. Real deploy + staleness verdict
expected: One command deploys; ggglide appears in QAM; DEPLOYED == BUILT verdict; second deploy re-verifies with the new stamp. (Checks 1-2 in device/VERIFY-phase-02.md)
result: [pending]

### 2. get_state reports the real daemon state
expected: QAM panel shows the daemon's true systemd status + config + real PID; stopping the service by hand over SSH shows up on the next read (no stale optimistic state). (Checks 3-4)
result: [pending]

### 3. Toggle genuinely stops/starts inertia and survives reboot
expected: Toggle off — inertia dies; toggle on — works again; reboot preserves whichever state was left. (Checks 5-6)
result: [pending]

### 4. Save applies physics ~1s later with no restart
expected: Saving from the plugin writes config.json and the running daemon applies new physics on the next flick, PID unchanged. (Check 7)
result: [pending]

### 5. Hammering never freezes the QAM
expected: Rapid repeated toggles and many saves in a row leave the QAM and other Decky plugins responsive. (Check 8)
result: [pending]

### 6. Tampered default preset refused with a visible toast
expected: A save attempting to modify presets.default is refused; the error surfaces as a toast; config.json unchanged (still deck-readable, correct mode/ownership). (Check 9)
result: [pending]

## Summary

total: 6
passed: 0
issues: 0
pending: 6
skipped: 0
blocked: 0

## Gaps
