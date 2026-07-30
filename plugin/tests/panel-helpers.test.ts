import { test } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import fs from "node:fs";
import path from "node:path";

import {
  BOUNDS,
  STEPS,
  PRESET_IDS,
  DEFAULT_PRESET,
  SLOT_LABELS,
  readPresetField,
  quantizeToStep,
  withPresetField,
  withActivePreset,
  withCopyToSlot,
  presetOptions,
  customSlotOptions,
  presetLabel,
  createDocDebouncer,
  createSequenceGuard,
  physicsControlsDisabled,
  modeOptions,
  withModePreset,
  readModePreset,
} from "../src/panel-helpers.ts";
import type { ConfigDoc, PhysicsField, PresetDoc } from "../src/panel-helpers.ts";

// Local proxy for plugin/main.py's validate_structural mode_presets branch
// (see 03-03-PLAN.md's interfaces block) -- walks a produced document and
// checks the same conditions the backend checks, rather than reimplementing
// validation as production code. Every builder's output in this file is run
// through this so the frontend has a fast local "would the backend take
// this" proxy without adding a second validation authority.
function assertPassesBackendModePresetsCheck(doc: ConfigDoc): void {
  assert.strictEqual(doc.version, 2);
  assert.ok((PRESET_IDS as readonly string[]).includes(doc.active_preset));
  const modePresets = doc.mode_presets;
  if (modePresets !== undefined && modePresets !== null) {
    assert.strictEqual(typeof modePresets, "object");
    for (const mode of ["desktop", "gamescope"] as const) {
      if (!(mode in modePresets)) continue;
      const value = modePresets[mode];
      if (value !== null) {
        assert.ok(
          (PRESET_IDS as readonly string[]).includes(value as string),
          `mode_presets.${mode} is neither null nor a known preset id: ${String(value)}`,
        );
      }
    }
  }
  for (const id of PRESET_IDS) {
    if (id === "default") continue;
    const slot = doc.presets?.[id];
    if (slot !== undefined) {
      assert.strictEqual(typeof slot, "object");
    }
  }
}

// --- Fake timer pair (the injection seam createDocDebouncer accepts) ---
// A virtual clock + queue of {id, at, fn} entries, driven manually --
// real setTimeout in this suite would be slow and flaky (the debounce
// contract this file proves is exactly the reason the seam exists).
function makeFakeTimers() {
  let now = 0;
  let nextId = 1;
  const entries: { id: number; at: number; fn: () => void }[] = [];

  return {
    setTimeout(fn: () => void, ms: number): number {
      const id = nextId++;
      entries.push({ id, at: now + ms, fn });
      return id;
    },
    clearTimeout(id: number): void {
      const idx = entries.findIndex((e) => e.id === id);
      if (idx !== -1) entries.splice(idx, 1);
    },
    advance(ms: number): void {
      now += ms;
      // A fired callback may itself schedule a new timer (schedule()
      // called from inside flush) -- keep draining due entries in
      // scheduled order until none are left.
      let fired = true;
      while (fired) {
        fired = false;
        const due = entries.filter((e) => e.at <= now).sort((a, b) => a.at - b.at);
        if (due.length > 0) {
          const entry = due[0];
          entries.splice(entries.indexOf(entry), 1);
          entry.fn();
          fired = true;
        }
      }
    },
  };
}

// --- createDocDebouncer: coalescing / flush / cancel-on-flushNow ---

test("createDocDebouncer: many schedule() calls in one window flush exactly once, with the LAST document scheduled", () => {
  const timers = makeFakeTimers();
  const flushed: number[] = [];
  const debouncer = createDocDebouncer<number>(300, (doc) => flushed.push(doc), timers);

  debouncer.schedule(1);
  timers.advance(100);
  debouncer.schedule(2);
  timers.advance(100);
  debouncer.schedule(3);
  timers.advance(300);

  assert.deepStrictEqual(flushed, [3]);
});

test("createDocDebouncer: schedule() then flushNow() flushes once immediately; a later timer expiry does not double-fire", () => {
  const timers = makeFakeTimers();
  const flushed: number[] = [];
  const debouncer = createDocDebouncer<number>(300, (doc) => flushed.push(doc), timers);

  debouncer.schedule(1);
  debouncer.flushNow();
  assert.deepStrictEqual(flushed, [1]);

  timers.advance(1000);
  assert.deepStrictEqual(flushed, [1]);
});

test("createDocDebouncer: flushNow() with nothing pending never calls flush", () => {
  const timers = makeFakeTimers();
  const flushed: number[] = [];
  const debouncer = createDocDebouncer<number>(300, (doc) => flushed.push(doc), timers);

  debouncer.flushNow();
  assert.deepStrictEqual(flushed, []);
});

test("createDocDebouncer: two schedule() calls separated by more than the delay flush twice -- coalesces, does not swallow", () => {
  const timers = makeFakeTimers();
  const flushed: number[] = [];
  const debouncer = createDocDebouncer<number>(300, (doc) => flushed.push(doc), timers);

  debouncer.schedule(1);
  timers.advance(300);
  debouncer.schedule(2);
  timers.advance(300);

  assert.deepStrictEqual(flushed, [1, 2]);
});

// createDocDebouncer: pending()/cancel() (WR-05) -- pending() is the exact
// primitive index.tsx's refresh() (WR-01) depends on for correctness
// (refresh() only nulls pendingConfig.current when !debouncerRef.current
// .pending()), so it needs its own direct assertion, not just the manual
// reasoning a code review can offer. cancel() is production-called from
// saveImmediate's flush-and-merge path, with the same lack of coverage.

test("createDocDebouncer: pending() reflects the last scheduled document until flush, null before scheduling and after flush", () => {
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

test("createDocDebouncer: cancel() clears the pending document and timer; a later schedule() is unaffected", () => {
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

test("createDocDebouncer: cancel() with nothing pending is a no-op -- pending() stays null, a later schedule() still flushes", () => {
  const timers = makeFakeTimers();
  const flushed: number[] = [];
  const debouncer = createDocDebouncer<number>(300, (doc) => flushed.push(doc), timers);

  debouncer.cancel();
  assert.strictEqual(debouncer.pending(), null);

  debouncer.schedule(1);
  timers.advance(300);
  assert.deepStrictEqual(flushed, [1]);
});

// --- quantizeToStep ---

test("quantizeToStep: snaps to the nearest step and trims floating-point noise", () => {
  assert.strictEqual(quantizeToStep(0.15000000000000002, 0.01), 0.15);
  assert.strictEqual(quantizeToStep(3.04, 0.1), 3.0);
});

test("quantizeToStep: never clamps -- a value far outside a field's range comes back with its magnitude unchanged", () => {
  // 500.03 is far outside friction's [0.5, 10] range; quantizeToStep has
  // no bounds knowledge at all, so it must quantize the magnitude
  // as-is, not force it toward any range.
  assert.strictEqual(quantizeToStep(500.03, 0.1), 500.0);
});

// --- withPresetField: full-document preservation ---

const FULL_DOC: ConfigDoc = {
  version: 2,
  active_preset: "custom1",
  mode_presets: { desktop: null, gamescope: null },
  presets: {
    custom1: {
      label: "Custom 1",
      flick_threshold: 1000,
      friction: 3.0,
      speed_scale: 0.15,
      curve: 1.0,
      stop_speed: 30,
      max_speed: 8000,
      tap_click_in_gamescope: true,
    },
    custom2: {
      label: "Custom 2",
      flick_threshold: 900,
      friction: 2.5,
      speed_scale: 0.2,
      curve: 0.5,
      stop_speed: 25,
      max_speed: 7000,
      tap_click_in_gamescope: false,
    },
    custom3: {
      label: "Custom 3",
      flick_threshold: 1100,
      friction: 4.0,
      speed_scale: 0.1,
      curve: 0.8,
      stop_speed: 35,
      max_speed: 9000,
      tap_click_in_gamescope: true,
    },
  },
  tick: 0.008,
  device_filter: "",
  grab_in_gamescope: false,
  tap_max_duration: 0.18,
  tap_max_distance: 30.0,
  some_future_flag: true,
};

test("withPresetField: preserves every untouched top-level key, every other preset slot, an unrecognized top-level key, and the target slot's own label", () => {
  const next = withPresetField(FULL_DOC, "custom1", "friction", 5.5);

  assert.strictEqual(next.tick, FULL_DOC.tick);
  assert.strictEqual(next.device_filter, FULL_DOC.device_filter);
  assert.strictEqual(next.grab_in_gamescope, FULL_DOC.grab_in_gamescope);
  assert.strictEqual(next.tap_max_duration, FULL_DOC.tap_max_duration);
  assert.strictEqual(next.tap_max_distance, FULL_DOC.tap_max_distance);
  assert.strictEqual(next.some_future_flag, true);

  assert.deepStrictEqual(next.presets!.custom2, FULL_DOC.presets!.custom2);
  assert.deepStrictEqual(next.presets!.custom3, FULL_DOC.presets!.custom3);

  assert.strictEqual(next.presets!.custom1!.label, "Custom 1");
  assert.strictEqual(next.presets!.custom1!.friction, 5.5);
  assert.strictEqual(next.presets!.custom1!.flick_threshold, FULL_DOC.presets!.custom1!.flick_threshold);
  assert.strictEqual(next.presets!.custom1!.tap_click_in_gamescope, FULL_DOC.presets!.custom1!.tap_click_in_gamescope);

  // The original document must be untouched (deep copy, not mutation).
  assert.strictEqual(FULL_DOC.presets!.custom1!.friction, 3.0);
});

test("withPresetField: seeds a missing target slot from DEFAULT_PRESET with its positional label before applying the field", () => {
  const doc: ConfigDoc = { version: 2, active_preset: "custom2", presets: {} };
  const next = withPresetField(doc, "custom2", "curve", 0.25);

  assert.strictEqual(next.presets!.custom2!.label, "Custom 2");
  assert.strictEqual(next.presets!.custom2!.friction, DEFAULT_PRESET.friction);
  assert.strictEqual(next.presets!.custom2!.flick_threshold, DEFAULT_PRESET.flick_threshold);
  assert.strictEqual(next.presets!.custom2!.curve, 0.25);
});

test("withPresetField: never introduces a slot for the immutable id into a document that lacked one", () => {
  const doc: ConfigDoc = {
    version: 2,
    active_preset: "custom1",
    presets: { custom1: { ...DEFAULT_PRESET, label: "Custom 1" } },
  };
  const next = withPresetField(doc, "custom1", "friction", 6.0);

  assert.strictEqual("default" in (next.presets ?? {}), false);
});

// --- withActivePreset: full-document preservation + idempotency ---

test("withActivePreset: sets active_preset, preserves every other top-level key and every preset slot", () => {
  const next = withActivePreset(FULL_DOC, "custom2");

  assert.strictEqual(next.active_preset, "custom2");
  assert.deepStrictEqual(next.presets, FULL_DOC.presets);
  assert.strictEqual(next.tick, FULL_DOC.tick);
  assert.strictEqual(next.device_filter, FULL_DOC.device_filter);
  assert.strictEqual(next.some_future_flag, true);

  // The original document must be untouched (deep copy, not mutation).
  assert.strictEqual(FULL_DOC.active_preset, "custom1");
});

test("withActivePreset: re-selecting the already-active id returns a document deep-equal to the input (FRT-03 idempotency edge)", () => {
  const next = withActivePreset(FULL_DOC, "custom1");
  assert.deepStrictEqual(next, FULL_DOC);
});

// --- withCopyToSlot ---

test("withCopyToSlot: copies physics fields and tap_click_in_gamescope from source into target, preserving the target's own label and every other slot/top-level key", () => {
  const next = withCopyToSlot(FULL_DOC, "custom1", "custom2");

  assert.strictEqual(next.presets!.custom2!.flick_threshold, FULL_DOC.presets!.custom1!.flick_threshold);
  assert.strictEqual(next.presets!.custom2!.friction, FULL_DOC.presets!.custom1!.friction);
  assert.strictEqual(next.presets!.custom2!.speed_scale, FULL_DOC.presets!.custom1!.speed_scale);
  assert.strictEqual(next.presets!.custom2!.curve, FULL_DOC.presets!.custom1!.curve);
  assert.strictEqual(next.presets!.custom2!.stop_speed, FULL_DOC.presets!.custom1!.stop_speed);
  assert.strictEqual(next.presets!.custom2!.max_speed, FULL_DOC.presets!.custom1!.max_speed);
  assert.strictEqual(next.presets!.custom2!.tap_click_in_gamescope, FULL_DOC.presets!.custom1!.tap_click_in_gamescope);

  // The target slot's OWN label must survive the copy -- this is the
  // load-bearing assertion for T-03-05 (see 03-02-SUMMARY.md for the
  // observed-red-then-reverted proof this line actually guards it).
  assert.strictEqual(next.presets!.custom2!.label, "Custom 2");

  assert.deepStrictEqual(next.presets!.custom1, FULL_DOC.presets!.custom1);
  assert.deepStrictEqual(next.presets!.custom3, FULL_DOC.presets!.custom3);
  assert.strictEqual(next.tick, FULL_DOC.tick);
  assert.strictEqual(next.some_future_flag, true);

  // The original document must be untouched (deep copy, not mutation).
  assert.strictEqual(FULL_DOC.presets!.custom2!.friction, 2.5);
});

test("withCopyToSlot: sourcing from the immutable preset copies DEFAULT_PRESET's values and never adds a default slot to the document", () => {
  const doc: ConfigDoc = {
    version: 2,
    active_preset: "default",
    presets: {
      custom1: { ...DEFAULT_PRESET, label: "Custom 1", friction: 9.9, tap_click_in_gamescope: false },
    },
  };
  const next = withCopyToSlot(doc, "default", "custom1");

  assert.strictEqual(next.presets!.custom1!.friction, DEFAULT_PRESET.friction);
  assert.strictEqual(next.presets!.custom1!.flick_threshold, DEFAULT_PRESET.flick_threshold);
  assert.strictEqual(next.presets!.custom1!.tap_click_in_gamescope, DEFAULT_PRESET.tap_click_in_gamescope);
  assert.strictEqual(next.presets!.custom1!.label, "Custom 1");

  assert.strictEqual("default" in (next.presets ?? {}), false);
});

test("withCopyToSlot: into a slot the document does not yet carry seeds it from DEFAULT_PRESET with its positional label, then applies the copied physics", () => {
  const doc: ConfigDoc = {
    version: 2,
    active_preset: "custom1",
    presets: {
      custom1: { ...DEFAULT_PRESET, label: "Custom 1", friction: 7.0 },
    },
  };
  const next = withCopyToSlot(doc, "custom1", "custom3");

  assert.strictEqual(next.presets!.custom3!.label, "Custom 3");
  assert.strictEqual(next.presets!.custom3!.friction, 7.0);
  assert.strictEqual(next.presets!.custom3!.flick_threshold, DEFAULT_PRESET.flick_threshold);
});

// --- presetOptions / customSlotOptions / presetLabel ---

test("presetOptions: returns four options in PRESET_IDS order, 'Default' for the immutable id, stored labels for custom slots", () => {
  const options = presetOptions(FULL_DOC);

  assert.deepStrictEqual(
    options.map((o) => o.data),
    ["default", "custom1", "custom2", "custom3"],
  );
  assert.strictEqual(options[0].label, "Default");
  assert.strictEqual(options[1].label, "Custom 1");
  assert.strictEqual(options[2].label, "Custom 2");
  assert.strictEqual(options[3].label, "Custom 3");
});

test("presetOptions: a document with no presets key at all still returns four options (option set comes from the id tuple, never the document's keys)", () => {
  const doc: ConfigDoc = { version: 2, active_preset: "default" };
  const options = presetOptions(doc);

  assert.strictEqual(options.length, 4);
  assert.deepStrictEqual(
    options.map((o) => o.data),
    [...PRESET_IDS],
  );
  assert.strictEqual(options[1].label, "Custom 1");
});

test("customSlotOptions: returns exactly the three custom slots in order, never the immutable id", () => {
  const options = customSlotOptions(FULL_DOC);

  assert.deepStrictEqual(
    options.map((o) => o.data),
    ["custom1", "custom2", "custom3"],
  );
  assert.ok(!options.some((o) => (o.data as string) === "default"));
});

test("presetLabel: falls back to SLOT_LABELS when a slot is missing entirely or when it lacks its own label", () => {
  const docNoSlot: ConfigDoc = { version: 2, active_preset: "default", presets: {} };
  assert.strictEqual(presetLabel(docNoSlot, "custom2"), "Custom 2");

  const docSlotNoLabel: ConfigDoc = {
    version: 2,
    active_preset: "default",
    presets: { custom3: { ...DEFAULT_PRESET } as PresetDoc },
  };
  delete (docSlotNoLabel.presets!.custom3 as Record<string, unknown>).label;
  assert.strictEqual(presetLabel(docSlotNoLabel, "custom3"), "Custom 3");

  assert.strictEqual(presetLabel(FULL_DOC, "default"), "Default");
});

// --- modeOptions / withModePreset / readModePreset (D-38, D-06) ---

test("modeOptions: returns five options -- the four presets in PRESET_IDS order, plus a final 'none' option labeled 'None'", () => {
  const options = modeOptions(FULL_DOC);

  assert.strictEqual(options.length, 5);
  assert.deepStrictEqual(
    options.map((o) => o.data),
    ["default", "custom1", "custom2", "custom3", "none"],
  );
  assert.strictEqual(options[0].label, "Default");
  assert.strictEqual(options[1].label, "Custom 1");
  assert.strictEqual(options[4].label, "None");
});

test("withModePreset: sets mode_presets.desktop to the id string and leaves gamescope and every other key untouched", () => {
  const next = withModePreset(FULL_DOC, "desktop", "custom2");

  assert.strictEqual(next.mode_presets!.desktop, "custom2");
  assert.strictEqual(next.mode_presets!.gamescope, FULL_DOC.mode_presets!.gamescope);
  assert.strictEqual(next.tick, FULL_DOC.tick);
  assert.strictEqual(next.some_future_flag, true);
  assert.deepStrictEqual(next.presets, FULL_DOC.presets);

  // The original document must be untouched (deep copy, not mutation).
  assert.strictEqual(FULL_DOC.mode_presets!.desktop, null);

  assertPassesBackendModePresetsCheck(next);
});

test("withModePreset: choosing 'none' writes JSON null into that mode's slot -- an explicit null, key present not deleted", () => {
  const withDesktop = withModePreset(FULL_DOC, "desktop", "custom1");
  const next = withModePreset(withDesktop, "gamescope", "none");

  assert.strictEqual("gamescope" in next.mode_presets!, true);
  assert.strictEqual(next.mode_presets!.gamescope, null);
  // Strict identity check, not a falsy check -- null and the string "none"
  // are different on the wire; this is the whole point of this row.
  assert.strictEqual(next.mode_presets!.gamescope, null);

  assertPassesBackendModePresetsCheck(next);
});

test("withModePreset: on a document with no mode_presets key at all, creates it carrying both keys, the untouched one defaulting to null", () => {
  const doc: ConfigDoc = { version: 2, active_preset: "custom1" };
  const next = withModePreset(doc, "desktop", "custom2");

  assert.strictEqual(next.mode_presets!.desktop, "custom2");
  assert.strictEqual(next.mode_presets!.gamescope, null);

  assertPassesBackendModePresetsCheck(next);
});

test("readModePreset: returns the stored preset id when set, and 'none' when the stored value is null, absent, or mode_presets itself is missing", () => {
  assert.strictEqual(readModePreset(FULL_DOC, "desktop"), "none");

  const withAssigned = withModePreset(FULL_DOC, "desktop", "custom3");
  assert.strictEqual(readModePreset(withAssigned, "desktop"), "custom3");

  const docNoModePresets: ConfigDoc = { version: 2, active_preset: "default" };
  assert.strictEqual(readModePreset(docNoModePresets, "desktop"), "none");
  assert.strictEqual(readModePreset(docNoModePresets, "gamescope"), "none");

  const docMissingKey: ConfigDoc = { version: 2, active_preset: "default", mode_presets: { desktop: "custom1" } as ConfigDoc["mode_presets"] };
  assert.strictEqual(readModePreset(docMissingKey, "gamescope"), "none");
});

test("readModePreset: falls back to 'none' when the stored value is not a known preset id (hand-edited config.json corruption, WR-03)", () => {
  const docCorrupted: ConfigDoc = {
    version: 2,
    active_preset: "default",
    mode_presets: { desktop: "some-typo", gamescope: null } as unknown as ConfigDoc["mode_presets"],
  };
  assert.strictEqual(readModePreset(docCorrupted, "desktop"), "none");
});

test("withModePreset: a round-tripped document still satisfies the backend's structural rules (version 2, active_preset known, every mode_presets value null-or-known-id, every preset slot an object)", () => {
  let doc = withModePreset(FULL_DOC, "desktop", "custom2");
  doc = withModePreset(doc, "gamescope", "none");
  assertPassesBackendModePresetsCheck(doc);
});

// --- readPresetField ---

test("readPresetField: a field missing from an existing slot falls back to DEFAULT_PRESET's value", () => {
  const doc: ConfigDoc = {
    version: 2,
    active_preset: "custom1",
    presets: {
      custom1: {
        label: "Custom 1",
        flick_threshold: 1000,
        friction: 3,
        speed_scale: 0.15,
        stop_speed: 30,
        max_speed: 8000,
        tap_click_in_gamescope: true,
      } as PresetDoc,
    },
  };
  // simulate a hand-edited config.json that omits `curve` inside the slot
  delete (doc.presets!.custom1 as Record<string, unknown>).curve;

  assert.strictEqual(readPresetField(doc, "custom1", "curve"), DEFAULT_PRESET.curve);
});

test("readPresetField: a missing slot entirely falls back to DEFAULT_PRESET", () => {
  const doc: ConfigDoc = { version: 2, active_preset: "custom1", presets: {} };
  assert.strictEqual(readPresetField(doc, "custom1", "friction"), DEFAULT_PRESET.friction);
});

test("readPresetField: the immutable id always returns DEFAULT_PRESET, even when the doc carries a differing slot of that name", () => {
  const doc: ConfigDoc = {
    version: 2,
    active_preset: "default",
    presets: { default: { ...DEFAULT_PRESET, friction: 999 } },
  };
  assert.strictEqual(readPresetField(doc, "default", "friction"), DEFAULT_PRESET.friction);
});

// --- physicsControlsDisabled (D-42) ---

test("physicsControlsDisabled: true for the immutable id and for null, false for every custom id", () => {
  assert.strictEqual(physicsControlsDisabled("default"), true);
  assert.strictEqual(physicsControlsDisabled(null), true);
  assert.strictEqual(physicsControlsDisabled("custom1"), false);
  assert.strictEqual(physicsControlsDisabled("custom2"), false);
  assert.strictEqual(physicsControlsDisabled("custom3"), false);
});

// --- createSequenceGuard ---

test("createSequenceGuard: only the newest token is latest, even after further tokens are issued", () => {
  const guard = createSequenceGuard();
  const t1 = guard.begin();
  const t2 = guard.begin();

  assert.strictEqual(guard.isLatest(t2), true);
  assert.strictEqual(guard.isLatest(t1), false);

  const t3 = guard.begin();
  assert.strictEqual(guard.isLatest(t3), true);
  assert.strictEqual(guard.isLatest(t2), false);
  assert.strictEqual(guard.isLatest(t1), false);
});

// --- STEPS: every field's BOUNDS endpoints reachable from the low end ---

test("STEPS: every field's BOUNDS range is a whole number of steps (both endpoints reachable)", () => {
  for (const field of Object.keys(BOUNDS) as PhysicsField[]) {
    const [low, high] = BOUNDS[field];
    const step = STEPS[field];
    const stepsCount = (high - low) / step;
    const rounded = Math.round(stepsCount);
    assert.ok(
      Math.abs(stepsCount - rounded) < 1e-6,
      `${field}: (high-low)/step = ${stepsCount} is not a whole number of steps`,
    );
  }
});

// --- Constants sync: panel-helpers.ts must never drift from glide.py ---

const here = path.dirname(fileURLToPath(import.meta.url));
const glidePyPath = path.join(here, "..", "..", "src", "frickpad", "glide.py");
const glideSrc = fs.readFileSync(glidePyPath, "utf8");

test("constants sync: BOUNDS mirrors glide.py's BOUNDS dict for every field the panel exposes", () => {
  const bodyMatch = glideSrc.match(/BOUNDS: dict\[str, tuple\[float, float\]\] = \{([\s\S]*?)\n\}/);
  assert.ok(bodyMatch, "failed to locate the BOUNDS dict literal in glide.py's source text");
  const body = bodyMatch![1];

  const fieldRe = /"([a-z_]+)":\s*\(([\d.]+),\s*([\d.]+)\)/g;
  const parsed: Record<string, [number, number]> = {};
  let m: RegExpExecArray | null;
  while ((m = fieldRe.exec(body)) !== null) {
    parsed[m[1]] = [Number(m[2]), Number(m[3])];
  }

  // glide.py's BOUNDS has 9 entries (6 preset-owned + 3 global fields the
  // panel doesn't expose). A regex miss that silently parsed zero fields
  // would certify the sync test as green while comparing nothing.
  assert.strictEqual(
    Object.keys(parsed).length,
    9,
    "expected to parse exactly 9 BOUNDS fields out of glide.py -- a regex drift would silently compare zero fields",
  );

  for (const field of Object.keys(BOUNDS) as PhysicsField[]) {
    assert.deepStrictEqual(BOUNDS[field], parsed[field], `BOUNDS.${field} has drifted from glide.py`);
  }
});

test("constants sync: DEFAULT_PRESET mirrors glide.py's DEFAULT_PRESET constructor call field for field", () => {
  const bodyMatch = glideSrc.match(/DEFAULT_PRESET = Preset\(([\s\S]*?)\n\)/);
  assert.ok(bodyMatch, "failed to locate the DEFAULT_PRESET = Preset(...) call in glide.py's source text");
  const body = bodyMatch![1];

  const fieldRe = /(\w+)=("[^"]*"|True|False|[\d.]+)/g;
  const parsed: Record<string, string | number | boolean> = {};
  let m: RegExpExecArray | null;
  while ((m = fieldRe.exec(body)) !== null) {
    const raw = m[2];
    if (raw === "True") parsed[m[1]] = true;
    else if (raw === "False") parsed[m[1]] = false;
    else if (raw.startsWith('"')) parsed[m[1]] = raw.slice(1, -1);
    else parsed[m[1]] = Number(raw);
  }

  assert.strictEqual(
    Object.keys(parsed).length,
    8,
    "expected to parse exactly 8 DEFAULT_PRESET fields out of glide.py -- a regex drift would silently compare zero fields",
  );

  for (const field of Object.keys(DEFAULT_PRESET) as (keyof typeof DEFAULT_PRESET)[]) {
    assert.strictEqual(DEFAULT_PRESET[field], parsed[field], `DEFAULT_PRESET.${field} has drifted from glide.py`);
  }
});

test("constants sync: PRESET_IDS equals glide.py's PRESET_IDS tuple", () => {
  const match = glideSrc.match(/PRESET_IDS = \(([^)]*)\)/);
  assert.ok(match, "failed to locate PRESET_IDS = (...) in glide.py's source text");
  const parsed = match![1]
    .split(",")
    .map((s) => s.trim())
    .filter((s) => s.length > 0)
    .map((s) => s.replace(/^"|"$/g, ""));

  assert.strictEqual(parsed.length, 4, "expected to parse exactly 4 PRESET_IDS entries out of glide.py");
  assert.deepStrictEqual(parsed, [...PRESET_IDS]);
});

test("constants sync: SLOT_LABELS equals glide.py's _SLOT_LABELS dict", () => {
  const bodyMatch = glideSrc.match(/_SLOT_LABELS = \{([^}]*)\}/);
  assert.ok(bodyMatch, "failed to locate _SLOT_LABELS = {...} in glide.py's source text");
  const body = bodyMatch![1];

  const fieldRe = /"(\w+)":\s*"([^"]*)"/g;
  const parsed: Record<string, string> = {};
  let m: RegExpExecArray | null;
  while ((m = fieldRe.exec(body)) !== null) {
    parsed[m[1]] = m[2];
  }

  assert.strictEqual(Object.keys(parsed).length, 3, "expected to parse exactly 3 _SLOT_LABELS entries out of glide.py");
  assert.deepStrictEqual(SLOT_LABELS, parsed);
});
