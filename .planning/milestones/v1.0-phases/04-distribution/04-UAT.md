---
status: passed
phase: 04-distribution
source: [04-VERIFICATION.md]
started: 2026-07-30T22:26:01Z
updated: 2026-07-31T07:16:17Z
---

## Current Test

none — session complete (2026-07-31)

## Tests

### 1. Sideload the real frickpad.zip via Decky's Install from ZIP/URL (VERIFY Check 1)
expected: Checksum verifies; Decky accepts the archive; the plugin list entry reads exactly 'FrickPad' with the mouse-cursor icon
result: passed

### 2. Pre-install view with no ~/frickpad present (VERIFY Check 2)
expected: Panel shows only the not-installed status line, one Install button and the hint — no tuning controls
result: passed

### 3. Sentinel config.json survives a real Install press (VERIFY Check 3)
expected: A pre-created config.json is byte-identical after Install daemon runs
result: skipped — not executable as written (checklist sequencing defect; property covered by unit tests, unreachable via UI)

### 4. One-press install, no password, every on-device effect (VERIFY Check 4)
expected: No sudo/password prompt anywhere; daemon files, deck-owned config.json, unit file, active+enabled service, kcminputrc entry and InputPlumber unblock all land; the touchpad flicks
result: passed

### 5. Fresh-default physics, no migration line on first boot (VERIFY Check 5)
expected: Fresh install carries Legion-tuned values, active preset labelled Custom 1, no migration/backup line in first-boot log
result: passed

### 6. Device selection with an empty device_filter (VERIFY Check 6)
expected: The daemon's 'using ...' startup log line names the Legion touchpad, not a touchscreen
result: passed

### 7. Blocked-touchpad detection and one-tap repair (VERIFY Check 7)
expected: Restoring the InputPlumber .orig backup makes the Fix touchpad banner appear; one tap clears it and restores inertia
result: passed

### 8. The live preset label — D-59 (VERIFY Check 8)
expected: The already-migrated device's active preset reads Custom 1 in both the panel and config.json after the documented one-time fix
result: passed

### 9. Uninstall daemon is a full wipe (VERIFY Check 9)
expected: Unit file and ~/frickpad/ (including config.json) gone, service inactive/disabled, kcminputrc and InputPlumber patch both still in place
result: passed

### 10. Removing the plugin is harmless — D-49 (VERIFY Check 10)
expected: Removing the plugin through Decky leaves the service active and ~/frickpad/ intact
result: passed

### 11. Version reporting (VERIFY Check 11)
expected: Panel version matches plugin/version.txt for a dev deploy; a tag-triggered build reports bare X.Y.Z with no SHA suffix
result: passed — dev half matched version.txt; v1.0.0 release build reports clean semver on device

### 12. KDE flat profile takes effect at next login (VERIFY Check 12)
expected: After logging out and back into Desktop mode, the pointer-acceleration profile for the virtual mouse reads Flat
result: passed

### 13. The whole promise, cold (VERIFY Check 13)
expected: Wipe both plugin and daemon, then run the entire download → verify → sideload → Install → flick journey using only the device — no terminal, no password at any point
result: passed — cold run from Releases page: download, sideload, Install, glide; no terminal, no password. (On-device checksum verify has no terminal-free path — recorded as INSTALL.md documentation note, per checklist)

## Summary

total: 13
passed: 12
issues: 0
pending: 0
skipped: 1
blocked: 0

## Gaps
