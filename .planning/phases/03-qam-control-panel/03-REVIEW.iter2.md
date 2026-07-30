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
  warning: 3
  info: 3
  total: 6
status: issues_found
---

# Phase 03: Code Review Report

**Reviewed:** 2026-07-30T00:00:00Z
**Depth:** standard
**Files Reviewed:** 5
**Status:** issues_found

## Summary

Reviewed the QAM control panel's pure logic layer (`panel-helpers.ts`), the React
component that wires it to `@decky/api` (`index.tsx`), its `node --test` suite, the
frontend `package.json`, and the on-device verification checklist. `tsc --noEmit` is
clean and `node --test "tests/**/*.test.ts"` passes 34/34 on the installed Node
v22.22.2. The full-document builder discipline (`withPresetField`/`withActivePreset`/
`withCopyToSlot`/`withModePreset`) is genuinely deep-copy-safe and well covered by
tests; the debounce/sequence-guard primitives in `panel-helpers.ts` are correct and
unit-proven. Cross-checked the RPC contract against `plugin/main.py` (read-only
reference) and found the frontend's `State`/`Result`/`ServiceState` shapes match the
backend's actual return values.

No blocker-level defects found — no security issues, no data-loss paths, no crashes.
Three warning-level robustness/correctness gaps were found in `index.tsx` and
`panel-helpers.ts`, all in the "trust boundary between hand-edited `config.json` and
the render layer" and "concurrent edit vs. in-flight save" categories — both areas the
codebase's own comments show awareness of elsewhere, making these gaps look like
inconsistencies against the module's own established defensive pattern rather than
oversights of a new concept.

## Warnings

### WR-01: `refresh()` can clear a newer pending edit's local reflection, causing a transient value reversion during active tuning

**File:** `plugin/src/index.tsx:104-134` (`refresh`), `151-164` (`doSave`), `213-234` (`saveImmediate`); the unused escape hatch is `plugin/src/panel-helpers.ts:363` / `416-418` (`DocDebouncer.pending()`)

**Issue:** `refresh()` unconditionally executes `pendingConfig.current = null` on a
successful `get_state()` response (line 125). `currentDoc()` (line 85-87) reads
`pendingConfig.current ?? state?.config`, so once this is nulled, every slider/toggle
renders from `state.config` again.

Sequence that reproduces the flicker without any single step being individually
wrong: user drags a slider (edit A) → 300ms debounce fires → `doSave(A)` starts →
`saveConfig(A)` resolves → **before** `doSave`'s subsequent `refresh()` call resolves
its own `getState()` round trip, the user drags the slider again (edit B) →
`onPhysicsFieldChange` sets `pendingConfig.current = B` and calls
`debouncerRef.current.schedule(B)` (a fresh 300ms timer, independent of A's in-flight
`refresh()`) → A's `refresh()` finally resolves → `setState(result)` (reflecting A)
and `pendingConfig.current = null` — even though a genuinely newer, not-yet-saved
edit (B) exists. For the remainder of B's 300ms window, `currentDoc()` returns
`state.config` (A) instead of B, so the slider visually snaps backward from B to A,
then snaps forward again once B's timer fires and its own `refresh()` completes.

B itself is not lost — the debouncer's own `pendingDoc` closure (in
`createDocDebouncer`) holds B independently of `pendingConfig.current` and will still
flush it correctly, including on unmount via `flushNow()`. This is a display-only
regression, not a data-loss bug, but it directly undermines the "flick → feel → nudge
→ flick again" interaction loop the whole phase's debounce design exists to protect
(see `03-UI-SPEC.md`'s Interaction & Timing Contract, point 3), because during exactly
that loop the owner would see their last input revert before their eyes.

Notably, `DocDebouncer` already exposes a `pending()` accessor (`panel-helpers.ts:363,
416-418`) that looks purpose-built to answer "is there a newer edit still queued" —
but it is never called anywhere in `index.tsx`.

**Fix:** Don't null `pendingConfig.current` in `refresh()` if the debouncer still has
something pending for the same field set, e.g.:

```ts
setState(result);
if (!debouncerRef.current?.pending()) {
  pendingConfig.current = null;
}
setInitialFetchDone(true);
```

(A generation-counter tied to `pendingConfig` itself would also work and is more
robust against `saveImmediate`'s parallel usage of `pendingConfig.current`.)

### WR-02: `active_preset` is trusted via an unchecked cast, unlike every other reader in this module

**File:** `plugin/src/index.tsx:271`

**Issue:**

```ts
const activePreset: PresetId | null = (doc?.active_preset as PresetId | undefined) ?? null;
```

`doc.active_preset` comes straight from `state.config`, which in turn comes from the
backend's `get_state()`, which (per `plugin/main.py`'s own comments) does a raw
`json.load` of `config.json` with **no** validation on read — `validate_structural`
only runs on the `save_config` write path. A hand-edited `config.json` (a scenario
this codebase explicitly designs around elsewhere — see `readPresetField`,
`presetLabel`, `tapClickValue` all defending against exactly this) with an
`active_preset` value outside `PRESET_IDS` (e.g. a typo, or a value valid in a future
schema version) is cast straight through as if it were a real `PresetId`.

Concretely, `physicsControlsDisabled(activePreset)` (`panel-helpers.ts:114-116`) only
checks `activePreset === null || activePreset === "default"` — a corrupted, unknown
id is neither, so it evaluates `false` and the sliders render **enabled**. Dragging
one then calls `withPresetField(doc, activePreset, field, value)`, which (because
`activePreset` type-narrows to `CustomPresetId` after the `"default"`/`null` guard in
`onPhysicsFieldChange`, even though the *runtime* value isn't a valid id) creates a
brand-new, bogus `presets[<garbage>]` slot. The backend's `validate_structural` will
reject that unknown slot on save (`unknown preset id(s) in presets: [...]`), so the
edit is not silently persisted — but the user sees the controls light up as tunable
for a slot that isn't real, followed by a save-failure toast and a snap-back, which is
a confusing dead end rather than the immediate, structural "disabled" treatment the
rest of the design gives every other invalid-input case.

**Fix:** Validate membership before trusting the value, mirroring the pattern already
used in `readPresetField`/`presetLabel`:

```ts
const rawActivePreset = doc?.active_preset;
const activePreset: PresetId | null =
  typeof rawActivePreset === "string" && (PRESET_IDS as readonly string[]).includes(rawActivePreset)
    ? (rawActivePreset as PresetId)
    : null;
```

(`PRESET_IDS` is already exported from `panel-helpers.ts` and would need adding to
the import list in `index.tsx`.)

### WR-03: `readModePreset` doesn't validate the stored value against `PRESET_IDS`, unlike its sibling readers

**File:** `plugin/src/panel-helpers.ts:344-347`

**Issue:**

```ts
export function readModePreset(doc: ConfigDoc, mode: "desktop" | "gamescope"): ModeChoice {
  const value = doc.mode_presets?.[mode];
  return value ?? "none";
}
```

The doc comment above this function asserts it "Always returns a value that is one
of `modeOptions()`'s own `data` values, so it can be handed to `selectedOption`
directly" — but this is only true when `config.json` was written exclusively via
`withModePreset` (which is type-safe) or passed through `save_config`'s
`validate_structural` (which does check `mode_presets.<mode>` membership on write).
Because `get_state()`'s read path performs no validation (see WR-02's discussion of
`plugin/main.py`'s raw `json.load`), a hand-edited `config.json` with, say,
`"mode_presets": {"desktop": "some-typo"}` would flow straight through: `readModePreset`
returns the literal string `"some-typo"` as a `ModeChoice`, which is not a value
`modeOptions()` ever produces, so it's handed to `DropdownItem`'s `selectedOption`
without a matching option — silently failing to highlight any selection instead of
falling back to the documented `"none"` semantics the way `readPresetField` falls
back to `DEFAULT_PRESET` for an equivalent read-time corruption.

**Fix:** Validate membership the same way, falling back to `"none"`:

```ts
export function readModePreset(doc: ConfigDoc, mode: "desktop" | "gamescope"): ModeChoice {
  const value = doc.mode_presets?.[mode];
  if (typeof value === "string" && (PRESET_IDS as readonly string[]).includes(value)) {
    return value as PresetId;
  }
  return "none";
}
```

## Info

### IN-01: `Content()` is a large, untested-at-the-integration-level component

**File:** `plugin/src/index.tsx:57-462`

**Issue:** The component owns six mutation handlers, a debouncer, a sequence guard,
and two refs, all in one ~400-line function. `panel-helpers.ts`'s pure functions are
thoroughly unit tested, but the orchestration logic that actually wires them together
in `index.tsx` — including the `refresh()`/`pendingConfig` interplay flagged in WR-01
— has zero automated test coverage (by design, per the module header comment: pure
logic is factored out specifically so it's testable without React). That tradeoff is
reasonable, but it does mean WR-01-class bugs in the orchestration layer itself are
structurally invisible to `node --test` and can only be caught by manual/device
verification or a future React-Testing-Library-style harness.

**Fix:** No action required for this phase; consider extracting the mutation
handlers + refs into a `usePanelState()`-style custom hook in a future phase so the
orchestration logic can be exercised with `renderHook` without a full Decky runtime.

### IN-02: No `engines` field constraining the Node version `node --test` on `.ts` files depends on

**File:** `plugin/package.json:1-31`

**Issue:** `"test": "node --test \"tests/**/*.test.ts\""` relies on Node's native
TypeScript type-stripping to load `.ts` test files without a build step (confirmed
working on the currently installed v22.22.2). This capability's default-on/flagged
status has moved across recent Node minor/major versions; nothing in `package.json`
pins a minimum, so a contributor on an older Node install would get a runtime failure
with no signpost pointing at the actual cause (Node version, not a test bug).

**Fix:** Add an `engines` field, e.g. `"engines": { "node": ">=22.6.0" }` (adjust to
whatever minimum is actually verified to work), and consider a one-line note in the
test script's failure path or README about why `.ts` test files run without a build
step.

### IN-03: Unnecessary type assertion in `modeOptions`

**File:** `plugin/src/panel-helpers.ts:321`

**Issue:** `{ data: id as ModeChoice, label: presetLabel(doc, id) }` — `id` is already
typed `PresetId` from the `PRESET_IDS` tuple, and `PresetId` is a subset of
`ModeChoice` (`PresetId | "none"`), so the value is already assignable without a cast.

**Fix:**

```ts
return [...PRESET_IDS.map((id) => ({ data: id, label: presetLabel(doc, id) })), { data: "none", label: "None" }];
```

---

_Reviewed: 2026-07-30T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
