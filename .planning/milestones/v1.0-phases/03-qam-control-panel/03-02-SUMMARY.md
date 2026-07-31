---
phase: 03-qam-control-panel
plan: 02
subsystem: ui
tags: [decky, react, typescript, node-test, debounce, dropdown, panel-helpers]

# Dependency graph
requires:
  - phase: 03-qam-control-panel (plan 01)
    provides: "panel-helpers.ts's BOUNDS/STEPS/PRESET_IDS/DEFAULT_PRESET/SLOT_LABELS/readPresetField/quantizeToStep/withPresetField/createDocDebouncer/physicsControlsDisabled, and index.tsx's proven single-slider-through-shared-debounce tracer"
provides:
  - "plugin/src/panel-helpers.ts extended: withActivePreset, withCopyToSlot, presetOptions, customSlotOptions, presetLabel"
  - "plugin/src/index.tsx: all four physics sliders (Flick threshold, Friction, Speed, Curve) on the one shared debounce; Preset and Copy-to-slot DropdownItems; disabled-preset hint row; shared saveImmediate flush-and-merge helper"
  - "plugin/tests/panel-helpers.test.ts: 12 new node:test cases for the preset-domain builders and option builders"
affects: ["03-03", "03-04"]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Flush-and-merge immediate save (saveImmediate): an undebounced dropdown mutation cancels the pending debounce timer and takes its pending document as its own base, so a dropdown tap during a slider settle produces exactly one write carrying both changes instead of two racing writes"
    - "Option builders derive their id list from the fixed PRESET_IDS tuple, never from Object.keys(doc.presets) -- makes an empty/shrunk dropdown unreachable even against a hand-edited config.json"

key-files:
  created: []
  modified:
    - plugin/src/panel-helpers.ts
    - plugin/tests/panel-helpers.test.ts
    - plugin/src/index.tsx

key-decisions:
  - "saveImmediate returns the RPC Result (or undefined if there was nothing to save) rather than void, so onCopyToSlot can gate its one deliberate success toast on result?.ok without duplicating the try/catch/toast/refresh shape a second time."
  - "Dropped the explicit <ConfigDoc> generic argument from the createDocDebouncer(...) call site inherited from 03-01 (Rule 1 auto-fix, in-scope since this task edits the same line): TypeScript already infers T from doSave's parameter type, and the explicit generic broke the plan's own `grep -c 'createDocDebouncer('` single-instance acceptance check by inserting `<ConfigDoc>` between the function name and its call parens."
  - "The copy-to-slot DropdownItem always renders with selectedOption={null} and never persists a chosen-slot state -- per UI-SPEC's own note, it is a fire-once action dropdown, not a state mirror, so there is nothing to reflect after the copy completes."

patterns-established:
  - "Pattern: generalized per-field slider handler (onPhysicsFieldChange(field, value)) replaces one-handler-per-slider, so all four (and later two Advanced) sliders share both the guard logic and the single debouncer instance."

requirements-completed: [FRT-02, FRT-03]

coverage:
  - id: D1
    description: "All four physics sliders (Flick threshold, Friction, Speed, Curve) render in fixed order with BOUNDS-derived min/max/step and showValue, all writing through the same shared debouncer -- moving multiple sliders inside one 300ms window still produces exactly one save_config"
    requirement: "FRT-02"
    verification:
      - kind: other
        ref: "tsc --noEmit + pnpm run build (both green) + grep-verified slider order/labels/hints + grep -c 'createDocDebouncer(' == 1 (see Task 2 acceptance criteria)"
        status: pass
      - kind: unit
        ref: "plugin/tests/panel-helpers.test.ts -- quantizeToStep/withPresetField/BOUNDS-STEPS coverage from 03-01 continues to hold for all four fields (no field-specific logic was added, only the field parameter was generalized)"
        status: pass
    human_judgment: true
    rationale: "The panel only renders inside Steam's QAM overlay on the real Legion Go 2 -- confirming the actual coalescing-to-one-write behavior under a real multi-slider drag is deferred to device/VERIFY-phase-03.md (plan 03-04), matching this project's established Phase 1/2/03-01 deferred-verification pattern. The debounce mechanism itself (one timer, last-doc-wins, flush-not-cancel) was already proven in 03-01's unit tests and is unmodified here."
  - id: D2
    description: "Preset selector DropdownItem lists all four preset ids with correct labels (Default + stored custom labels, SLOT_LABELS fallback), and never renders an empty list even against a document missing its presets key entirely"
    requirement: "FRT-03"
    verification:
      - kind: unit
        ref: "plugin/tests/panel-helpers.test.ts#presetOptions: returns four options in PRESET_IDS order ...; #presetOptions: a document with no presets key at all still returns four options; #presetLabel: falls back to SLOT_LABELS when a slot is missing entirely or when it lacks its own label"
        status: pass
    human_judgment: false
  - id: D3
    description: "Selecting a preset writes active_preset on a full-document copy and saves immediately with no debounce, then re-reads state; re-selecting the already-active preset is idempotent (one save, document deep-equal to input)"
    requirement: "FRT-03"
    verification:
      - kind: unit
        ref: "plugin/tests/panel-helpers.test.ts#withActivePreset: sets active_preset, preserves every other top-level key and every preset slot; #withActivePreset: re-selecting the already-active id returns a document deep-equal to the input (FRT-03 idempotency edge)"
        status: pass
      - kind: other
        ref: "code inspection of onSelectPreset/saveImmediate in plugin/src/index.tsx -- immediate save (no debounce timer used), always calls refresh() after"
        status: pass
    human_judgment: true
    rationale: "The actual immediate-vs-debounced timing distinction and the single-write daemon-log observation are device-only truths (RESEARCH's Open Question pattern) -- deferred to device/VERIFY-phase-03.md (plan 03-04)."
  - id: D4
    description: "Copy-to-slot dropdown offers only the three custom slots (never the immutable preset), copies the active preset's six physics fields plus tap_click_in_gamescope into the chosen slot while preserving that slot's own stored label, and toasts 'Copied to {slot label}' on success -- the one deliberate success toast in the panel"
    requirement: "FRT-03"
    verification:
      - kind: unit
        ref: "plugin/tests/panel-helpers.test.ts#customSlotOptions: returns exactly the three custom slots in order, never the immutable id; #withCopyToSlot: copies physics fields and tap_click_in_gamescope ... preserving the target's own label ...; #withCopyToSlot: sourcing from the immutable preset ...; #withCopyToSlot: into a slot the document does not yet carry ..."
        status: pass
      - kind: other
        ref: "temporarily broke withCopyToSlot to overwrite the target label with a sentinel string, re-ran node --test, observed 2 failures (panel-helpers.test.ts:243:1 and :286:1) with the expected 'Custom 2'/'Custom 3' vs sentinel diff, then reverted -- confirmed via git diff --stat showing no residual change. Proves the label-preservation assertion is load-bearing, not decorative."
        status: pass
      - kind: other
        ref: "code inspection of onCopyToSlot in plugin/src/index.tsx -- toast fires only when saveImmediate's returned Result has ok:true"
        status: pass
    human_judgment: false
  - id: D5
    description: "When the immutable preset is active, all four sliders are disabled and one hint row above them reads 'Select a custom preset to tune' -- disabled, not hidden"
    requirement: "FRT-02"
    verification:
      - kind: other
        ref: "grep -F 'Select a custom preset to tune' plugin/src/index.tsx; code inspection confirms the row is gated on physicsControlsDisabled(activePreset), the same predicate every slider's disabled prop uses"
        status: pass
    human_judgment: false
  - id: D6
    description: "An immediate (undebounced) save first flushes any pending debounced document into its own base document and cancels the timer, so a dropdown tap made during a slider settle produces exactly ONE write carrying both changes rather than two racing writes"
    requirement: "FRT-03"
    verification:
      - kind: other
        ref: "code inspection of saveImmediate in plugin/src/index.tsx: base = pendingConfig.current ?? currentDoc(); debouncerRef.current!.cancel(); then buildNext(base) applies the caller's mutation on top of that base before the single saveConfig call"
        status: pass
    human_judgment: true
    rationale: "This is the FRT-03 concurrency edge flagged as UNRESOLVED in the plan's own flagged_assumptions -- no source artifact states the required behavior, so the implementation is a documented assumption. Device-observable via the VERIFY-phase-03 daemon-log check (plan 03-04), not unit-testable without a live saveConfig transport."
  - id: D7
    description: "The preset, copy-to-slot dropdowns never render an empty list, and every dropdown onChange handler reads the option's .data field rather than treating the callback argument as a raw value"
    requirement: "FRT-03"
    verification:
      - kind: other
        ref: "grep -Eq 'onChange=\\{\\((option|opt|o)\\) => [a-zA-Z]+\\(\\1\\)' plugin/src/index.tsx returns no match (negated in acceptance criteria); both dropdown handlers use option.data"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-07-30
status: complete
---

# Phase 03 Plan 02: Remaining Sliders, Preset Selector, Copy-to-Slot Summary

**All four physics sliders and the preset/copy-to-slot dropdowns wired through panel-helpers.ts's new preset-domain builders (withActivePreset, withCopyToSlot, presetOptions, customSlotOptions, presetLabel), with a shared saveImmediate flush-and-merge helper preventing dropdown-vs-slider write races.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-07-30T17:29:00Z (approx.)
- **Completed:** 2026-07-30T17:41:13Z
- **Tasks:** 2
- **Files modified:** 3 (panel-helpers.ts, panel-helpers.test.ts, index.tsx)

## Accomplishments
- `plugin/src/panel-helpers.ts`: added `withActivePreset` (full-document active-preset switch, idempotent), `withCopyToSlot` (merges six physics fields + tap_click_in_gamescope from any source preset into a `CustomPresetId`-typed target slot while preserving that slot's own label), `presetOptions`/`customSlotOptions` (id-tuple-derived dropdown option lists, never `Object.keys`-derived), and `presetLabel` (single-id label resolution shared by both option builders and the copy-confirmation toast).
- `plugin/tests/panel-helpers.test.ts`: 12 new `node:test` cases (28 total, all passing) covering active-preset preservation/idempotency, copy-to-slot's label preservation/default-source/missing-slot-seeding behavior, and both option builders' cardinality (including the no-`presets`-key backstop).
- `plugin/src/index.tsx`: generalized the Friction-only handler into `onPhysicsFieldChange(field, value)`, added the three remaining sliders (Flick threshold, Speed with `editableValue`, Curve) all sharing the one `createDocDebouncer` instance from 03-01; added the Preset and Copy-to-slot `DropdownItem`s; added the disabled-preset hint row; added `saveImmediate`, the shared flush-and-merge immediate-save helper both dropdowns route through.
- Verified the label-preservation guard is load-bearing, not decorative: temporarily made `withCopyToSlot` overwrite the target label with a sentinel string, re-ran the suite, observed the expected two failures at `panel-helpers.test.ts:243:1` and `:286:1` (both showing the sentinel vs. the correct stored label), then reverted -- confirmed via `git diff --stat` showing no residual change.

## Task Commits

Each task was committed atomically:

1. **Task 1: Preset-domain document builders and option builders** - `020bea1` (feat)
2. **Task 2: Wire the remaining three sliders, the preset selector, and copy-to-slot into the panel** - `355c33a` (feat)

## Files Created/Modified
- `plugin/src/panel-helpers.ts` - Added `withActivePreset`, `withCopyToSlot`, `presetOptions`, `customSlotOptions`, `presetLabel`, and the `PresetOption`/`CustomPresetOption` option types.
- `plugin/tests/panel-helpers.test.ts` - 12 new test cases for the above.
- `plugin/src/index.tsx` - All four physics sliders on the shared debounce, Preset/Copy-to-slot dropdowns, disabled-preset hint row, `saveImmediate` flush-and-merge helper, generalized `onPhysicsFieldChange`.

## Decisions Made
- `saveImmediate` returns the RPC `Result` (or `undefined` when there was nothing pending to save) instead of `void`, letting `onCopyToSlot` gate its one deliberate success toast on `result?.ok` without re-implementing the try/catch/toast/refresh shape.
- Dropped the explicit `<ConfigDoc>` generic argument from the `createDocDebouncer(...)` call site (inherited from 03-01) so TypeScript's own inference from `doSave`'s parameter satisfies the plan's `grep -c 'createDocDebouncer('` single-instance check, which the explicit generic broke by inserting `<ConfigDoc>` between the function name and its call parens. See Deviations below.
- The copy-to-slot `DropdownItem` always renders `selectedOption={null}` with no persisted selection state, per UI-SPEC's own note that it is a fire-once action dropdown, not a state mirror.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Removed redundant explicit generic argument breaking the plan's own single-debouncer-instance grep**
- **Found during:** Task 2 (verifying the plan's own acceptance criteria)
- **Issue:** The 03-01 code called `createDocDebouncer<ConfigDoc>(300, doSave)` with an explicit generic type argument. This is semantically correct TypeScript, but it inserts `<ConfigDoc>` between the function name and its call parens, so the plan's acceptance-criteria check `grep -c 'createDocDebouncer('` (a literal-string search for the function name immediately followed by an opening paren) returned 0 instead of 1 -- a false negative on a real, single debouncer instance.
- **Fix:** Removed the explicit generic argument (`createDocDebouncer(300, doSave)`); TypeScript already infers `T = ConfigDoc` from `doSave`'s parameter type, confirmed by `tsc --noEmit` still passing with no type change.
- **Files modified:** `plugin/src/index.tsx`
- **Verification:** `tsc --noEmit --project plugin/tsconfig.json` exits 0; `grep -c 'createDocDebouncer(' plugin/src/index.tsx` now returns 1; `pnpm run build`, `node --test`, and `python3 -m pytest tests/ -q` all still pass.
- **Committed in:** `355c33a` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Zero behavior change (the debouncer instance count and semantics were already correct) -- purely a syntax adjustment so the plan's own automated acceptance check reflects reality. No scope creep.

## Issues Encountered
None.

## User Setup Required

None - no external service configuration required.

## Known Stubs

None - both dropdowns and all four sliders are fully wired to the real backend RPC path (`saveConfig`/`get_state`) via `panel-helpers.ts`'s builders; no placeholder data paths were introduced. Mode assignment and the Advanced section are out of scope for this plan by design (they land in plan 03-03).

## Next Phase Readiness
- `panel-helpers.ts` now exports the complete preset-domain surface (`withActivePreset`, `withCopyToSlot`, `presetOptions`, `customSlotOptions`, `presetLabel`) that plan 03-03's mode-assignment dropdowns and Advanced section will build on -- no further shaping expected there either, only additional call sites and the `mode_presets.desktop`/`.gamescope` field.
- `saveImmediate` in `index.tsx` is written generically enough (`(buildNext: (doc: ConfigDoc) => ConfigDoc) => Promise<Result | undefined>`) that 03-03's two mode dropdowns can reuse it directly rather than duplicating the flush-and-merge logic a third time.
- **Deferred to plan 03-04's `device/VERIFY-phase-03.md`:** the `minimumDpadGranularity` tuning question for the Speed slider (RESEARCH.md Assumption A2 -- left unset this plan per the plan's own instruction, `editableValue` is the lower-risk fallback already wired) should be recorded as an on-device observation item; and the FRT-03 concurrency edge (flush-and-merge under a real dropdown-tap-during-slider-settle) and idempotency edge (re-selecting the active preset) both need a daemon-log confirmation, matching this project's established deferred-verification pattern.

---
*Phase: 03-qam-control-panel*
*Completed: 2026-07-30*

## Self-Check: PASSED

All modified files and both task commits verified present on disk / in git history (see below).
