/**
 * Pure, erasable-TypeScript panel logic for the frickpad QAM control panel.
 *
 * No React, no @decky/* imports here -- this module is a plain data/logic
 * layer so `node --test` can load it directly (Node's native type
 * stripping) without a build step or @types/node. Constants below mirror
 * `src/frickpad/glide.py` field for field (D-28); `plugin/tests/panel-helpers.test.ts`
 * is the automated drift guard that keeps this copy honest.
 */

// --- Preset id / physics-field constants (mirrors src/frickpad/glide.py) ---

export const PRESET_IDS = ["default", "custom1", "custom2", "custom3"] as const;

export type PresetId = (typeof PRESET_IDS)[number];

// Every preset id except the immutable one -- the type that makes writing
// into "default" a compile error rather than a runtime refusal (D-42's
// sibling guarantee for the write side).
export type CustomPresetId = Exclude<PresetId, "default">;

// The six numeric fields the panel's sliders read/write. `label` and
// `tap_click_in_gamescope` are part of PresetDoc but are not "physics"
// fields in this sense.
export type PhysicsField =
  | "flick_threshold"
  | "friction"
  | "speed_scale"
  | "curve"
  | "stop_speed"
  | "max_speed";

export interface PresetDoc {
  label: string;
  flick_threshold: number;
  friction: number;
  speed_scale: number;
  curve: number;
  stop_speed: number;
  max_speed: number;
  tap_click_in_gamescope: boolean;
}

// Mirrors src/frickpad/glide.py's DEFAULT_PRESET module constant exactly.
// The daemon never reads presets.default from disk -- AppConfig.preset
// ("default") returns this constant unconditionally, which is what makes
// immutability structural. readPresetField below mirrors that for the
// panel's own render path.
export const DEFAULT_PRESET: PresetDoc = {
  label: "Default",
  flick_threshold: 1000.0,
  friction: 3.0,
  speed_scale: 0.15,
  curve: 1.0,
  stop_speed: 30.0,
  max_speed: 8000.0,
  tap_click_in_gamescope: true,
};

// Positional labels a custom slot gets when it's seeded fresh (missing
// entirely from the document) -- mirrors src/frickpad/glide.py's
// _SLOT_LABELS exactly.
export const SLOT_LABELS: Record<CustomPresetId, string> = {
  custom1: "Custom 1",
  custom2: "Custom 2",
  custom3: "Custom 3",
};

// Inclusive low/high bounds for the six preset-owned numeric fields only
// (the three global AppConfig fields -- tick, tap_max_duration,
// tap_max_distance -- are not panel-editable this phase, see UI-SPEC
// section 5's "out of scope" note). Mirrors src/frickpad/glide.py's BOUNDS
// dict for these six keys exactly.
export const BOUNDS: Record<PhysicsField, readonly [number, number]> = {
  flick_threshold: [100.0, 5000.0],
  friction: [0.5, 10.0],
  speed_scale: [0.01, 2.0],
  curve: [0.0, 1.0],
  stop_speed: [1.0, 200.0],
  max_speed: [500.0, 20000.0],
};

// Step size per field, derived from each BOUNDS pair's own numeric
// precision (D-28) -- not an invented gamepad-ergonomics scheme. This is
// what guarantees the slider can never offer a value one step outside
// what the daemon accepts.
export const STEPS: Record<PhysicsField, number> = {
  flick_threshold: 100,
  friction: 0.1,
  speed_scale: 0.01,
  curve: 0.05,
  stop_speed: 1,
  max_speed: 100,
};

// The whole v2 config document. `[key: string]: unknown` is deliberate:
// the panel must never drop an unrecognized top-level key (tick,
// device_filter, grab_in_gamescope, tap_max_duration, tap_max_distance,
// and anything future) on a round trip -- see withPresetField below.
export interface ConfigDoc {
  version: number;
  active_preset: PresetId;
  mode_presets?: { desktop: PresetId | null; gamescope: PresetId | null };
  presets?: Partial<Record<PresetId, PresetDoc>>;
  [key: string]: unknown;
}

// --- Disabled predicate (D-42) ---

// The D-42 guarantee lives in this signature: the parameter list accepts
// only the active-preset id, never service state, so a disabled flag
// computed anywhere else in the panel structurally cannot depend on
// whether the daemon is running.
export function physicsControlsDisabled(activePreset: PresetId | null): boolean {
  return activePreset === null || activePreset === "default";
}

// --- Reads ---

// Falls back to DEFAULT_PRESET's own value when the slot or the field is
// absent (a hand-edited partial config.json) -- this is what keeps a
// missing field from rendering NaN/undefined instead of the daemon's own
// default. Always returns the DEFAULT_PRESET value for the immutable id,
// even if the document happens to carry a differing "default" slot: the
// daemon never reads that slot either.
export function readPresetField(doc: ConfigDoc, presetId: PresetId, field: PhysicsField): number {
  if (presetId === "default") {
    return DEFAULT_PRESET[field];
  }
  const slot = doc.presets?.[presetId];
  const value = slot?.[field];
  return typeof value === "number" ? value : DEFAULT_PRESET[field];
}

// --- Quantization (never clamps) ---

function decimalsOf(step: number): number {
  const s = String(step);
  const i = s.indexOf(".");
  return i === -1 ? 0 : s.length - i - 1;
}

// Snaps `value` to the nearest multiple of `step` and trims to that
// step's own decimal precision, so float accumulation noise (e.g.
// 0.15000000000000002) collapses to the value the control actually
// displays (0.15). Deliberately does NOT bound the result into any
// range -- rounding to a step is not the same as forcing a value into
// range, and the daemon's own doctrine is to refuse an out-of-range
// value rather than silently clamp it.
export function quantizeToStep(value: number, step: number): number {
  const decimals = decimalsOf(step);
  const snapped = Math.round(value / step) * step;
  return Number(snapped.toFixed(decimals));
}

// --- Full-document builder ---

// Returns a deep copy of the whole document with exactly one field of
// one custom preset slot changed. Every other top-level key, every other
// preset slot, and every other field inside the target slot (including
// its label) is carried through untouched -- this is the full-document
// discipline D-17/T-03-01 depend on. Accepting only CustomPresetId is
// what makes writing the immutable slot a compile error. If the target
// slot is missing entirely it is seeded from DEFAULT_PRESET plus its
// positional SLOT_LABELS label first, mirroring what AppConfig.load does
// on the daemon side -- this builder must never introduce a slot for the
// immutable preset id into a document that lacks one.
export function withPresetField(
  doc: ConfigDoc,
  presetId: CustomPresetId,
  field: PhysicsField,
  value: number,
): ConfigDoc;
export function withPresetField(
  doc: ConfigDoc,
  presetId: CustomPresetId,
  field: "tap_click_in_gamescope",
  value: boolean,
): ConfigDoc;
export function withPresetField(
  doc: ConfigDoc,
  presetId: CustomPresetId,
  field: PhysicsField | "tap_click_in_gamescope",
  value: number | boolean,
): ConfigDoc {
  const next: ConfigDoc = structuredClone(doc);
  const existingSlot = next.presets?.[presetId];
  const baseSlot: PresetDoc = existingSlot ?? {
    ...DEFAULT_PRESET,
    label: SLOT_LABELS[presetId],
  };
  const updatedSlot: PresetDoc = { ...baseSlot, [field]: value } as PresetDoc;
  next.presets = { ...(next.presets ?? {}), [presetId]: updatedSlot };
  return next;
}

// --- Preset-domain builders: active-preset switch, copy-to-slot ---

// Sets active_preset on a full deep copy; every other key and slot is
// carried through untouched. Calling this with the id already active still
// produces a fresh deep copy, but one that is deep-equal to the input --
// the builder deliberately does not short-circuit (see 03-02-PLAN.md's
// flagged idempotency assumption).
export function withActivePreset(doc: ConfigDoc, id: PresetId): ConfigDoc {
  const next: ConfigDoc = structuredClone(doc);
  next.active_preset = id;
  return next;
}

const PHYSICS_FIELDS: readonly PhysicsField[] = [
  "flick_threshold",
  "friction",
  "speed_scale",
  "curve",
  "stop_speed",
  "max_speed",
];

// Boolean counterpart to readPresetField -- same fallback semantics
// (immutable id always resolves to DEFAULT_PRESET, a missing slot/field
// falls back to DEFAULT_PRESET's own value), kept private since only
// withCopyToSlot needs to read the one boolean preset field.
function readPresetTapClick(doc: ConfigDoc, presetId: PresetId): boolean {
  if (presetId === "default") {
    return DEFAULT_PRESET.tap_click_in_gamescope;
  }
  const slot = doc.presets?.[presetId];
  const value = slot?.tap_click_in_gamescope;
  return typeof value === "boolean" ? value : DEFAULT_PRESET.tap_click_in_gamescope;
}

// Copies the six physics fields plus tap_click_in_gamescope from `from`
// into the `to` slot on a full deep copy. `to` is typed to CustomPresetId
// only -- writing into the immutable id is a compile error, not a runtime
// guard (T-03-05/T-03-06). The target slot's own stored `label` (and
// anything else living in that slot) survives untouched: this builder
// merges into the existing slot rather than replacing it. If the target
// slot doesn't exist yet it is seeded from DEFAULT_PRESET plus its
// positional SLOT_LABELS label first, exactly like withPresetField does.
// Reading through readPresetField/readPresetTapClick means a partial or
// entirely-missing source slot (including the never-persisted "default"
// slot) still yields the daemon's own defaults rather than undefined.
export function withCopyToSlot(doc: ConfigDoc, from: PresetId, to: CustomPresetId): ConfigDoc {
  const next: ConfigDoc = structuredClone(doc);
  const existingTarget = next.presets?.[to];
  const baseTarget: PresetDoc = existingTarget ?? { ...DEFAULT_PRESET, label: SLOT_LABELS[to] };
  const updated: PresetDoc = { ...baseTarget };
  for (const field of PHYSICS_FIELDS) {
    updated[field] = readPresetField(doc, from, field);
  }
  updated.tap_click_in_gamescope = readPresetTapClick(doc, from);
  next.presets = { ...(next.presets ?? {}), [to]: updated };
  return next;
}

// --- Preset-domain option builders (dropdown option lists) ---

export interface PresetOption {
  data: PresetId;
  label: string;
}

export interface CustomPresetOption {
  data: CustomPresetId;
  label: string;
}

// Resolves a single id's display label: the hardcoded "Default" for the
// immutable id (its slot, even if the document happens to carry one, is
// never read -- mirrors readPresetField), and the stored `label` for a
// custom slot, falling back to SLOT_LABELS when the slot or its label is
// missing. Never writes a label -- there is no exported builder in this
// module that assigns `label` from anything the owner typed (D-37: label
// editing is not offered from the QAM).
export function presetLabel(doc: ConfigDoc, id: PresetId): string {
  if (id === "default") {
    return "Default";
  }
  const slot = doc.presets?.[id];
  const label = slot?.label;
  return typeof label === "string" ? label : SLOT_LABELS[id];
}

// Builds the option list from the fixed PRESET_IDS tuple, never from
// Object.keys(doc.presets) -- this is what makes an empty option list
// unreachable even when a hand-edited config.json omits `presets`
// entirely, and what keeps a hand-edited document that dropped a slot
// from silently shrinking the dropdown.
export function presetOptions(doc: ConfigDoc): PresetOption[] {
  return PRESET_IDS.map((id) => ({ data: id, label: presetLabel(doc, id) }));
}

// Same id-tuple-derived discipline as presetOptions, restricted to the
// three custom slots -- the immutable id is never a copy-to-slot target
// (D-36), so it is never offered here either.
export function customSlotOptions(doc: ConfigDoc): CustomPresetOption[] {
  return PRESET_IDS.filter((id): id is CustomPresetId => id !== "default").map((id) => ({
    data: id,
    label: presetLabel(doc, id),
  }));
}

// --- Mode-assignment builders (D-38): desktop/gamescope preset choice ---

// The QAM-facing choice for a mode dropdown: any real preset id, or the
// literal opt-out token "none". This is the wire-adjacent type -- the
// builder below is the single place "none" is translated to JSON null
// before the document leaves the frontend (D-06 via D-38).
export type ModeChoice = PresetId | "none";

export interface ModeOption {
  data: ModeChoice;
  label: string;
}

// Same fixed four presets as presetOptions, in PRESET_IDS order, plus one
// final "None" option -- never derived from doc.mode_presets, so the list
// can never shrink or vary at runtime (mirrors presetOptions/customSlotOptions
// discipline).
export function modeOptions(doc: ConfigDoc): ModeOption[] {
  return [...PRESET_IDS.map((id) => ({ data: id as ModeChoice, label: presetLabel(doc, id) })), { data: "none", label: "None" }];
}

// Sets mode_presets[mode] on a full deep copy; every other top-level key
// and the other mode slot are carried through untouched. Choosing "none"
// writes a real JSON null (not the string "none"), which is what
// validate_structural and AppConfig.load both accept as the opt-out
// (D-06/D-38). If mode_presets is missing entirely it is created with
// both keys, the untouched one defaulting to null -- mirroring
// config.example.json's own shape.
export function withModePreset(doc: ConfigDoc, mode: "desktop" | "gamescope", choice: ModeChoice): ConfigDoc {
  const next: ConfigDoc = structuredClone(doc);
  const existing = next.mode_presets ?? { desktop: null, gamescope: null };
  const value: PresetId | null = choice === "none" ? null : choice;
  next.mode_presets = { ...existing, [mode]: value };
  return next;
}

// Reads mode_presets[mode] back as a ModeChoice -- the stored preset id
// when set, or the string "none" when the stored value is null, absent,
// or mode_presets itself is missing. Always returns a value that is one
// of modeOptions()'s own `data` values, so it can be handed to
// `selectedOption` directly (RESEARCH Pitfall 3).
export function readModePreset(doc: ConfigDoc, mode: "desktop" | "gamescope"): ModeChoice {
  const value = doc.mode_presets?.[mode];
  if (typeof value === "string" && (PRESET_IDS as readonly string[]).includes(value)) {
    return value as PresetId;
  }
  return "none";
}

// --- Shared per-document debounce (D-31) ---

// The injection seam tests drive: any object exposing setTimeout/
// clearTimeout with these signatures. Defaults to globalThis so
// production code needs no wiring.
export interface TimerLike {
  setTimeout(fn: () => void, ms: number): ReturnType<typeof setTimeout>;
  clearTimeout(id: ReturnType<typeof setTimeout>): void;
}

export interface DocDebouncer<T> {
  schedule(doc: T): void;
  flushNow(): void;
  cancel(): void;
  pending(): T | null;
}

// Exactly one timer for the whole document, never one per field (D-31).
// `schedule` resets the single timer and remembers the last document
// passed; when the timer fires it calls `flush` exactly once with that
// last document. `flushNow` is the unmount path (RESEARCH Pitfall 1):
// it cancels the timer and calls `flush` immediately with whatever is
// pending, so closing the QAM mid-drag still delivers the write instead
// of dropping it.
export function createDocDebouncer<T>(
  delayMs: number,
  flush: (doc: T) => void,
  timers: TimerLike = globalThis as unknown as TimerLike,
): DocDebouncer<T> {
  let timerId: ReturnType<typeof setTimeout> | null = null;
  let pendingDoc: T | null = null;

  function schedule(doc: T): void {
    pendingDoc = doc;
    if (timerId !== null) {
      timers.clearTimeout(timerId);
    }
    timerId = timers.setTimeout(() => {
      timerId = null;
      const toFlush = pendingDoc;
      pendingDoc = null;
      if (toFlush !== null) {
        flush(toFlush);
      }
    }, delayMs);
  }

  function flushNow(): void {
    if (timerId !== null) {
      timers.clearTimeout(timerId);
      timerId = null;
    }
    if (pendingDoc !== null) {
      const toFlush = pendingDoc;
      pendingDoc = null;
      flush(toFlush);
    }
  }

  function cancel(): void {
    if (timerId !== null) {
      timers.clearTimeout(timerId);
      timerId = null;
    }
    pendingDoc = null;
  }

  function pending(): T | null {
    return pendingDoc;
  }

  return { schedule, flushNow, cancel, pending };
}

// --- Sequence guard (never repaint over a newer response) ---

export interface SequenceGuard {
  begin(): number;
  isLatest(token: number): boolean;
}

// `begin()` hands out a monotonically increasing token; `isLatest` is
// true only for the highest token issued so far. Used so a get_state
// response that resolves out of order can never overwrite a newer one
// (FRT-01 concurrency edge).
export function createSequenceGuard(): SequenceGuard {
  let latest = 0;

  function begin(): number {
    latest += 1;
    return latest;
  }

  function isLatest(token: number): boolean {
    return token === latest;
  }

  return { begin, isLatest };
}
