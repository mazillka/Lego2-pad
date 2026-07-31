---
phase: 01-daemon-config-foundation
plan: 03
subsystem: daemon
tags: [python, stdlib, json, migration, config-schema, atomic-write]

# Dependency graph
requires:
  - phase: 01-01
    provides: "Preset/AppConfig frozen dataclasses, AppConfig.load's v2 path"
  - phase: 01-02
    provides: "DEFAULT_PRESET, PRESET_IDS, BOUNDS, strict/lenient validation split, AppConfig.load_or_default"
provides:
  - "migrate_v1_to_v2(data, path) -- backup-first, atomic v1->v2 config upgrade"
  - "version detection wired into AppConfig.load (version-absent/1 -> migrate, 2 -> normal path, other -> strict ValueError)"
  - "device/config.legion-go-2.json annotated and preserved as the migration suite's realistic v1 fixture"
affects: ["01-04 (device VERIFY checklist confirms the real device migration + .v1.bak on real hardware)", "Phase 2 (save_config RPC writes land on the same v2 schema this migration produces)"]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Backup-before-write ordering: the pre-migration bytes are durably replaced into place before the upgraded document is ever written, so an interrupted migration can never lose the input"
    - "Same-directory tempfile.mkstemp + os.replace for every on-disk write this migration performs, both the backup and the v2 document -- the atomicity guarantee requires same-filesystem placement"
    - "Raw-byte backup: migrate_v1_to_v2 re-opens the original file to read its raw bytes for the backup, rather than re-serialising the already-parsed dict, so the backup is byte-identical to what was actually on disk"

key-files:
  created:
    - tests/test_migration.py
  modified:
    - src/ggglide/glide.py
    - device/config.legion-go-2.json
    - setup.md
    - tests/test_config.py

key-decisions:
  - "sibling-bak (user-resolved checkpoint): the backup lives at config.json.v1.bak beside the config, overwritten only by a subsequent migration -- recommended by D-03 and confirmed by the orchestrator before Task 1 was written"
  - "A version-less config document is now unconditionally treated as v1 and migrated, even if its shape otherwise looks like v2 (e.g. has a presets key) -- per the plan's explicit behavior list; this required updating tests/test_config.py::test_partial_override to declare version:2 explicitly, since it predates this contract"
  - "The backup is built from the raw bytes re-read from disk, not from re-serialising the parsed dict -- guarantees byte-for-byte fidelity to what the owner actually had, matching the must_haves truth's exact wording"
  - "device/config.legion-go-2.json stays v1-shaped with a _comment provenance note rather than being hand-upgraded to v2 -- it is the migration test suite's only realistic v1 fixture, and upgrading it would destroy that value"

patterns-established:
  - "Any future schema-version bump follows the same shape: detect by version field, route through a dedicated migrate_vN_to_vN+1 function called from inside AppConfig.load, backup-first and atomic, never a separate script"

requirements-completed: [DMN-05]

coverage:
  - id: D17
    description: "An existing flat v1 config.json loads without error, is upgraded to v2 on disk, and every previously tuned value (flick_threshold, friction, speed_scale, stop_speed, max_speed, tick, device_filter, grab_in_gamescope) survives into custom1/globals"
    requirement: DMN-05
    verification:
      - kind: unit
        ref: "tests/test_migration.py::test_device_snapshot_migration_preserves_every_tuned_value"
        status: pass
      - kind: other
        ref: "python3 -c AppConfig.load on a copy of device/config.legion-go-2.json (plan verify block, inline check 1)"
        status: pass
    human_judgment: false
  - id: D18
    description: "Migrated custom1 carries curve=1.0 and label 'Migrated'; active_preset points at custom1"
    requirement: DMN-05
    verification:
      - kind: unit
        ref: "tests/test_migration.py::test_device_snapshot_migration_preserves_every_tuned_value"
        status: pass
    human_judgment: false
  - id: D19
    description: "config.json.v1.bak holds the exact pre-migration bytes, written before config.json is replaced, via a same-directory temp file + os.replace"
    requirement: DMN-05
    verification:
      - kind: unit
        ref: "tests/test_migration.py::test_backup_holds_exact_pre_migration_document"
        status: pass
      - kind: other
        ref: "python3 -c inspect.getsource(migrate_v1_to_v2) asserts os.replace + mkstemp/NamedTemporaryFile present (plan acceptance criterion)"
        status: pass
    human_judgment: false
  - id: D20
    description: "Loading an already-v2 config is a byte-identical no-op and writes no backup; a corrupt v1 input aborts before any write"
    requirement: DMN-05
    verification:
      - kind: unit
        ref: "tests/test_migration.py::test_already_v2_file_untouched_no_backup"
        status: pass
      - kind: unit
        ref: "tests/test_migration.py::test_corrupt_v1_json_raises_before_any_write"
        status: pass
    human_judgment: false
  - id: D21
    description: "custom2/custom3 are built from DEFAULT_PRESET with their conventional labels; a v1 file with an unrecognised key migrates successfully with the key reported and dropped; a version present but neither 1 nor 2 is a strict ValueError naming the version"
    requirement: DMN-05
    verification:
      - kind: unit
        ref: "tests/test_migration.py::test_custom2_and_custom3_are_built_from_default_preset"
        status: pass
      - kind: unit
        ref: "tests/test_migration.py::test_v1_unknown_key_migrates_and_is_reported_and_dropped"
        status: pass
      - kind: unit
        ref: "tests/test_migration.py::test_version_three_raises_valueerror_naming_version"
        status: pass
    human_judgment: false
  - id: D22
    description: "Running migration twice against the same starting file produces the same v2 document both times, and the second run neither rewrites config.json nor overwrites the backup with v2 content (backstop truth)"
    requirement: DMN-05
    verification:
      - kind: unit
        ref: "tests/test_migration.py::test_running_migration_twice_produces_same_v2_document_and_stable_backup"
        status: pass
    human_judgment: false
  - id: D23
    description: "On-device confirmation that a real flat config.json migrates and the .v1.bak lands correctly on the actual hardware"
    verification: []
    human_judgment: true
    rationale: "Device-dependent per CLAUDE.md's testability constraint (physics/config logic is pytest-verified on the Mac; device-dependent behavior is verified manually). Explicitly deferred to Plan 04's device/VERIFY-phase-01.md check 6, per this plan's Reversibility note."

duration: 8min
completed: 2026-07-30
status: complete
---

# Phase 1 Plan 3: Backup-first atomic v1 to v2 config migration Summary

**`migrate_v1_to_v2()` upgrades the device's flat config on load — backup written first via a same-directory `tempfile.mkstemp` + `os.replace`, tuned physics land in `custom1` labelled "Migrated" with `curve=1.0`, and the real `device/config.legion-go-2.json` snapshot survives the upgrade byte-identically in a regression test.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-07-30T11:47:00Z
- **Completed:** 2026-07-30T11:55:23Z
- **Tasks:** 2 (plus one pre-resolved checkpoint)
- **Files modified:** 5 (2 created/new test file counted, 4 modified)

## Accomplishments

- `migrate_v1_to_v2(data, path)` added to `glide.py`: reads the raw bytes of the pre-migration file and durably replaces them into `path + ".v1.bak"` via a same-directory temp file before anything else is touched, then builds the v2 document (`custom1` from the v1 physics fields plus `curve=1.0`/label "Migrated"; `custom2`/`custom3` seeded from `DEFAULT_PRESET`; `mode_presets` both-null) and writes it to `path` the same atomic way
- `AppConfig.load` now detects a version-absent or version-1 document as v1 and routes it through `migrate_v1_to_v2` before continuing down the existing v2 validation path with the returned dict; a `version` present but neither 1 nor 2 raises `ValueError` naming it
- Unrecognised v1 keys are logged with one `log.info` line and dropped from the written v2 document, matching D-09's lenient spirit applied to migration
- `tests/test_migration.py` (13 tests): version detection across absent/1/2/unknown, the real device snapshot regression test (every one of the eight tuned values preserved), backup fidelity, already-v2 no-op, unknown-key leniency, corrupt-input abort, `AppConfig.load(None)` untouched, atomic-write structural check, and the backstop double-run idempotency test
- `device/config.legion-go-2.json` annotated with a `_comment` provenance note (stays v1-shaped deliberately -- it is the suite's only realistic v1 fixture); `setup.md`'s reference to the file clarified to point a fresh install at `config.example.json`

## Task Commits

The checkpoint at the top of the plan was pre-resolved by the orchestrator (decision: `sibling-bak`) before this agent started -- no checkpoint stop was needed.

Task 1 followed the RED/GREEN TDD cycle:

1. **Task 1: Migrate flat v1 to v2 in place, backup first and atomically**
   - `e3df5f4` (test) — 13 failing tests covering the full behaviour list
   - `9b6e585` (feat) — `migrate_v1_to_v2`, `AppConfig.load` version-detection wiring, plus the `test_partial_override` fixture fix required by the new version-absent-means-v1 contract
2. **Task 2: Annotate the device config snapshot so its v1 shape is not mistaken for the schema**
   - `c9bd3db` (docs) — `_comment` provenance note on the snapshot, `setup.md` reference clarified

## Files Created/Modified

- `src/ggglide/glide.py` — `migrate_v1_to_v2()`, `_V1_PRESET_FIELDS`/`_V1_GLOBAL_FIELDS` module constants, version-detection block inside `AppConfig.load`, `import tempfile`
- `tests/test_migration.py` (new) — 13 tests: version detection, device snapshot regression, custom2/custom3 defaulting, reload-after-migration equality, backup fidelity, already-v2 no-op, unknown-key leniency, corrupt-input abort, `load(None)` untouched, atomic-write structural check, double-run idempotency backstop
- `device/config.legion-go-2.json` — top-level `_comment` added, physics values unchanged, still no `version` key
- `setup.md` — the line referencing the device snapshot expanded to note it is a pre-migration archival snapshot and point a fresh install at `config.example.json`
- `tests/test_config.py` — `test_partial_override`'s fixture gains `"version": 2` (see Deviations)

## Decisions Made

- **Checkpoint resolution (sibling-bak):** the backup is written to `config.json.v1.bak` beside the config, overwritten by a subsequent migration rather than timestamped. This was the orchestrator-relayed user decision going into this plan; Task 1 was written for it and implemented exactly as specified.
- The backup is built from raw bytes re-read from `path`, not from re-serialising the already-parsed `data` argument — this is the only way to guarantee the backup is byte-identical to what the owner actually had on disk, matching the must_haves truth's literal wording ("the exact pre-migration bytes").
- `custom2`/`custom3` copy `DEFAULT_PRESET`'s full physics (including `curve=1.0`), not just the six v1-mappable fields, since `curve` has no v1 equivalent and the empty slots should be usable as-is until a later phase writes into them.
- A version-less document is now unconditionally routed through migration, even one that happens to already look v2-shaped (e.g. has a `presets` key) — this is the plan's explicit behavior contract, not a judgment call, and it is what surfaced the `test_partial_override` fixture gap documented below.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `tests/test_config.py::test_partial_override` broke under the new version-absent-means-v1 contract**
- **Found during:** Task 1's full-suite verification (`python3 -m pytest -q`)
- **Issue:** Plan 02's `test_partial_override` wrote a v2-shaped document (`{"device_filter": ..., "presets": {"custom1": {"friction": 5.5}}}`) with no `version` key, relying on `AppConfig.load`'s old implicit default of `version=2` when absent. This plan's DMN-05 behavior list requires a version-absent document to be treated as v1 and migrated instead — the fixture's `friction: 5.5` never reaches `custom1` because migration builds `custom1` from v1-shaped fields (which this fixture doesn't have), so it fell back to `DEFAULT_PRESET.friction` (3.0).
- **Fix:** Added `"version": 2` to the fixture's JSON payload, which is the correct, expected way to express "this is a v2 document" under the new contract. Test intent (partial-override behavior on the v2 path) is otherwise unchanged.
- **Files modified:** `tests/test_config.py`
- **Verification:** `python3 -m pytest -q` — full suite green afterward.
- **Committed in:** `9b6e585` (bundled with the Task 1 feat commit, since it was required for that task's own full-suite verification step to pass — same pattern as Plan 02's fixture fix to Plan 01's `test_reload.py`).

---

**Total deviations:** 1 auto-fixed (Rule 1 — bug/blocking interaction between this plan's new version-detection contract and a pre-existing Plan 02 test fixture).
**Impact on plan:** Necessary for correctness of the new contract; no scope creep — the fixture now expresses its intent (a v2 document) explicitly instead of relying on the pre-migration implicit default.

## Issues Encountered

None beyond the fixture fix above.

## User Setup Required

None — no external service configuration required. The migration runs automatically inside the daemon on first load after this code reaches the device; the on-device confirmation of the real `.v1.bak` landing correctly is deferred to Plan 04's `device/VERIFY-phase-01.md` (this plan's Reversibility note documents that explicitly — the owner's real file is only rewritten when the daemon next starts on the device, not during this plan's execution).

## Next Phase Readiness

- `migrate_v1_to_v2` and the version-detection wiring in `AppConfig.load` are complete and fully tested on the Mac; Plan 04 (`ModeWatcher`, `TouchTracker.is_touching`, on-device VERIFY checklist) can build on top without rework.
- Plan 04's `device/VERIFY-phase-01.md` must include a check that deploying this code to the device and restarting `ggglide.service` produces a `config.json.v1.bak` beside the real `/home/deck/ggglide/config.json`, and that the daemon comes back up with the owner's exact prior tuning in effect (D23 in the coverage table above — flagged as requiring human judgment on real hardware).
- `device/config.legion-go-2.json` remains the only realistic v1 fixture in the repo; any future test needing a v1-shaped input should reuse it rather than hand-rolling a synthetic one, to keep the regression coverage meaningful.
- No further schema version bumps are anticipated in this milestone, but the `migrate_v1_to_v2` shape (detect by version field, dedicated migrate function called from inside `AppConfig.load`, backup-first + atomic) is the established pattern if one is ever needed.

---
*Phase: 01-daemon-config-foundation*
*Completed: 2026-07-30*

## Self-Check: PASSED

All created/modified files found on disk; all task/summary commit hashes (`e3df5f4`, `9b6e585`, `c9bd3db`, `efd7bbf`) found in git history.
