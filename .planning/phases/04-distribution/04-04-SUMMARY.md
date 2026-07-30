---
phase: 04-distribution
plan: 04
subsystem: daemon
tags: [evdev, touchpad-selection, config-migration, pytest, tdd]

# Dependency graph
requires:
  - phase: 01-daemon-config-foundation
    provides: DeviceInfo/is_touchpad, scan_devices, find_touchpad, migrate_v1_to_v2, _SLOT_LABELS
provides:
  - "touchpad_preference(name) pure name-ranking function in src/frickpad/evdev.py"
  - "find_touchpad(cfg) reordered to select the best-ranked surviving candidate instead of the scan-order-first match"
  - "migrate_v1_to_v2's custom1 label sourced from _SLOT_LABELS (\"Custom 1\") instead of a one-off \"Migrated\" string"
affects: [04-05]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Pure name-based ranking function (touchpad_preference) kept separate from the hard is_touchpad gate -- ranking never excludes, only reorders"
    - "Positional labels sourced from a single shared table (_SLOT_LABELS) rather than duplicated string literals, so labels cannot drift"

key-files:
  created: []
  modified:
    - src/frickpad/evdev.py
    - src/frickpad/glide.py
    - tests/test_evdev.py
    - tests/test_migration.py
    - tests/test_config_perms.py

key-decisions:
  - "touchpad_preference checks the winning token (\"touchpad\") before any deprioritized token, so a hypothetical name containing both still ranks best"
  - "find_touchpad only replaces its running best candidate on a strictly better rank, preserving first-in-scan-order as the tie-break instead of re-sorting by path string"
  - "custom1's migrated label reads _SLOT_LABELS[\"custom1\"] directly rather than a second hardcoded \"Custom 1\" literal, so the two values can never drift apart"

patterns-established:
  - "Name-heuristic device selection: ioctl-based hard gate (is_touchpad) stays absolute; a separate pure ranking function only orders survivors and is fully unit-testable without touching /dev"

requirements-completed: []

coverage:
  - id: D1
    description: "touchpad_preference ranks touchpad-named devices best, touchscreen/digitizer/stylus-named devices worst, and everything else neutral, case-insensitively, including the real Legion Go 2 device name's irregular spacing"
    verification:
      - kind: unit
        ref: "tests/test_evdev.py#test_touchpad_preference_touchpad_name_gets_best_rank"
        status: pass
      - kind: unit
        ref: "tests/test_evdev.py#test_touchpad_preference_real_legion_go_2_name_gets_best_rank"
        status: pass
      - kind: unit
        ref: "tests/test_evdev.py#test_touchpad_preference_deprioritized_tokens_get_worst_rank"
        status: pass
      - kind: unit
        ref: "tests/test_evdev.py#test_touchpad_preference_case_insensitive"
        status: pass
    human_judgment: false
  - id: D2
    description: "find_touchpad selects the best-ranked surviving candidate, still returns a lone unhelpfully-named candidate, keeps device_filter as an absolute override, and preserves the None contract"
    verification:
      - kind: unit
        ref: "tests/test_evdev.py#test_find_touchpad_prefers_touchpad_name_over_earlier_touchscreen"
        status: pass
      - kind: unit
        ref: "tests/test_evdev.py#test_find_touchpad_returns_lone_touchscreen_rather_than_none"
        status: pass
      - kind: unit
        ref: "tests/test_evdev.py#test_find_touchpad_equal_rank_tie_keeps_first_in_scan_order"
        status: pass
      - kind: unit
        ref: "tests/test_evdev.py#test_find_touchpad_device_filter_overrides_ranking"
        status: pass
      - kind: unit
        ref: "tests/test_evdev.py#test_find_touchpad_device_filter_matching_nothing_returns_none"
        status: pass
      - kind: unit
        ref: "tests/test_evdev.py#test_find_touchpad_returns_none_when_no_candidate_passes_is_touchpad"
        status: pass
    human_judgment: false
  - id: D3
    description: "A migrated v1 config's custom1 slot is labelled Custom 1, sourced from _SLOT_LABELS, matching every other slot's positional label"
    requirement: D-59
    verification:
      - kind: unit
        ref: "tests/test_migration.py#test_device_snapshot_migration_preserves_every_tuned_value"
        status: pass
    human_judgment: false
  - id: D4
    description: "On the real Legion Go 2 device with an empty device_filter, the heuristic actually binds the touchpad rather than a touchscreen-like candidate -- a device-only fact"
    verification: []
    human_judgment: true
    rationale: "Requires the real Legion Go 2 hardware; deferred to device/VERIFY-phase-04.md per plan 04-05, as stated in this plan's own <verification> section"

duration: 15min
completed: 2026-07-30
status: complete
---

# Phase 04 Plan 04: Touchpad selection heuristic and migrated preset label Summary

**`touchpad_preference()` name-ranking in evdev.py reorders `find_touchpad`'s candidates (touchpad-named wins, touchscreen/digitizer/stylus-named loses, `is_touchpad` stays the sole hard gate) and `migrate_v1_to_v2` now labels the migrated slot "Custom 1" instead of the old one-off "Migrated" string.**

## Performance

- **Duration:** 15 min
- **Completed:** 2026-07-30
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Added a pure, testable `touchpad_preference(name)` function to `src/frickpad/evdev.py` with three rank constants (`TOUCHPAD_PREFERENCE_BEST/NEUTRAL/WORST`), case-insensitive substring matching, and the winning token checked before any deprioritized token.
- Rewrote `find_touchpad` in `src/frickpad/glide.py` to track the best-ranked surviving candidate instead of returning the first scan-order match, while leaving the `is_touchpad` hard gate and `device_filter` manual-override narrowing completely unchanged and running first.
- Fixed `migrate_v1_to_v2`'s migrated `custom1` slot to source its label from `_SLOT_LABELS["custom1"]` ("Custom 1") instead of the old one-off "Migrated" string, so a migrated document is shape-identical to a freshly created one (D-59).
- Extended `tests/test_evdev.py` with 13 new unit tests covering the ranking function directly and `find_touchpad`'s reordering, tie-breaking, `device_filter` override, and `None` contract via `monkeypatch`ed `scan_devices`.
- Updated the label assertion in `tests/test_migration.py` and the arbitrary fixture label in `tests/test_config_perms.py` so no repo artifact still implies the old "Migrated" label is produced.

## Task Commits

Each task followed RED -> GREEN (TDD):

1. **Task 1: Rank touchpad candidates by name instead of taking the first match**
   - `926c08b` test(04-04): add failing tests for touchpad_preference ranking and find_touchpad reordering
   - `974a7d8` feat(04-04): rank touchpad candidates by name instead of taking first match
2. **Task 2: A migrated preset is labelled like every other slot**
   - `38ddc79` test(04-04): expect migrated custom1 label to match positional label
   - `fef6574` feat(04-04): migrated custom1 preset labelled like every other slot

_No refactor commits were needed -- both GREEN implementations were minimal and required no follow-up cleanup._

## Files Created/Modified

- `src/frickpad/evdev.py` - added `touchpad_preference(name)`, three rank constants, and the short deprioritized-token list
- `src/frickpad/glide.py` - `find_touchpad` now ranks survivors instead of taking the first match; `migrate_v1_to_v2`'s `custom1` label now reads `_SLOT_LABELS["custom1"]`
- `tests/test_evdev.py` - 13 new tests for `touchpad_preference` and the reordered `find_touchpad`
- `tests/test_migration.py` - updated migrated-label assertion to `"Custom 1"`, sourced from `_SLOT_LABELS`
- `tests/test_config_perms.py` - updated the arbitrary fixture label from `"Migrated"` to `"Custom 1"` to match

## Decisions Made

- Kept the deprioritized-name token list short (`touchscreen`, `digitizer`, `stylus`) per D-53's scoping -- a broader list risks demoting a legitimately-named touchpad on untested hardware.
- `find_touchpad` replaces its best candidate only on a strictly better rank so ties keep the first-in-scan-order winner, avoiding a silent selection change on unchanged hardware (scan order is lexicographic path order, not name order).
- Sourced the migrated label from the existing `_SLOT_LABELS` table rather than writing a second `"Custom 1"` literal, so the two values structurally cannot drift.

## Deviations from Plan

None - plan executed exactly as written. Both tasks' `<behavior>` and `<acceptance_criteria>` lists were implemented and verified as specified; no Rule 1-4 fixes were needed.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `src/frickpad/evdev.py` and `src/frickpad/glide.py` are ready for plan 04-05, which performs the one-time on-device edit correcting the live Legion Go 2's already-migrated `config.json` label (this plan is repo-side only and does not touch that file).
- Whether the heuristic actually binds the Legion Go 2's touchpad on real hardware with an empty `device_filter` remains a device-only fact, deferred to `device/VERIFY-phase-04.md` per this plan's own `<verification>` section.
- Full test suite (241 tests) passes; no blockers for subsequent plans in this phase.

---
*Phase: 04-distribution*
*Completed: 2026-07-30*

## Self-Check: PASSED

- FOUND: src/frickpad/evdev.py
- FOUND: src/frickpad/glide.py
- FOUND: tests/test_evdev.py
- FOUND: tests/test_migration.py
- FOUND: tests/test_config_perms.py
- FOUND: 926c08b (test: failing tests for touchpad_preference/find_touchpad)
- FOUND: 974a7d8 (feat: rank touchpad candidates by name)
- FOUND: 38ddc79 (test: expect migrated custom1 label to match positional label)
- FOUND: fef6574 (feat: migrated custom1 preset labelled like every other slot)
