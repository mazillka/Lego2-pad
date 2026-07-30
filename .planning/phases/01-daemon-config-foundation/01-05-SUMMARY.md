---
phase: 01-daemon-config-foundation
plan: 05
subsystem: infra
tags: [python, stdlib, filesystem-perms, atomic-write, pytest, gap-closure]
gap_ids: [G-01-5]

# Dependency graph
requires:
  - phase: 01-daemon-config-foundation
    provides: "01-03's backup-first v1->v2 migration (migrate_v1_to_v2's nested _atomic_write); 02-03's plugin atomic_write_json with existing-target perms preservation (WR-04)"
provides:
  - "Module-level _apply_target_perms(tmp, target) in src/ggglide/glide.py, wired into migrate_v1_to_v2's nested _atomic_write before os.replace"
  - "Module-level _apply_target_perms(tmp, target) in plugin/main.py, wired into atomic_write_json before os.replace, closing the target-absent ownership hole"
  - "tests/test_config_perms.py: unit + end-to-end coverage for both implementations, plus a parity test guarding against drift"
affects: [device/VERIFY-phase-01.md, 01-06-if-any, milestone-close]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "_apply_target_perms(tmp, target): stat target, apply its mode+uid/gid if present else 0644 + parent-dir uid/gid, chown wrapped in try/except OSError (best-effort, never fatal)"
    - "Perms applied to the TEMP file before os.replace, never to the target after -- the file is never observable through its final path with wrong owner/mode"

key-files:
  created:
    - tests/test_config_perms.py
  modified:
    - src/ggglide/glide.py
    - plugin/main.py

key-decisions:
  - "Followed strict TDD RED->GREEN per task: stashed each implementation to confirm tests failed for the right reason (AttributeError / 0-chown-calls) before restoring and confirming green"
  - "Duplication between ggglide.glide._apply_target_perms and main._apply_target_perms is deliberate (D-15) -- the daemon and plugin ship to separate, non-importable trees -- guarded by a parametrized parity test rather than eliminated"
  - "Parity test asserts observable behavior (resulting mode, os.chown call args) not source text, per plan instruction, so harmless docstring/comment differences never cause false failures"

requirements-completed: [DMN-01, DMN-05]

coverage:
  - id: D1
    description: "migrate_v1_to_v2's atomic write preserves an existing config.json's mode/uid/gid and creates config.json.v1.bak at 0644 owned by the containing directory, not root:root 0600"
    requirement: "DMN-05"
    verification:
      - kind: unit
        ref: "tests/test_config_perms.py#test_apply_target_perms_* (6 tests)"
        status: pass
      - kind: integration
        ref: "tests/test_config_perms.py#test_migration_preserves_preexisting_0644_config_mode, test_migration_preserves_preexisting_0664_config_mode_not_assumed_0644, test_migration_backup_file_lands_at_0644_not_mkstemps_0600, test_migration_output_still_valid_json_and_loadable_after_perms_change"
        status: pass
    human_judgment: false
  - id: D2
    description: "plugin's atomic_write_json target-absent branch now derives ownership from the parent directory instead of leaving mkstemp's root ownership in place; existing-target preservation (WR-04) unchanged"
    requirement: "DMN-01"
    verification:
      - kind: unit
        ref: "tests/test_config_perms.py#test_plugin_atomic_write_json_* (5 tests)"
        status: pass
      - kind: integration
        ref: "tests/test_plugin_backend.py#test_atomic_write_json_* (4 pre-existing tests, unmodified, still pass)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Parity guard proves the two duplicated _apply_target_perms implementations produce identical observable outcomes across 4 scenarios"
    verification:
      - kind: unit
        ref: "tests/test_config_perms.py#test_parity_* (6 parametrized tests x 2 impls = 12 cases)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Device confirmation that the deck-writable config.json/config.json.v1.bak survive a real root-context migration and plugin save with correct ownership -- cannot be proven on the Mac"
    verification: []
    human_judgment: true
    rationale: "Requires the real Legion Go 2 device (deck@192.168.50.76) with an actual root-context daemon/plugin write. Deferred per plan's <human-check> in 01-05-PLAN.md's <verification> section -- part of device/VERIFY-phase-01.md's remaining checklist."

duration: 18min
completed: 2026-07-30
status: complete
---

# Phase 01 Plan 05: Perms-Preserving Atomic Config Writes Summary

**Both root-context config write paths (daemon migration, plugin save_config) now preserve an existing file's mode/ownership and derive a new file's ownership from its parent directory, closing gap G-01-5 with a stdlib-only, unprivileged-testable helper duplicated deliberately across the two non-importable trees.**

## Performance

- **Duration:** 18 min
- **Tasks:** 3
- **Files modified:** 3 (src/ggglide/glide.py, plugin/main.py, tests/test_config_perms.py)

## Accomplishments

- Added `_apply_target_perms(tmp, target)` to `src/ggglide/glide.py`, wired into `migrate_v1_to_v2`'s nested `_atomic_write` (applied to the temp file before `os.replace`, for both the `.v1.bak` backup write and the v2 document write)
- Added the mirrored `_apply_target_perms(tmp, target)` to `plugin/main.py`, refactoring `atomic_write_json` to route through it and closing the target-absent ownership hole (previously left the file owned by root, the writing process's identity under Decky's `root` flag)
- Wrote `tests/test_config_perms.py` (28 tests) covering both implementations' unit behaviors (target exists at 0644/0600, target absent, chown-denied), an end-to-end v1->v2 migration in a tmp dir, and a parametrized parity table proving the two duplicated implementations behave identically
- Full pytest suite: 208 passing (180 pre-existing + 28 new), `pnpm -C plugin run typecheck` and `pnpm -C plugin run build` both green and unaffected

## Task Commits

Each task followed strict RED -> GREEN, committed atomically:

1. **Task 1: Perms-preserving atomic write in the daemon migration path**
   - `8b6a980` test(01-05): add failing test for perms-preserving atomic write (RED — confirmed via temporary `git stash` of the implementation: 10 failed)
   - `028c6f6` feat(01-05): preserve config.json ownership/mode across migration atomic write (GREEN)
2. **Task 2: Close the target-absent hole in the plugin's save_config write**
   - `94ad1e9` test(01-05): add failing test for plugin save_config target-absent perms (RED — confirmed: target-absent chown-derivation test failed with 0 chown calls recorded)
   - `61ab350` feat(01-05): derive ownership from parent dir for plugin's target-absent config write (GREEN)
3. **Task 3: Drift guard and full-suite gate**
   - `d625d57` test(01-05): add parity guard between daemon and plugin perms helpers

**Plan metadata:** (this commit, following this summary)

## Files Created/Modified

- `src/ggglide/glide.py` - Added module-level `_apply_target_perms`; wired into `migrate_v1_to_v2`'s nested `_atomic_write`
- `plugin/main.py` - Added mirrored module-level `_apply_target_perms`; refactored `atomic_write_json` to route through it; updated its docstring to describe the target-absent ownership derivation and cite G-01-5
- `tests/test_config_perms.py` - New file: unit + end-to-end + parity coverage for both implementations (28 tests)

## Decisions Made

- Followed strict TDD RED->GREEN discipline per task by temporarily `git stash`-ing each implementation change to confirm the new tests failed for the expected reason (AttributeError for Task 1's not-yet-existing helper; 0 recorded chown calls for Task 2's target-absent hole) before restoring the implementation and confirming green — matches the plan's `tdd="true"` requirement on both tasks
- Kept `_apply_target_perms` duplicated across `src/ggglide/glide.py` and `plugin/main.py` rather than sharing a module, per the plan's explicit lineage note: the daemon ships as `src/ggglide/`, the plugin ships to `~/homebrew/plugins/ggglide/`, and neither can import the other
- The parity test asserts observable behavior (resulting file mode, `os.chown` call arguments) rather than comparing source text, so harmless docstring/comment differences between the two mirrors never cause a false failure — only an actual behavioral divergence does

## Deviations from Plan

None — plan executed exactly as written. The `_apply_target_perms` signature, branch structure, and chown-tolerance semantics match the plan's `<action>` specification in both files; the HARD CONSTRAINT (nested `_atomic_write` not flattened, `test_migration_uses_atomic_replace` still passing) was verified directly.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Gap G-01-5 closed on the Mac-provable side: both write paths preserve mode/ownership across a replace and derive fresh-file ownership from the parent directory, with unprivileged-runnable pytest coverage proving the root-only branches via `os.chown` monkeypatching.
- Device confirmation remains open (D4 above / this plan's `<human-check>`): the real root-context daemon migration and plugin save on deck@192.168.50.76 still need to be exercised and their file ownership inspected with `ls -l`. This folds into device/VERIFY-phase-01.md's existing pending checklist (gap G-01-5 was itself discovered during that checklist's Test 5).
- No new stubs, no new threat surface (this plan operates entirely within the existing root-writer -> deck-owned-file trust boundary already registered in the plan's threat model; T-01-01 through T-01-05 all have passing test coverage as their mitigation evidence).

---
*Phase: 01-daemon-config-foundation*
*Completed: 2026-07-30*

## Self-Check: PASSED

All 5 task commits (8b6a980, 028c6f6, 94ad1e9, 61ab350, d625d57) found in git log. tests/test_config_perms.py and this SUMMARY.md both present on disk.
