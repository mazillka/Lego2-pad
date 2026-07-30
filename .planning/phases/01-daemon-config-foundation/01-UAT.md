---
status: testing
phase: 01-daemon-config-foundation
source: [01-VERIFICATION.md]
started: 2026-07-30T14:25:00Z
updated: 2026-07-30T14:25:00Z
---

## Current Test

number: 1
name: SIGHUP does not restart the service (PID stable)
expected: |
  Read MainPID via `systemctl show -p MainPID ggglide`, deliver `systemctl kill -s HUP ggglide`, re-read MainPID.
  PID identical before and after — the touchpad fd/grab is never released and re-acquired.
awaiting: user response

## Tests

### 1. SIGHUP does not restart the service (PID stable)
expected: Read MainPID via `systemctl show -p MainPID ggglide`, deliver `systemctl kill -s HUP ggglide`, re-read MainPID. PID identical before and after; the touchpad grab is never dropped. (Check 1 in device/VERIFY-phase-01.md)
result: [pending]

### 2. In-flight glide survives reload
expected: Flick hard, deliver SIGHUP while the cursor is still visibly moving. Cursor continues and coasts to a stop smoothly — no snap/stutter/jump. (Check 3 in device/VERIFY-phase-01.md)
result: [pending]

### 3. Curve changes decay shape, preserves distance
expected: Flick at curve=1.0, note landing point; set curve=0.0, reload, flick with comparable force. Landing point roughly the same; curve=1.0 feels front-loaded, curve=0.0 feels steady. (Check 4 in device/VERIFY-phase-01.md)
result: [pending]

### 4. Mode auto-switching applies assigned presets
expected: Set two different mode_presets, confirm grab_in_gamescope=false, reload, switch into Game Mode and back. Within ~2s of each transition the feel changes on its own with a `mode -> gamescope/desktop, applying preset ...` journal line, nothing done from Decky. (Check 5 in device/VERIFY-phase-01.md)
result: [pending]

### 5. v1→v2 migration on the real device
expected: After first daemon start on this phase's code, /home/deck/ggglide/config.json reports version 2 with the prior tuning under custom1 (flick_threshold 2500, friction 3.0, speed_scale 0.85); config.json.v1.bak exists with the old flat document; touchpad feels identical. (Check 6 in device/VERIFY-phase-01.md)
result: [pending]

### 6. Rapid double-SIGHUP holds exactly one on-disk state
expected: Two SIGHUPs in rapid succession — ConfigHolder holds either the first or the second fully-built AppConfig, never a field-wise mixture. Structural sign-off acceptable: Python signal handlers run serialized on the main thread and ConfigHolder.set() assigns one already-fully-constructed reference. (Plan 01 backstop must-have)
result: [pending]

## Summary

total: 6
passed: 0
issues: 0
pending: 6
skipped: 0
blocked: 0

## Gaps
