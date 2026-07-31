---
status: complete
phase: 01-daemon-config-foundation
source: [01-VERIFICATION.md]
started: 2026-07-30T14:25:00Z
updated: 2026-07-30T18:53:00Z
---

## Current Test

[testing complete]

## Tests

### 1. SIGHUP does not restart the service (PID stable)
expected: Read MainPID via `systemctl show -p MainPID ggglide`, deliver `systemctl kill -s HUP ggglide`, re-read MainPID. PID identical before and after; the touchpad grab is never dropped. (Check 1 in device/VERIFY-phase-01.md)
result: pass
source: automated
evidence: "2026-07-30 18:42 on-device: MainPID=103136 before and after HUP; journal shows 'config reloaded via SIGHUP' with no service stop/start lines"

### 2. In-flight glide survives reload
expected: Flick hard, deliver SIGHUP while the cursor is still visibly moving. Cursor continues and coasts to a stop smoothly — no snap/stutter/jump. (Check 3 in device/VERIFY-phase-01.md)
result: pass
evidence: "2026-07-30 18:47 on-device: 10 SIGHUPs at 2s intervals during continuous hard flicking; all 10 'config reloaded via SIGHUP' logged, zero restart/error lines; user reports 'smooth, no stutter'"

### 3. Curve changes decay shape, preserves distance
expected: Flick at curve=1.0, note landing point; set curve=0.0, reload, flick with comparable force. Landing point roughly the same; curve=1.0 feels front-loaded, curve=0.0 feels steady. (Check 4 in device/VERIFY-phase-01.md)
result: pass
evidence: "2026-07-30 18:49 on-device: curve 1.0→0.0 via hand-edit + SIGHUP (no restart); user reports 'lands about the same, feels more constant now' — distance preserved, decay shape changed as designed. Hand-edit+HUP flow also covers device checklist Check 2's procedure."

### 4. Mode auto-switching applies assigned presets
expected: Set two different mode_presets, confirm grab_in_gamescope=false, reload, switch into Game Mode and back. Within ~2s of each transition the feel changes on its own with a `mode -> gamescope/desktop, applying preset ...` journal line, nothing done from Decky. (Check 5 in device/VERIFY-phase-01.md)
result: pass
evidence: "2026-07-30 18:51 on-device: desktop=custom1, gamescope=custom2, grab_in_gamescope=false; journal shows 'mode -> gamescope, applying preset custom2' (18:51:08) and 'mode -> desktop, applying preset custom1' (18:51:54); user reports 'cursor got way slower in game mode, fast again on desktop'"

### 5. v1→v2 migration on the real device
expected: After first daemon start on this phase's code, /home/deck/ggglide/config.json reports version 2 with the prior tuning under custom1 (flick_threshold 2500, friction 3.0, speed_scale 0.85); config.json.v1.bak exists with the old flat document; touchpad feels identical. (Check 6 in device/VERIFY-phase-01.md)
result: pass
source: automated + user feel confirmation
evidence: "2026-07-30 18:41 on-device: journal 'migrated v1 config ... to v2'; AppConfig(version=2, custom1=Preset(label='Migrated', 2500.0/3.0/0.85)); .v1.bak present; user confirms feel identical in desktop mode"
note: "Adjacent defect found — migration atomic write left config.json and .v1.bak as root:root 0600 (were deck:deck 0644); logged as gap G-01-5"

### 6. Rapid double-SIGHUP holds exactly one on-disk state
expected: Two SIGHUPs in rapid succession — ConfigHolder holds either the first or the second fully-built AppConfig, never a field-wise mixture. Structural sign-off acceptable: Python signal handlers run serialized on the main thread and ConfigHolder.set() assigns one already-fully-constructed reference. (Plan 01 backstop must-have)
result: pass
source: automated
evidence: "2026-07-30 18:45 on-device: two HUPs delivered 29ms apart, journal shows two complete 'config reloaded via SIGHUP' lines, PID 103136 unchanged; plus structural argument (serialized handlers, single-reference set())"

## Summary

total: 6
passed: 6
issues: 0
pending: 0
skipped: 0
blocked: 0
gaps_open: 1

## Gaps

- gap_id: G-01-5
  truth: "config.json stays deck-editable after daemon/plugin writes — the documented hand-edit + SIGHUP workflow keeps working"
  status: resolved
  resolved_by: 01-05-PLAN.md
  resolved_at: 2026-07-30
  resolution_note: "Mac-proven (28 new tests incl. parity guard); live device confirmation folds into phase 3's first QAM save (ls -l config.json stays deck:deck 0644)"
  reason: "Migration's atomic write (tempfile.mkstemp + os.replace as root) left /home/deck/ggglide/config.json and config.json.v1.bak as root:root 0600. Previously deck:deck 0644. deck user lost read/edit access until a manual chown. The plugin backend's save_config uses the same atomic-replace-as-root pattern and will re-root the file on first QAM save. Product unaffected (daemon and root-flagged plugin both read/write fine) but the documented owner workflow (SSH hand-edit + SIGHUP, used by device/VERIFY checklists) breaks after any root write."
  severity: minor
  test: 5
  artifacts: []
  missing: []
