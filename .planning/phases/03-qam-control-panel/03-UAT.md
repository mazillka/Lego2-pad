---
status: testing
phase: 03-qam-control-panel
source: [03-VERIFICATION.md]
started: 2026-07-30T18:45:00Z
updated: 2026-07-30T18:45:00Z
---

## Current Test

number: 1
name: Status row/toggle report real state (Check 1)
expected: |
  Panel toggle and status row match `systemctl is-active`/`is-enabled` at every step,
  including immediately after a hand-stop and after reboot
awaiting: user response

## Tests

### 1. Status row/toggle report real state across hand-stop and reboot (Check 1)
expected: Panel toggle and status row match `systemctl is-active`/`is-enabled` at every step, including immediately after a hand-stop and after reboot
result: [pending]

### 2. Toggle idempotency and rapid-toggle concurrency, FRT-01 edges (Check 2)
expected: A toggle-to-same-state is harmless; a rapid off-on-off-on burst leaves the panel and daemon agreeing on the final state
result: [pending]

### 3. Single settle, single write — one slider and four sliders inside one 300ms window (Check 3)
expected: Exactly one reload line in the daemon log per settle, even when four sliders are nudged within the window
result: [pending]

### 4. Boundary and precision at every field's BOUNDS endpoints (Check 4)
expected: Both inclusive endpoints of every slider are reachable and accepted; the saved number equals the displayed number
result: [pending]

### 5. Re-settling the same values still writes once, FRT-02 idempotency (Check 5)
expected: Reproducing the last-saved document still issues one save_config, not zero (no silent dedupe) and not more than one
result: [pending]

### 6. The flick actually changes on the next flick (Check 6)
expected: A friction/speed/curve/threshold nudge produces a perceptibly different flick shortly after release
result: [pending]

### 7. QAM close mid-drag delivers flush-on-unmount save (Check 7)
expected: Closing the overlay mid-drag still delivers the flush-on-unmount save to the daemon rather than the transport tearing down first
result: [pending]

### 8. Gamepad ergonomics — D-pad traversal, editableValue keyboard (Check 8)
expected: D-pad traversal of ~200-step sliders is usable; editableValue opens Steam's on-screen keyboard as expected
result: [pending]

### 9. Preset selection and copy-to-slot flush-and-merge concurrency, FRT-03 edges (Check 9)
expected: A dropdown tap during a slider settle produces ONE reload carrying both changes, not two racing writes; re-selecting the active preset is harmless
result: [pending]

### 10. Immutable preset disables the controls (Check 10)
expected: Selecting `default` disables all seven physics/Advanced controls and shows the hint row; no write is possible into the immutable slot
result: [pending]

### 11. Mode assignment, null opt-out, auto-switching with overlay closed, FRT-04 (Check 11)
expected: Choosing 'None' persists JSON null; switching desktop↔Game Mode with the QAM closed picks up the assigned preset via the daemon's ModeWatcher
result: [pending]

### 12. Advanced block collapse/idempotency/coalescing, FRT-05 (Check 12)
expected: Advanced is collapsed on every fresh QAM open; toggling reveal produces zero RPCs; an Advanced field change coalesces with a pending main-slider settle into one write
result: [pending]

### 13. Refused save and error surfacing, FRT-06 (Check 13)
expected: A daemon-rejected value (or hand-corrupted config) toasts the backend's own error string and every control snaps back to the daemon's real values
result: [pending]

### 14. Deploy staleness — version-mismatch row, DPL-02 carried forward (Check 14)
expected: A stale bundle is distinguishable from a genuinely broken feature via the version-mismatch row
result: [pending]

## Summary

total: 14
passed: 0
issues: 0
pending: 14
skipped: 0
blocked: 0

## Gaps
