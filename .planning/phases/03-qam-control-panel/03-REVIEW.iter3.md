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
  warning: 2
  info: 3
  total: 5
status: issues_found
---

# Phase 03: Code Review Report

**Reviewed:** 2026-07-30T00:00:00Z
**Depth:** standard
**Files Reviewed:** 5
**Status:** issues_found

## Summary

Re-review (iteration 2 of the `--auto` fix loop). Confirmed the three prior
warnings are genuinely fixed, not just relabeled:

- **WR-01** (commit `76625ff`): `refresh()` now checks `debouncerRef.current?.pending()`
  before nulling `pendingConfig.current`. Traced the exact interleaving the original
  finding described (edit A saves → its `refresh()` is in flight → user starts edit B →
  A's `refresh()` resolves) and confirmed the guard correctly preserves B's local
  reflection: `pending()` is only false once nothing newer is queued, so A can no longer
  clobber B's display. Also checked the sequence-guard interaction (two overlapping
  `refresh()` calls, tokens N and N+1 resolving out of order) — no reintroduced race.
- **WR-02** (commit `f4850eb`): the module-scope `activePreset` used to gate rendering
  (`index.tsx:294-298`) now validates `doc.active_preset` against `PRESET_IDS` before
  casting, matching `readPresetField`/`presetLabel`'s existing defensive pattern.
- **WR-03** (commit `9b8949c`): `readModePreset` (`panel-helpers.ts:344-350`) now
  validates the stored value against `PRESET_IDS`, falling back to `"none"`; a
  regression test (`tests/panel-helpers.test.ts:455-462`) locks this in.

`tsc --noEmit` is clean and `node --test "tests/**/*.test.ts"` passes 35/35 (up from
34 — the WR-03 regression test).

However, tracing WR-02's fix to its actual boundary surfaced that it was applied in
only one of four places `doc.active_preset` is read and cast in `index.tsx`. The three
mutation handlers (`onPhysicsFieldChange`, `onTapClickChange`, `onCopyToSlot`) each
independently recompute their own **unvalidated** local `activePreset`/`from` from the
same raw, unchecked source WR-02 was written to stop trusting — they do not reference
the now-validated module-scope `activePreset` const, despite being defined in the same
closure and able to. This is the same underlying defect, left open on three of its four
call sites. Also found a test-coverage gap: `DocDebouncer.pending()` and `.cancel()`
are both now called from production code (`pending()` is the correctness-critical
primitive WR-01's fix depends on) but neither has a single direct unit test in
`panel-helpers.test.ts`, unlike every other public method on the debouncer.

No blocker-level defects. Findings below are both new (not carried over from the prior
review — WR-01/02/03 are closed) and represent an incomplete application of a fix
rather than a distinct newly-introduced bug.

## Warnings

### WR-04: WR-02's active_preset validation was applied to the render path but not to the three mutation-handler call sites that read the same raw value

**File:** `plugin/src/index.tsx:186` (`onPhysicsFieldChange`), `209` (`onTapClickChange`), `263` (`onCopyToSlot`)

**Issue:** The fix for WR-02 added validated membership-checking only at the
module-scope `activePreset` used for `disabled`/render decisions (`index.tsx:294-298`).
Three other sites in the same file still read `doc.active_preset` raw and cast/coerce
it without checking `PRESET_IDS` membership:

```ts
// onPhysicsFieldChange, line 186
const activePreset = doc?.active_preset ?? null;
if (!doc || activePreset === "default" || activePreset === null) {
  return;
}
// ... later: withPresetField(doc, activePreset, field, quantized)

// onTapClickChange, line 209 — identical pattern

// onCopyToSlot, line 263
const from = (doc.active_preset as PresetId | undefined) ?? "default";
// ... later: withCopyToSlot(d, from, to)
```

For `onPhysicsFieldChange`/`onTapClickChange`, the corresponding sliders/toggle are
rendered `disabled={physicsControlsDisabled(activePreset)}` using the *validated*
outer variable, so in the common case the handler can't fire with a corrupted
`active_preset` — but the code's own comment ("guard here too since onChange can
theoretically still fire") explicitly treats this local recheck as the second line of
defense for exactly that theoretical case, and that second line of defense still trusts
the unvalidated value. If it ever fires, `withPresetField`/`withCopyToSlot` will create
or write into a `presets[<garbage-id>]` slot — the same "sliders light up, save fails,
snap-back" dead end WR-02 fixed for the read/render path.

`onCopyToSlot` is materially different: the "Copy current values to…" `DropdownItem`
(`index.tsx:356-363`) has **no** `disabled` prop tied to `physicsControlsDisabled` at
all, so this handler is always reachable regardless of whether `active_preset` is
valid — there is no first line of defense here, unlike the sliders. With a corrupted
`config.json` that also happens to carry a stray `presets.<garbage-id>` object (a
hand-edited file can contain arbitrary string keys even though `ConfigDoc.presets` is
typed `Partial<Record<PresetId, PresetDoc>>` — TypeScript's type does not constrain the
JSON at runtime), `readPresetField`/`readPresetTapClick` will happily read from that
object-keyed-by-arbitrary-string slot (plain JS indexing, no type check at runtime) and
copy its contents into a real custom slot. The resulting document would then fail
`validate_structural` on save only because of the *unrelated* stray key still present
in `presets`, not because the copy itself was rejected — a confusing failure mode
whose root cause (a corrupted `active_preset`/stray preset key) is invisible to the
resulting toast.

**Fix:** Reuse the already-validated module-scope `activePreset` instead of
recomputing a raw one in each handler:

```ts
function onPhysicsFieldChange(field: PhysicsField, value: number) {
  const doc = currentDoc();
  if (!doc || physicsControlsDisabled(activePreset)) {
    return;
  }
  // activePreset is now guaranteed a validated CustomPresetId here
  ...
}
```

```ts
async function onCopyToSlot(to: CustomPresetId) {
  const doc = currentDoc();
  if (!doc) {
    return;
  }
  const from = activePreset ?? "default"; // validated, not a raw cast
  ...
}
```

(Requires hoisting `activePreset`'s computation above these function definitions, or
making it accessible via closure order — since `Content()` is one function body,
either reordering the `const activePreset = ...` block above the handler definitions,
or extracting the validation into a small helper called from both places, resolves the
duplication cleanly.)

### WR-05: `DocDebouncer.pending()` and `.cancel()` are called from production code but have zero direct unit test coverage

**File:** `plugin/tests/panel-helpers.test.ts` (missing); production call sites at
`plugin/src/index.tsx:138` (`pending()`) and `plugin/src/index.tsx:230` (`cancel()`)

**Issue:** `DocDebouncer` exposes four public methods (`schedule`, `flushNow`,
`cancel`, `pending`). `panel-helpers.test.ts` has four dedicated tests exercising
`schedule`/`flushNow` interplay (coalescing, flush-then-late-timer, flush-with-nothing-
pending, two-separated-flushes) but not one that calls `.cancel()` or `.pending()`
directly and asserts on its return value or its effect on subsequent `schedule()`/
`flushNow()` behavior. This module's own stated design premise (top-of-file comment)
is that pure logic lives here specifically *so it can be unit tested* — unlike the
React orchestration in `index.tsx` (see prior review's IN-01, appropriately not
re-flagged), there is no structural reason these two methods are untested.

This gap is more than cosmetic now: `pending()` is the exact primitive the WR-01 fix
(`index.tsx:138`) depends on for correctness (`refresh()` only nulls
`pendingConfig.current` when `!debouncerRef.current?.pending()`). A future refactor of
`createDocDebouncer` that subtly changes when `pendingDoc` is cleared relative to when
`flush` is invoked — e.g., clearing it *after* calling `flush` instead of before, or
some other reordering — would silently reintroduce the WR-01 flicker with no test
anywhere in the suite catching it, because the only thing exercising `pending()`'s
contract today is the manual reasoning in this review, not an assertion.

**Fix:** Add direct tests for both methods, e.g.:

```ts
test("DocDebouncer.pending(): reflects the last scheduled document until flush, null before/after", () => {
  const timers = makeFakeTimers();
  const debouncer = createDocDebouncer<number>(300, () => {}, timers);

  assert.strictEqual(debouncer.pending(), null);
  debouncer.schedule(1);
  assert.strictEqual(debouncer.pending(), 1);
  debouncer.schedule(2);
  assert.strictEqual(debouncer.pending(), 2);
  timers.advance(300);
  assert.strictEqual(debouncer.pending(), null);
});

test("DocDebouncer.cancel(): clears the pending document and timer; a later schedule() is unaffected", () => {
  const timers = makeFakeTimers();
  const flushed: number[] = [];
  const debouncer = createDocDebouncer<number>(300, (doc) => flushed.push(doc), timers);

  debouncer.schedule(1);
  debouncer.cancel();
  assert.strictEqual(debouncer.pending(), null);
  timers.advance(1000);
  assert.deepStrictEqual(flushed, []); // the cancelled schedule must never flush

  debouncer.schedule(2);
  timers.advance(300);
  assert.deepStrictEqual(flushed, [2]);
});
```

## Info

Carried over from the prior review, unchanged and intentionally not re-fixed —
included for completeness, not re-escalated:

### IN-01: `Content()` is a large, untested-at-the-integration-level component

**File:** `plugin/src/index.tsx:58-489`
**Issue:** Unchanged from the prior review. The orchestration logic (six mutation
handlers, debouncer, sequence guard) still has no automated test coverage by design —
pure logic is factored into `panel-helpers.ts` specifically so it can be tested without
React.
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
