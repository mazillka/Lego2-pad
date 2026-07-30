---
phase: 03-qam-control-panel
fixed_at: 2026-07-30T16:18:28Z
review_path: .planning/phases/03-qam-control-panel/03-REVIEW.md
iteration: 2
findings_in_scope: 2
fixed: 2
skipped: 0
status: all_fixed
---

# Phase 03: Code Review Fix Report

**Fixed at:** 2026-07-30T16:18:28Z
**Source review:** .planning/phases/03-qam-control-panel/03-REVIEW.md
**Iteration:** 2

**Summary:**
- Findings in scope: 2 (fix_scope: critical_warning -- 0 critical, 2 warning; Info findings IN-01/IN-02/IN-03 out of scope)
- Fixed: 2
- Skipped: 0

## Fixed Issues

### WR-04: WR-02's active_preset validation was applied to the render path but not to the three mutation-handler call sites that read the same raw value

**Files modified:** `plugin/src/index.tsx`
**Commit:** `c17485a`
**Applied fix:** Hoisted the module-scope, `PRESET_IDS`-validated `activePreset` computation (previously computed after all the handler function bodies, only used for render/disabled decisions) to appear immediately after `currentDoc()` is defined, above every handler. Then updated `onPhysicsFieldChange`, `onTapClickChange`, and `onCopyToSlot` to reference this single validated `activePreset` instead of each recomputing its own unvalidated local copy of `doc.active_preset`. Each handler still calls `currentDoc()` fresh for the document itself (so an in-flight edit is never lost), but the preset-id guard/derivation now shares one validated source of truth across all four read sites in the file.

Adapted from the review's suggested snippet: the review's example used `physicsControlsDisabled(activePreset)` as the guard, but that function returns a plain `boolean` (not a TypeScript type predicate), so using it directly would not narrow `activePreset` from `PresetId | null` to `CustomPresetId` for the subsequent `withPresetField`/`withCopyToSlot` calls -- `tsc --noEmit` would fail. Kept the original explicit `activePreset === "default" || activePreset === null` equality-check guard instead (this still narrows correctly, exactly as the pre-fix code already relied on), just sourcing the value from the hoisted, validated const rather than a fresh unchecked cast. This preserves the finding's actual intent (stop recomputing an unvalidated local copy; reuse the validated value) without introducing a signature change to the shared `physicsControlsDisabled` helper.

Verified: `pnpm run typecheck` clean, `pnpm run build` succeeds, `node --test "tests/**/*.test.ts"` 35/35 (unchanged -- this fix touches only `index.tsx`, which has no direct test coverage by design per IN-01; this is an orchestration-layer read-site consolidation, not new logic, so no new test was required for this finding specifically -- see WR-05 below for the related debounce-primitive coverage gap that *was* addressed with new tests).

### WR-05: `DocDebouncer.pending()` and `.cancel()` are called from production code but have zero direct unit test coverage

**Files modified:** `plugin/tests/panel-helpers.test.ts`
**Commit:** `cc67614`
**Applied fix:** Added three direct tests for `createDocDebouncer`'s `pending()`/`cancel()` methods, following this file's existing `test("createDocDebouncer: ...")` naming convention (rather than the review's suggested `test("DocDebouncer.pending(): ...")` naming, to match the file's own established pattern):
- `pending()` reflects the last scheduled document until flush, and is `null` before any `schedule()` and after a flush fires.
- `cancel()` clears the pending document and timer so a cancelled schedule never flushes, while a subsequent `schedule()` is unaffected and flushes normally.
- `cancel()` with nothing pending is a no-op (`pending()` stays `null`, a later `schedule()` still flushes) -- an edge case beyond the review's two example tests, added because `cancel()` is called unconditionally from `saveImmediate()` in `index.tsx` regardless of whether anything was actually pending.

Verified: `pnpm run typecheck` clean, `pnpm run build` succeeds, `node --test "tests/**/*.test.ts"` 38/38 (up from 35 -- the three new WR-05 regression tests).

## Skipped Issues

None -- all in-scope findings were fixed.

---

_Fixed: 2026-07-30T16:18:28Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 2_
