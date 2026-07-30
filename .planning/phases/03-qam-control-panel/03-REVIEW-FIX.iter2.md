---
phase: 03-qam-control-panel
fixed_at: 2026-07-30T16:08:00Z
review_path: .planning/phases/03-qam-control-panel/03-REVIEW.md
iteration: 1
findings_in_scope: 3
fixed: 3
skipped: 0
status: all_fixed
---

# Phase 03: Code Review Fix Report

**Fixed at:** 2026-07-30T16:08:00Z
**Source review:** .planning/phases/03-qam-control-panel/03-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 3 (fix_scope: critical_warning -- 0 critical, 3 warning; Info findings IN-01/IN-02/IN-03 out of scope)
- Fixed: 3
- Skipped: 0

## Fixed Issues

### WR-03: `readModePreset` doesn't validate the stored value against `PRESET_IDS`, unlike its sibling readers

**Files modified:** `plugin/src/panel-helpers.ts`, `plugin/tests/panel-helpers.test.ts`
**Commit:** 9b8949c
**Applied fix:** `readModePreset` now checks that the stored `mode_presets.<mode>` value is a string present in `PRESET_IDS` before returning it, falling back to `"none"` otherwise (mirroring `readPresetField`'s existing read-time-corruption defense). Added a regression test covering a hand-edited/typo'd `mode_presets` value. Verified: `tsc --noEmit` clean, `node --test` 35/35 (was 34, +1 new test), `rollup -c` build succeeds.

### WR-02: `active_preset` is trusted via an unchecked cast, unlike every other reader in this module

**Files modified:** `plugin/src/index.tsx`
**Commit:** f4850eb
**Applied fix:** Replaced the unchecked `(doc?.active_preset as PresetId | undefined) ?? null` cast with a membership check against `PRESET_IDS` (imported from `panel-helpers.ts`), falling back to `null` for any unknown value -- so a corrupted `active_preset` now correctly triggers `physicsControlsDisabled`'s existing null-guard instead of silently enabling sliders for a non-existent preset slot. Verified: `tsc --noEmit` clean, `node --test` 35/35, `rollup -c` build succeeds.

### WR-01: `refresh()` can clear a newer pending edit's local reflection, causing a transient value reversion during active tuning

**Files modified:** `plugin/src/index.tsx`
**Commit:** 76625ff
**Applied fix:** `refresh()` now only nulls `pendingConfig.current` when `debouncerRef.current.pending()` reports nothing newer is still queued, preventing an in-flight save's `refresh()` resolution from clobbering the local reflection of a subsequently-started, independently-debounced edit. Verified: `tsc --noEmit` clean, `node --test` 35/35, `rollup -c` build succeeds.

**Status: fixed: requires human verification.** This is an orchestration-layer race-condition fix in `Content()` (React component wiring), which `node --test`'s pure-logic suite structurally cannot exercise (see the review's own IN-01 finding -- `index.tsx`'s orchestration logic has zero automated coverage by design). Syntax/type checks confirm the change is well-formed and doesn't regress existing behavior, but the actual fix to the race condition (drag A -> save A -> drag B before A's refresh() resolves -> confirm B is not visually reverted) should be confirmed on-device or via manual QAM interaction per `device/VERIFY-phase-03.md`'s checklist before this is considered fully closed out.

## Skipped Issues

None -- all in-scope findings were fixed.

---

_Fixed: 2026-07-30T16:08:00Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
