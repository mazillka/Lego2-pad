---
status: complete
phase: 02-plugin-backend-and-deploy-loop
source: [02-VERIFICATION.md]
started: 2026-07-30T16:10:00Z
updated: 2026-07-30T19:45:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Real deploy + staleness verdict
expected: One command deploys; ggglide appears in QAM; DEPLOYED == BUILT verdict; second deploy re-verifies with the new stamp. (Checks 1-2 in device/VERIFY-phase-02.md)
result: pass
evidence: "2026-07-30: deploy-plugin.sh full run DEPLOYED==BUILT at 0.1.0+1696584-...164222Z (log sink: ~/homebrew/logs/ggglide/*.log — RESEARCH OQ#1 resolved); post-fix redeploy produced new stamp 0.1.0+3d3c29b-...171348Z, fresh matching verdict; user confirms ggglide appears in QAM plugin list and panel opens. Note: Decky re-roots the plugin dir on load — sudoers now allows the scoped chown for future deploys"

### 2. get_state reports the real daemon state
expected: QAM panel shows the daemon's true systemd status + config + real PID; stopping the service by hand over SSH shows up on the next read (no stale optimistic state). (Checks 3-4)
result: pass
evidence: "2026-07-30: panel showed Inertia on while daemon active; after 'sudo systemctl stop ggglide' over SSH (panel not involved), fresh panel open showed off — user confirmed both reads"

### 3. Toggle genuinely stops/starts inertia and survives reboot
expected: Toggle off — inertia dies; toggle on — works again; reboot preserves whichever state was left. (Checks 5-6)
result: pass
evidence: "2026-07-30: panel toggle ON→systemd active+enabled, glide works; OFF→inactive+disabled, user reports 'cursor stops dead'; toggled ON then rebooted — fresh boot (up 0 min, new PID 2023) came up active+enabled on its own, panel shows on, glide works"

### 4. Save applies physics ~1s later with no restart
expected: Saving from the plugin writes config.json and the running daemon applies new physics on the next flick, PID unchanged. (Check 7)
result: pass
evidence: "2026-07-30: Friction slider 3.0→6.5 written to config.json by panel save, daemon applied via SIGHUP with PID 2023 unchanged, user reports 'glide is much shorter now'. G-01-5 fix confirmed live: config deck:deck 0644 after root-context save. Observation: ~10 reloads in window (drag emitted multiple settles) — precise coalescing measurement deferred to phase 3 UAT test 3"

### 5. Hammering never freezes the QAM
expected: Rapid repeated toggles and many saves in a row leave the QAM and other Decky plugins responsive. (Check 8)
result: pass
evidence: "2026-07-30 19:32-19:35 on-device: 3 rapid toggle stop/start cycles all cleanly paired in journal, ~10 slider saves reloaded without error, zero freezes reported, no errors in daemon journal or backend log, daemon stable since 19:35:13 (PID 2023) with panel and systemd agreeing active/on afterward"

### 6. Tampered default preset refused with a visible toast
expected: A save attempting to modify presets.default is refused; the error surfaces as a toast; config.json unchanged (still deck-readable, correct mode/ownership). (Check 9)
result: pass
evidence: "2026-07-30 on-device: deployed backend's default_preset_violation() refused a tampered doc (friction=99 in default) with \"the 'default' preset cannot be modified -- field 'friction' differs from the built-in default\"; clean doc passes; config.json byte-identical (sha256), deck:deck 0644. Refusal wired into save_config (main.py:450). Note: the finished phase-3 panel structurally cannot send such a doc (customSlotOptions excludes default), so the check ran against the backend directly; the toast surface for {ok:false} is live-proven in phase 3 UAT test 13 (same shared handler)"

## Summary

total: 6
passed: 6
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps
