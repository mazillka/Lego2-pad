---
phase: 03-qam-control-panel
reviewed: 2026-07-30T00:00:00Z
depth: standard
files_reviewed: 5
files_reviewed_list:
  - plugin/src/index.tsx
  - plugin/src/panel-helpers.ts
  - plugin/tests/panel-helpers.test.ts
  - plugin/package.json
  - device/VERIFY-phase-03.md
findings:
  critical: 0
  warning: 0
  info: 3
  total: 3
status: clean
---

# Phase 03: Code Review Report

**Reviewed:** 2026-07-30T00:00:00Z
**Depth:** standard
**Files Reviewed:** 5
**Status:** clean

## Summary

Re-review (iteration 3 of the `--auto` fix loop, final). Verified WR-04 and WR-05 —
the two warnings raised in iteration 2 — are both genuinely and completely fixed, not
just relabeled, and that neither fix introduced a new defect.

- **WR-04** (commit `c17485a`): confirmed via `git show` that the diff is exactly the
  claimed change — the module-scope, `PRESET_IDS`-validated `activePreset` computation
  (previously declared *after* the handler function bodies, reachable only because JS
  closures resolve variables at call time rather than definition time) was hoisted
  above the handler definitions, and all three previously-offending call sites
  (`onPhysicsFieldChange:208`, `onTapClickChange:229`, `onCopyToSlot:286`) now read that
  single validated `activePreset` instead of independently recomputing an unchecked
  cast of `doc.active_preset`. Traced each of the four original read sites
  (render-gate, and the three handlers) — all four now agree on one validated value.
  Specifically checked `onCopyToSlot`, the site with no `disabled`-prop first line of
  defense: `from = activePreset ?? "default"` now falls back to `"default"` for a
  corrupted `active_preset` string, whereas the old `(doc.active_preset as PresetId |
  undefined) ?? "default"` would have passed a corrupted *string* straight through
  (the `??` only catches `null`/`undefined`, never a bad string) — this is a real,
  not cosmetic, closure of the defect.
- **WR-05** (commit `cc67614`): confirmed three new tests exist and pass —
  `pending()` reflecting the last scheduled document until flush
  (`panel-helpers.test.ts:160-171`), `cancel()` clearing pending state so a cancelled
  schedule never flushes (`:173-187`), and `cancel()` as a no-op with nothing pending
  (`:189-200`, an extra case beyond what the prior review's fix suggestion asked for).
  These exercise exactly the `pending()` contract that WR-01's `refresh()` guard
  (`index.tsx:156`) depends on for correctness.

Checked for regressions from both fixes: `tsc --noEmit` is clean, `node --test
"tests/**/*.test.ts"` passes 38/38 (up from 35 — three new WR-05 tests, matching the
diff's line count exactly). Read the full `git show` diff for `c17485a` end to end —
it is scoped precisely to the hoist-and-reuse change with no incidental edits
elsewhere in the file. `device/VERIFY-phase-03.md` and `plugin/package.json` are
unchanged since the prior review (confirmed via `git log`) and were not touched by
either fix commit.

No new critical or warning-level defects found. The mutation-handler closures now
capture `activePreset` from their own render rather than recomputing it, but since
`active_preset` itself only changes via `onSelectPreset` — a discrete, awaited,
full-`refresh()`-driven action, never touched mid-physics-drag — there is no window in
which a stale closure's `activePreset` could disagree with a freshly-fetched `doc`'s
actual `active_preset` in a way that matters; this was traced and rejected as a
non-issue rather than left unexamined.

## Info

Carried over from the prior review, unchanged and intentionally not re-fixed —
included for completeness, not re-escalated:

### IN-01: `Content()` is a large, untested-at-the-integration-level component

**File:** `plugin/src/index.tsx:58-498`
**Issue:** Unchanged from prior reviews. The orchestration logic (six mutation
handlers, debouncer, sequence guard) still has no automated test coverage by design —
pure logic is factored into `panel-helpers.ts` specifically so it can be tested
without React.
**Fix:** No action required for this phase; consider a `usePanelState()`-style custom
hook extraction in a future phase.

### IN-02: No `engines` field constraining the Node version `node --test` on `.ts` files depends on

**File:** `plugin/package.json:1-31`
**Issue:** Unchanged. `"test": "node --test \"tests/**/*.test.ts\""` relies on native
TS type-stripping (confirmed working on the installed v22.22.2) with no `engines` pin.
**Fix:** Add `"engines": { "node": ">=22.6.0" }` (or whatever minimum is verified).

### IN-03: Unnecessary type assertion in `modeOptions`

**File:** `plugin/src/panel-helpers.ts:321`
**Issue:** Unchanged. `{ data: id as ModeChoice, ... }` — `id` is already a `PresetId`,
a subset of `ModeChoice`, so the cast is unneeded.
**Fix:**
```ts
return [...PRESET_IDS.map((id) => ({ data: id, label: presetLabel(doc, id) })), { data: "none", label: "None" }];
```

---

_Reviewed: 2026-07-30T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
