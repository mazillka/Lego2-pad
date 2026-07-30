---
phase: 03-qam-control-panel
plan: 03
subsystem: ui
tags: [decky, react, typescript, node-test, debounce, dropdown, panel-helpers, mode-assignment]

# Dependency graph
requires:
  - phase: 03-qam-control-panel (plan 02)
    provides: "panel-helpers.ts's preset-domain builders (withActivePreset, withCopyToSlot, presetOptions, customSlotOptions, presetLabel) and index.tsx's saveImmediate flush-and-merge helper this plan's mode dropdowns reuse directly"
provides:
  - "plugin/src/panel-helpers.ts extended: ModeChoice type, modeOptions, withModePreset, readModePreset -- the none-to-null mapping the daemon's ModeWatcher/AppConfig.load require"
  - "plugin/src/index.tsx: Desktop/Game Mode DropdownItems on the saveImmediate path; Show advanced ToggleField gating Stop speed, Max speed, and the Tap-click toggle, all three on the shared 300ms debounce -- the panel is now feature-complete against FRT-01..06"
  - "plugin/tests/panel-helpers.test.ts: 6 new node:test cases including a local proxy of validate_structural's mode_presets rule, run against every mode-assignment builder output"
affects: ["03-04"]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Structural-proxy test assertion: rather than reimplementing validate_structural as production code, the test file walks a produced document and checks the same version/active_preset/mode_presets/preset-slot conditions the backend checks -- a fast local 'would the backend take this' check with no second validation authority."
    - "Boolean debounce field reuses the numeric slider's exact write path (withPresetField's boolean overload, same schedule() call, same disabled predicate) with no special-case timing -- a toggle participates in the shared debounce group identically to a slider drag."

key-files:
  created: []
  modified:
    - plugin/src/panel-helpers.ts
    - plugin/tests/panel-helpers.test.ts
    - plugin/src/index.tsx

key-decisions:
  - "readModePreset uses `value ?? \"none\"` rather than a truthy check -- PresetId values are always non-empty strings, so `??` (catches only null/undefined) is the correct operator and preserves the 'null and the string none are different on the wire' distinction the whole feature depends on."
  - "The Tap-click toggle's read path (tapClickValue()) and write path (onTapClickChange) are implemented locally in index.tsx rather than by literally calling the numeric-only readPresetField/generalizing onPhysicsFieldChange -- see Deviations below for why and how the same fallback/debounce semantics are preserved."
  - "modeOptions/withModePreset/readModePreset take the mode as a plain `\"desktop\" | \"gamescope\"` literal union rather than widening PresetId's dropdown-option shape further -- keeps the mode-assignment surface a separate, smaller type from the preset-domain surface it's built alongside."

patterns-established:
  - "Pattern: local read/write helper pair for a debounced boolean field (tapClickValue/onTapClickChange) mirrors the exported numeric fieldValue/onPhysicsFieldChange pair without needing a new panel-helpers.ts export -- kept in index.tsx since only the component needs it."

requirements-completed: [FRT-04, FRT-05]

coverage:
  - id: D1
    description: "Two DropdownItems (Desktop, Game Mode) list all four presets plus None; selecting one writes mode_presets.desktop/.gamescope on a full-document copy via saveImmediate (no debounce); choosing None writes JSON null, not the string \"none\"; selectedOption always equals one of the option data values"
    requirement: "FRT-04"
    verification:
      - kind: unit
        ref: "plugin/tests/panel-helpers.test.ts#modeOptions: returns five options...; #withModePreset: sets mode_presets.desktop...; #withModePreset: choosing 'none' writes JSON null...; #readModePreset: returns the stored preset id...; #withModePreset: a round-tripped document still satisfies the backend's structural rules"
        status: pass
      - kind: other
        ref: "grep -F '\"Desktop\"'/'Game Mode' plugin/src/index.tsx + code inspection of onModeChange/saveImmediate call sites (both dropdowns route through the existing flush-and-merge helper, no new save path introduced)"
        status: pass
    human_judgment: true
    rationale: "The actual on-device effect -- ModeWatcher picking up a newly-assigned preset on a real desktop/gamescope transition with the overlay closed -- is a device-only truth per this project's established Phase 1/2/03-01/03-02 deferred-verification pattern. Deferred to device/VERIFY-phase-03.md (plan 03-04). The wire-format correctness (null vs the string \"none\") is fully unit-proven here and does not depend on the device."
  - id: D2
    description: "Show advanced ToggleField gates a conditional render of Stop speed, Max speed, and the Tap-click toggle; local useState(false), never written into the config document or any storage; collapsed on every fresh QAM open because Content() genuinely unmounts on close"
    requirement: "FRT-05"
    verification:
      - kind: other
        ref: "grep -F 'Show advanced' plugin/src/index.tsx; negated grep for localStorage|sessionStorage|show_advanced (underscore form) confirms no persistence path exists; code inspection confirms showAdvanced is a plain useState with no config-document write anywhere"
        status: pass
    human_judgment: true
    rationale: "The 'collapsed on every fresh open' claim depends on Steam's QAM actually unmounting Content() on close, which can only be observed on the real device/overlay. Deferred to device/VERIFY-phase-03.md (plan 03-04), matching 03-01's own tracer-slice precedent for this exact unmount claim."
  - id: D3
    description: "Stop speed (1-200 step 1), Max speed (500-20000 step 100), and the Tap to click (Game Mode) toggle render inside the reveal, each with its String Inventory hint, sharing the SAME debounce group as the four main sliders -- a change to any of the seven resets the one shared 300ms timer"
    requirement: "FRT-05"
    verification:
      - kind: other
        ref: "test \"$(grep -c 'createDocDebouncer(' plugin/src/index.tsx)\" -eq 1 (still exactly one instance); code inspection: onPhysicsFieldChange (reused verbatim for stop_speed/max_speed) and onTapClickChange both call the same debouncerRef.current!.schedule(nextDoc)"
        status: pass
      - kind: unit
        ref: "plugin/tests/panel-helpers.test.ts's existing createDocDebouncer coalescing suite (03-01) proves the timer-reset/single-flush mechanism these new fields route through is unmodified"
        status: pass
    human_judgment: true
    rationale: "Confirming a real multi-control drag (a slider change plus a tap-click flip inside one 300ms window) produces exactly one save_config on the daemon log is device-only per this project's established pattern. Deferred to device/VERIFY-phase-03.md (plan 03-04)."
  - id: D4
    description: "The Advanced controls carry the same physicsControlsDisabled predicate as the main sliders; no control anywhere in the panel disables on service-stopped state; the panel reads in D-27 order (status/toggle, preset selector, physics sliders, mode assignment, Advanced) with no out-of-scope global-field controls added"
    requirement: "FRT-05"
    verification:
      - kind: other
        ref: "grep -n D-27 order check (Inertia < Preset < Flick threshold < Desktop < Show advanced, strictly increasing line numbers); negated grep for disabled={...service...}; negated grep for label=\"(Tick|Tap duration|Tap distance|Tap max duration|Tap max distance)\"; negated grep for setInterval|alwaysRender; negated grep for inlined min={[0-9]"
        status: pass
    human_judgment: false

duration: 15min
completed: 2026-07-30
status: complete
---

# Phase 03 Plan 03: Mode Assignment and Advanced Block Summary

**Desktop/Game Mode preset-assignment dropdowns with a real null-on-disk opt-out, plus a collapsed Advanced block (Stop speed, Max speed, Tap-click) folded into the same shared 300ms debounce as the main sliders -- the panel is now feature-complete against FRT-01..06.**

## Performance

- **Duration:** 15 min (approx.)
- **Started:** 2026-07-30T17:45:00Z (approx.)
- **Completed:** 2026-07-30T17:48:00Z
- **Tasks:** 2
- **Files modified:** 3 (panel-helpers.ts, panel-helpers.test.ts, index.tsx)

## Accomplishments
- `plugin/src/panel-helpers.ts`: added `ModeChoice` type, `modeOptions` (five options: four presets + a final `none` option labeled "None"), `withModePreset` (full-document builder mapping the chosen id or the literal `"none"` token to a real JSON `null`, creating `mode_presets` with both keys if missing), and `readModePreset` (reads back `PresetId | "none"`, directly usable as `selectedOption`).
- `plugin/tests/panel-helpers.test.ts`: 6 new `node:test` cases (34 total, all passing) covering option cardinality/order, the id-vs-null write path, missing-key seeding, the read-back fallback chain, and a local structural proxy of `validate_structural`'s `mode_presets` rule applied to every builder's output.
- `plugin/src/index.tsx`: added the `Desktop`/`Game Mode` `DropdownItem`s on the existing `saveImmediate` flush-and-merge path (no new save mechanism); added the `Show advanced` `ToggleField` (plain `useState(false)`, never persisted) gating `Stop speed`, `Max speed`, and the `Tap to click (Game Mode)` toggle, all three sharing the one existing `createDocDebouncer` instance via `onPhysicsFieldChange` (reused for `stop_speed`/`max_speed`) and a new `onTapClickChange` handler for the boolean field.
- Verified the null-vs-`"none"` distinction is load-bearing, not decorative: temporarily made `withModePreset` write the literal string `"none"` instead of `null`, re-ran the suite, observed the expected 2 failures (`panel-helpers.test.ts:21` and `:24`, the two tests asserting `null` via strict equality and the structural-proxy round-trip), then reverted -- confirmed via `git diff --stat` showing no residual change before the real commit.

## Task Commits

Each task was committed atomically:

1. **Task 1: Mode-assignment builder with the none-to-null mapping** - `845dce2` (test)
2. **Task 2: Mode dropdowns and the collapsible Advanced block** - `60019ba` (feat)

## Files Created/Modified
- `plugin/src/panel-helpers.ts` - Added `ModeChoice`, `ModeOption`, `modeOptions`, `withModePreset`, `readModePreset`.
- `plugin/tests/panel-helpers.test.ts` - 6 new test cases plus a shared `assertPassesBackendModePresetsCheck` structural-proxy helper.
- `plugin/src/index.tsx` - Mode assignment dropdowns, `Show advanced` reveal, Advanced sliders/toggle, `onModeChange`/`onTapClickChange`/`tapClickValue` helpers.

## Decisions Made
- `readModePreset` uses `value ?? "none"` (nullish coalescing, not a truthy check) so the `PresetId | "none"` return type and the null-vs-string distinction stay exactly aligned with what `selectedOption` needs.
- The Tap-click toggle's read (`tapClickValue()`) and write (`onTapClickChange`) paths are implemented as local, unexported helpers in `index.tsx` rather than by widening `readPresetField`/`onPhysicsFieldChange` to accept a boolean field -- see Deviations below.
- Mode (`"desktop" | "gamescope"`) is typed as its own plain literal union in the new builders rather than reusing or widening `PresetId`, keeping the mode-assignment surface distinct from the preset-domain surface.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug/Clarification] Tap-click toggle reads/writes via local helpers, not literally through readPresetField**
- **Found during:** Task 2 (implementing the Advanced block)
- **Issue:** The plan's action text says the Tap-click toggle should be "reading its checked value through `readPresetField`" -- but `readPresetField`'s signature is `(doc, presetId, field: PhysicsField): number`, and `tap_click_in_gamescope` is a boolean field not in the `PhysicsField` union. Calling it as written would be a type error; the private `readPresetTapClick` in `panel-helpers.ts` that has the right fallback logic is not exported and this task's `files` list is `plugin/src/index.tsx` only (no `panel-helpers.ts` change authorized for Task 2).
- **Fix:** Added a small local `tapClickValue()` reader in `index.tsx` with the identical fallback chain (immutable id or nothing loaded → `DEFAULT_PRESET.tap_click_in_gamescope`; otherwise the slot's own value or the same default), and a local `onTapClickChange(value: boolean)` writer that mirrors `onPhysicsFieldChange`'s guard/schedule shape exactly but calls `withPresetField(doc, activePreset, "tap_click_in_gamescope", value)` (the existing boolean overload) with no quantization step, since booleans have nothing to snap.
- **Files modified:** `plugin/src/index.tsx` (no `panel-helpers.ts` change was needed or made for this task)
- **Verification:** `tsc --noEmit`, `pnpm run build`, `node --test`, and `python3 -m pytest tests/ -q` all pass; the toggle's checked value and the field it writes both go through the exact same immutable-preset/disabled semantics as every numeric field.
- **Committed in:** `60019ba` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 bug/clarification)
**Impact on plan:** No behavior deviates from the plan's intent (same debounce group, same disabled predicate, same fallback-to-default semantics) -- purely an implementation-detail correction because the plan's prose named a function whose type signature does not fit a boolean field. No scope creep, no `panel-helpers.ts` API surface added beyond what Task 1 already committed.

## Issues Encountered
None.

## User Setup Required

None - no external service configuration required.

## Known Stubs

None - both mode dropdowns write real `mode_presets` values through `save_config`, and all three Advanced controls are fully wired to the real backend RPC path via the shared debounce/`saveImmediate` mechanisms already proven in 03-01/03-02. No placeholder data paths were introduced.

## Next Phase Readiness
- The panel is feature-complete against FRT-01 through FRT-06 as of this plan -- plan 03-04 is deploy/device-verification only, not further frontend feature work.
- `device/VERIFY-phase-03.md` (to be written in 03-04) needs to cover: mode-preset assignment actually driving `ModeWatcher` on a real desktop/gamescope transition with the overlay closed; Advanced collapsing on every fresh QAM open; a tap-click toggle change plus a slider drag inside one settle window producing exactly one daemon reload -- all three flagged as device-only (`human_judgment: true`) in this SUMMARY's `coverage` block.
- No new npm dependency was introduced (RESEARCH.md's Package Legitimacy Audit for this phase records zero new packages, matching T-03-SC's mitigation).

---
*Phase: 03-qam-control-panel*
*Completed: 2026-07-30*

## Self-Check: PASSED

All modified files (plugin/src/panel-helpers.ts, plugin/tests/panel-helpers.test.ts, plugin/src/index.tsx) and both task commits (845dce2, 60019ba) verified present on disk / in git history.
