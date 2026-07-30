---
phase: 01-daemon-config-foundation
plan: 02
subsystem: daemon
tags: [python, stdlib, dataclasses, config-schema, validation]

# Dependency graph
requires: ["01-01 (AppConfig/Preset/ConfigHolder shape, AppConfig.load/preset interface)"]
provides:
  - "DEFAULT_PRESET and PRESET_IDS module constants -- structural immutability of the built-in `default` preset"
  - "BOUNDS constant + strict/lenient validation split inside AppConfig.load"
  - "AppConfig.load_or_default -- non-raising startup load, crash-restart-loop safe"
  - "config.example.json rewritten to the v2 preset schema"
affects: ["01-03 (v1->v2 migration builds custom slots the same way this plan's load() does)", "01-04 (ModeWatcher writes active_preset values that must stay inside PRESET_IDS)", "Phase 2 (save_config RPC writes must satisfy this plan's strict validation or the daemon rejects the write)"]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "dataclasses.replace(DEFAULT_PRESET, ...) for slot materialisation -- an omitted field free-rides on the built-in baseline's value instead of a bare Preset() default"
    - "Two explicitly separated validation severities inside one loader: strict raise-and-reject vs. lenient log-and-continue, never merged into one behaviour"
    - "dataclasses.fields() diff (already used by the v1 loader) reused for the top-level unknown-key report, and mirrored per-field for preset-level unknown keys"

key-files:
  created: []
  modified:
    - src/ggglide/glide.py
    - config.example.json
    - tests/test_config.py
    - tests/test_reload.py

key-decisions:
  - "AppConfig.preset('default') resolves to the DEFAULT_PRESET constant unconditionally -- the on-disk presets.default value is never even read, making immutability structural rather than a runtime check with its own error UX (per RESEARCH.md 'Don't Hand-Roll')"
  - "AppConfig.load_or_default is a new classmethod called only by main() at first startup; install_sighup_reload keeps calling plain load() so a bad reload still preserves the previous in-memory config -- deliberately two different fallback behaviours for two different gaps in D-08 (reload has a prior config to keep, startup does not)"
  - "Out-of-range physics values are rejected with ValueError naming the field and value, never clamped -- clamping would silently turn the operator's number into a different one, which is exactly the transparency prohibition (T-01-08) this plan's threat register calls out"
  - "A presets.default key is deliberately treated differently from other unknown preset ids: it is dropped and logged (matching the 'ignore, don't error' spirit of D-09) rather than raising, while a genuinely unknown slot id (e.g. presets.custom4) raises per D-08's explicit 'unknown preset id' strict case"

patterns-established:
  - "Any future field added to Preset/AppConfig that needs a bound must be added to BOUNDS -- _check_bounds() is a no-op for fields absent from the table, so a forgotten entry fails silently rather than loudly; flagged here for whoever adds the next field"

requirements-completed: [DMN-03]

coverage:
  - id: D11
    description: "AppConfig.preset('default') returns the module constant regardless of what the config file's presets.default holds"
    requirement: DMN-03
    verification:
      - kind: unit
        ref: "tests/test_config.py#test_default_preset_is_immutable_module_constant"
        status: pass
    human_judgment: false
  - id: D12
    description: "config.example.json is a v2 document whose custom1 preset values are field-for-field identical to DEFAULT_PRESET, and presets.default is absent from the shipped file"
    requirement: DMN-03
    verification:
      - kind: unit
        ref: "tests/test_config.py#test_config_example_json_matches_default_preset_field_by_field"
        status: pass
      - kind: unit
        ref: "tests/test_config.py#test_config_example_json_is_v2_with_no_default_key"
        status: pass
      - kind: other
        ref: "python3 -m json.tool config.example.json (plan acceptance criterion)"
        status: pass
    human_judgment: false
  - id: D13
    description: "An unknown active_preset or mode_presets value, an unknown preset slot id, or an out-of-range bounded field rejects the whole load with ValueError naming the offender -- never a partial apply, never a clamp"
    requirement: DMN-03
    verification:
      - kind: unit
        ref: "tests/test_config.py#test_unknown_active_preset_raises_valueerror"
        status: pass
      - kind: unit
        ref: "tests/test_config.py#test_unknown_mode_presets_value_raises_valueerror"
        status: pass
      - kind: unit
        ref: "tests/test_config.py#test_out_of_range_friction_raises_valueerror"
        status: pass
      - kind: unit
        ref: "tests/test_config.py#test_out_of_range_curve_raises_valueerror"
        status: pass
      - kind: unit
        ref: "tests/test_config.py#test_out_of_range_speed_scale_raises_valueerror"
        status: pass
    human_judgment: false
  - id: D14
    description: "An unrecognised top-level or preset-level key is dropped and logged rather than failing the load; a recognised-but-absent key is filled from the default"
    requirement: DMN-03
    verification:
      - kind: unit
        ref: "tests/test_config.py#test_stray_top_level_key_ignored_and_logged"
        status: pass
      - kind: unit
        ref: "tests/test_config.py#test_stray_preset_key_ignored_and_logged"
        status: pass
      - kind: unit
        ref: "tests/test_config.py#test_preset_missing_stop_speed_defaults_from_default_preset"
        status: pass
    human_judgment: false
  - id: D15
    description: "A JSON list (or other non-object) top level raises ValueError, not an unhandled TypeError/AttributeError"
    requirement: DMN-03
    verification:
      - kind: unit
        ref: "tests/test_config.py#test_toplevel_json_list_raises_valueerror_not_typeerror"
        status: pass
    human_judgment: false
  - id: D16
    description: "AppConfig.load_or_default returns the built-in baseline and logs an error instead of raising when the on-disk config is invalid; main() uses it for the initial load while install_sighup_reload keeps using plain load()"
    requirement: DMN-03
    verification:
      - kind: unit
        ref: "tests/test_config.py#test_load_or_default_returns_baseline_and_logs_on_invalid_file"
        status: pass
      - kind: unit
        ref: "tests/test_config.py#test_main_uses_load_or_default_at_startup"
        status: pass
      - kind: unit
        ref: "tests/test_config.py#test_install_sighup_reload_still_uses_plain_load"
        status: pass
    human_judgment: false

duration: 4min
completed: 2026-07-30
status: complete
---

# Phase 1 Plan 2: Immutable default preset + all-or-nothing config validation Summary

**`DEFAULT_PRESET`/`PRESET_IDS`/`BOUNDS` module constants give the config v2 schema its preset semantics: an immutable built-in `default` the loader never reads from disk, three always-present labelled custom slots, and a validation layer that rejects a corrupt or out-of-range config whole while quietly tolerating an incomplete or over-specified one — with a non-raising startup path so a bad file can't crash-restart-loop the systemd service.**

## Performance

- **Duration:** 4 min
- **Started:** 2026-07-30T13:42:22+02:00
- **Completed:** 2026-07-30T13:46:22+02:00
- **Tasks:** 2
- **Files modified:** 4 (config.example.json, src/ggglide/glide.py, tests/test_config.py, tests/test_reload.py)

## Accomplishments

- `PRESET_IDS = ("default", "custom1", "custom2", "custom3")` and `DEFAULT_PRESET` (the shipped D-04 baseline, `curve=1.0`) added as module constants in `glide.py`; `AppConfig.preset("default")` resolves to the constant unconditionally, so an on-disk `presets.default` entry has zero effect and needs no error UX
- `AppConfig.load` drops a stray `presets.default` key with one `log.info` line before building the custom slots; every custom slot is always materialised via `dataclasses.replace(DEFAULT_PRESET, ...)`, so an omitted field free-rides on the baseline's physics rather than a bare `Preset()` default, and an omitted slot gets its positional label (`Custom 1`/`2`/`3`)
- `config.example.json` rewritten to the v2 shape: `version: 2`, `active_preset: "custom1"`, `mode_presets` both `null` (auto-switching off by default), all three custom slots carrying the default preset's physics — `presets.default` deliberately absent
- `BOUNDS` constant added covering all nine range-checked fields; `AppConfig.load` now separates two failure severities per D-08/D-09 rather than merging them: strict `ValueError` for corrupt/non-object JSON, an unknown `active_preset`/`mode_presets` id, an unknown preset slot id, or any bounded field out of range (message names the offending key and value, never clamps); lenient log-and-continue for an unrecognised key (top-level or preset-level) and a recognised-but-absent key
- `AppConfig.load_or_default` classmethod added: on any load failure it logs at error level and returns an `AppConfig` on the built-in baseline instead of raising; `main()` now calls this for the initial load, while `install_sighup_reload` deliberately keeps calling plain `load()` so a bad reload still preserves the previous in-memory config
- `tests/test_config.py` widened from 3 to 25 tests covering both tasks' full behaviour lists, including the field-by-field drift guard between `config.example.json` and `DEFAULT_PRESET`

## Task Commits

Each task followed the RED/GREEN TDD cycle with separate commits:

1. **Task 1: Hardcode the immutable `default` preset and rewrite the shipped example to v2**
   - `c4328f1` (test) — failing tests for `DEFAULT_PRESET`/`PRESET_IDS` import, immutability, positional labels, example drift guard
   - `bbe1a3e` (feat) — the constants, `preset()`/`load()` changes, `config.example.json` v2 rewrite
2. **Task 2: All-or-nothing validation with the two failure severities separated**
   - `c958b22` (test) — failing tests for `BOUNDS` import, strict-raise cases, lenient-log cases, `load_or_default`
   - `65eeb44` (feat) — `BOUNDS`, the strict/lenient split inside `load()`, `load_or_default`, `main()` wiring; also fixed two Plan-01 `tests/test_reload.py` friction fixtures that fell outside the new bound (see Deviations)

## Files Created/Modified

- `src/ggglide/glide.py` — `PRESET_IDS`, `DEFAULT_PRESET`, `_SLOT_LABELS`, `BOUNDS`, `_check_bounds`, `_PRESET_FIELD_NAMES` module-level additions; `AppConfig.preset` special-cases `"default"`; `AppConfig.load` rewritten with the strict/lenient validation split; `AppConfig.load_or_default` added; `main()` switched to `load_or_default`
- `config.example.json` — rewritten from the flat v1 shape to the v2 preset schema
- `tests/test_config.py` — 3 → 25 tests; new fixtures cover Task 1 and Task 2's full behaviour lists
- `tests/test_reload.py` — friction fixtures `50.0`/`20.0` lowered to `9.0` to fit the new `[0.5, 10.0]` bound (see Deviations)

## Decisions Made

- `AppConfig.preset("default")` never indexes `self.presets` — the reserved id resolves to `DEFAULT_PRESET` directly, so immutability is structural (no on-disk value is ever read, no violation to detect)
- `load_or_default` is scoped narrowly to `main()`'s initial load; `install_sighup_reload` keeps calling plain `load()` on purpose, so the reload path's D-08 "keep previous config" contract is untouched by the new startup fallback
- A `presets.default` key is handled as a distinct case from other unknown slot ids: dropped + logged (not an error), while `presets.custom4` or similar is a strict `ValueError` — the plan's action text draws this line explicitly and the implementation preserves it
- Out-of-range values are always rejected with a message naming the field and value; never clamped, matching the plan's explicit transparency prohibition (T-01-08)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `tests/test_reload.py` friction fixtures fell outside the new BOUNDS**
- **Found during:** Task 2's full-suite verification (`python3 -m pytest -q`)
- **Issue:** Plan 01's `tests/test_reload.py` used `friction=50.0` and `friction=20.0` as fixture values to produce visibly different glide lengths / in-flight-survives-reload proofs. Task 2's newly-enforced `BOUNDS["friction"] = (0.5, 10.0)` made `AppConfig.load` reject both files with `ValueError`, breaking two Plan-01 tests that have nothing to do with bounds validation itself.
- **Fix:** Lowered both fixture values to `9.0` (still comfortably higher than the `1.0`/`3.0` control values those tests compare against), preserving each test's original intent and assertions unchanged.
- **Files modified:** `tests/test_reload.py`
- **Commit:** `65eeb44` (bundled with the Task 2 feat commit, since it was required for the task's own `python3 -m pytest -q` verification step to pass)

## Issues Encountered

None beyond the fixture fix above.

## Next Phase Readiness

- `DEFAULT_PRESET`/`PRESET_IDS`/`BOUNDS` and the strict/lenient validation split are the exact surface Plan 03's `migrate_v1_to_v2` will write into — the migrated `custom1`/`custom2`/`custom3` slots must pass this plan's validation the same way a hand-written v2 file does.
- `AppConfig.load_or_default`'s startup-fallback behavior (logging + built-in baseline instead of raising) is the resolution CONTEXT.md/D-08 left open for first-boot; Plan 03's migration path still runs through plain `load()`/the normal v2 flow after the migration write, per the phase's Runtime State Inventory.
- `config.example.json` and `device/config.legion-go-2.json` diverge in shape as expected: the example is now v2, the device reference snapshot remains the pre-migration v1 shape Plan 03 will transform on the real device.
- On-device PID-stability and touchpad-grab confirmation across SIGHUP (Plan 01's D4) and any manual verification of the new bounds/validation on the real device remain Plan 04's on-device VERIFY checklist scope, not something this plan's pytest-only environment covers.

---
*Phase: 01-daemon-config-foundation*
*Completed: 2026-07-30*

## Self-Check: PASSED

All modified/created files found on disk; all task commit hashes (`c4328f1`, `bbe1a3e`, `c958b22`, `65eeb44`) found in git history.
