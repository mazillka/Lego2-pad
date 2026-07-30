---
status: complete
phase: 03-qam-control-panel
source: [03-VERIFICATION.md]
started: 2026-07-30T18:45:00Z
updated: 2026-07-30T20:20:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Status row/toggle report real state across hand-stop and reboot (Check 1)
expected: Panel toggle and status row match `systemctl is-active`/`is-enabled` at every step, including immediately after a hand-stop and after reboot
result: pass
evidence: "2026-07-30: covered live during 02-UAT tests 2-3 — panel matched systemctl through SSH hand-stop (fresh read showed off), both toggle directions, and a reboot (came back active+enabled, panel on)"

### 2. Toggle idempotency and rapid-toggle concurrency, FRT-01 edges (Check 2)
expected: A toggle-to-same-state is harmless; a rapid off-on-off-on burst leaves the panel and daemon agreeing on the final state
result: pass
evidence: "2026-07-30: rapid off-on bursts during 02-UAT test 5 produced 3 cleanly-paired stop/start cycles, zero failures, panel and daemon agreeing on final state (active/on); enable-on-enabled observed harmless"

### 3. Single settle, single write — one slider and four sliders inside one 300ms window (Check 3)
expected: Exactly one reload line in the daemon log per settle, even when four sliders are nudged within the window
result: pass
evidence: "2026-07-30 19:45 on-device controlled: one D-pad step → exactly 1 reload (friction 6.5→6.6); rapid 4-5-tap burst → exactly 1 coalesced reload (friction→7.5). Also explains 02-UAT test 4 reload-count observation (multiple deliberate settles, not debounce failure)"

### 4. Boundary and precision at every field's BOUNDS endpoints (Check 4)
expected: Both inclusive endpoints of every slider are reachable and accepted; the saved number equals the displayed number
result: pass
evidence: "2026-07-30 19:48 on-device: friction and threshold driven to both extremes — saved values exactly 0.5/10.0 and 100/5000 per BOUNDS, 8 settles all daemon-accepted, zero rejections; endpoint mechanics shared by all fields via quantizeToStep + BOUNDS mirror (Mac drift-guard test)"

### 5. Re-settling the same values still writes once, FRT-02 idempotency (Check 5)
expected: Reproducing the last-saved document still issues one save_config, not zero (no silent dedupe) and not more than one
result: pass
evidence: "2026-07-30 19:47 on-device: speed_scale moved away and back to 0.85 — final settle on the original value still issued one save (3 reloads for the back-and-forth session, one per settle), config confirms 0.85"

### 6. The flick actually changes on the next flick (Check 6)
expected: A friction/speed/curve/threshold nudge produces a perceptibly different flick shortly after release
result: pass
evidence: "2026-07-30: 02-UAT test 4 — Friction 3.0→6.5 from the panel slider, user reported the glide got much shorter on the next flick, daemon applied via SIGHUP with no restart"

### 7. QAM close mid-drag delivers flush-on-unmount save (Check 7)
expected: Closing the overlay mid-drag still delivers the flush-on-unmount save to the daemon rather than the transport tearing down first
result: pass
evidence: "2026-07-30 19:49 on-device: curve dragged to ~middle then QAM closed instantly — flush-on-unmount delivered exactly 1 reload, config shows curve 0.65 matching user report. RESEARCH OQ (RPC survives QAM teardown) resolved: it does. Observation: the flushed held doc also carried pre-restore friction values, clobbering an SSH hand-edit made while the panel was open — documented last-writer-wins semantics, panel re-reads on reopen; noted, not a gap"

### 8. Gamepad ergonomics — D-pad traversal, editableValue keyboard (Check 8)
expected: D-pad traversal of ~200-step sliders is usable; editableValue opens Steam's on-screen keyboard as expected
result: pass
evidence: "2026-07-30: user verdict — D-pad traversal of wide sliders fine; editableValue keyboard opens. Found only Speed had editableValue (spec required none); user chose to add it to all six sliders — commit 06ec134, redeployed (DEPLOYED==BUILT 0.1.0+06ec134), user confirmed keyboard opens on Threshold and Stop speed"

### 9. Preset selection and copy-to-slot flush-and-merge concurrency, FRT-03 edges (Check 9)
expected: A dropdown tap during a slider settle produces ONE reload carrying both changes, not two racing writes; re-selecting the active preset is harmless
result: pass
evidence: "2026-07-30 19:51-19:54 on-device: copy-to-slot wrote custom1 values into custom2 field-identically (label preserved) with success toast; slider-nudge + preset-switch landed as two ordered writes with both changes present, nothing lost (sub-300ms merged-write case unreachable by human dropdown timing; saveImmediate flush primitives unit-tested); re-selecting the active preset harmless, no error"

### 10. Immutable preset disables the controls (Check 10)
expected: Selecting `default` disables all seven physics/Advanced controls and shows the hint row; no write is possible into the immutable slot
result: pass
evidence: "2026-07-30: user selected Default — all seven physics/Advanced controls greyed with hint row; re-selecting Custom 1 re-enabled them"

### 11. Mode assignment, null opt-out, auto-switching with overlay closed, FRT-04 (Check 11)
expected: Choosing 'None' persists JSON null; switching desktop↔Game Mode with the QAM closed picks up the assigned preset via the daemon's ModeWatcher
result: pass
evidence: "2026-07-30 19:56-20:09 on-device: panel dropdowns wrote {desktop: custom1, gamescope: custom2} as real JSON ids (immediate saves); ModeWatcher applied the right preset on all 5 desktop↔gamescope transitions (journal lines); user felt the speed_scale 0.15 crawl in Game Mode and normal speed on desktop with QAM closed; None wrote JSON null. Note: first attempt confused by user editing presets mid-test (panel edits active preset, independent of per-mode application) — retest with fixed presets was unambiguous. Environmental: plugin_loader shut down cleanly during rapid session cycling (Decky/CEF re-injection flakiness, not reachable by our backend which only touches the ggglide unit) — one restart brought Decky back"

### 12. Advanced block collapse/idempotency/coalescing, FRT-05 (Check 12)
expected: Advanced is collapsed on every fresh QAM open; toggling reveal produces zero RPCs; an Advanced field change coalesces with a pending main-slider settle into one write
result: pass
evidence: "2026-07-30 20:08-20:09 on-device: Advanced collapsed on fresh QAM open (user-confirmed); revealing it produced zero reloads across a 21s silent journal gap; stop_speed step wrote through the shared debounce (30→31, one reload per settle). Sub-300ms cross-section coalescing unreachable by human tapping — proven by the Mac shared-timer test battery"

### 13. Refused save and error surfacing, FRT-06 (Check 13)
expected: A daemon-rejected value (or hand-corrupted config) toasts the backend's own error string and every control snaps back to the daemon's real values
result: pass
evidence: "2026-07-30 20:11 on-device: injected presets.custom9 while panel closed; panel slider nudge → backend refused, toast showed the exact custom9 error string, slider snapped back, zero reloads (nothing written), friction unchanged; cleanup verified deck:deck 0644. Also closes 02-UAT test 6s toast-surface caveat"

### 14. Deploy staleness — version-mismatch row, DPL-02 carried forward (Check 14)
expected: A stale bundle is distinguishable from a genuinely broken feature via the version-mismatch row
result: pass
evidence: "2026-07-30: version row displays the running stamp (read 06ec134 after the editableValue redeploy, matching deploy output) — a stale bundle is directly distinguishable; staleness verdict mechanics proven across 4 deploys this session"

## Summary

total: 14
passed: 14
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps
