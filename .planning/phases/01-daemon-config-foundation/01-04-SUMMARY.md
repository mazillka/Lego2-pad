---
phase: 01-daemon-config-foundation
plan: 04
subsystem: daemon
tags: [python, stdlib, threading, evdev, gamescope, mode-switching]

# Dependency graph
requires:
  - phase: 01-01
    provides: "AppConfig/Preset/ConfigHolder shape, ConfigHolder.snapshot()/set_mode_preset(), holder-driven read_loop/run_daemon"
  - phase: 01-02
    provides: "DEFAULT_PRESET, PRESET_IDS, BOUNDS, strict/lenient validation"
  - phase: 01-03
    provides: "migrate_v1_to_v2, version-detection wiring in AppConfig.load"
provides:
  - "TouchTracker.is_touching -- public read-only accessor over the private touch flag"
  - "glide.py's _rebuild_tracker(tracker, snapshot) -- idle-gated, side-effect-free tracker-rebuild decision"
  - "read_loop owns the TouchTracker for the life of a device connection, rebuilding it from a fresh holder.snapshot() once per outer read iteration"
  - "ModeWatcher thread -- applies each mode's assigned preset on every observed desktop<->gamescope transition, started unconditionally in run_daemon"
  - "device/VERIFY-phase-01.md -- the on-device manual verification checklist for the phase's four hardware-only success criteria"
affects: ["Phase 2 (save_config RPC writes must keep ModeWatcher's set_mode_preset seam and the mode_presets schema intact)", "Phase 3 (auto-mode UI assigns into the same mode_presets dict this plan's watcher reads)"]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Idle-gated live-state rebuild: TouchTracker is only ever replaced between gestures (tracker.is_touching false), never mid-touch -- the detection-side counterpart to Glider.start_glide's lock-protected snapshot"
    - "Config consumers extract their own side-effect-free decision function (_rebuild_tracker, ModeWatcher._observe) so the rule is unit-testable without a real fd or a real 2.0s poll wait"
    - "Watcher threads write through a single dedicated ConfigHolder setter (set_mode_preset) rather than read-modify-write the held AppConfig, so two independent writers (SIGHUP handler, ModeWatcher) can never clobber each other"

key-files:
  created:
    - tests/test_modewatcher.py
    - device/VERIFY-phase-01.md
  modified:
    - src/ggglide/tracker.py
    - src/ggglide/glide.py
    - tests/test_tracker.py

key-decisions:
  - "read_loop now owns TouchTracker construction and rebuild (moved out of run_daemon); read_loop's signature drops the tracker parameter entirely, per the plan's explicit interface contract"
  - "_rebuild_tracker is a module-level, side-effect-free helper taking (tracker, snapshot) rather than being inlined in read_loop, so the idle-gate and threshold-diff rule has direct unit coverage without an evdev stream"
  - "ModeWatcher mirrors GrabWatcher's shape (threading.Thread, POLL = 2.0) but is started unconditionally in run_daemon with no grab_in_gamescope gate -- the single most important correctness property this plan guards, since grab_in_gamescope is false by default on this exact device"
  - "ModeWatcher._last_mode starts at None so the first poll after construction always counts as a transition, settling the daemon into the correct preset shortly after startup without waiting for a manual mode switch"
  - "ModeWatcher writes only through ConfigHolder.set_mode_preset -- verified structurally by a source-inspection check that its class body contains no read-modify-write of the held AppConfig"

patterns-established:
  - "Any future live-state object that needs config from a hot-reloadable holder (tracker, watcher, or later a Decky-driven consumer) should extract its rebuild/apply decision into a small side-effect-free helper/method, mirroring _rebuild_tracker and ModeWatcher._observe, so the decision is testable without real I/O or real wall-clock waits"

requirements-completed: [DMN-01, DMN-04]

coverage:
  - id: D24
    description: "TouchTracker.is_touching is false on a fresh tracker, true after BTN_TOUCH down, false again after BTN_TOUCH up"
    requirement: DMN-01
    verification:
      - kind: unit
        ref: "tests/test_tracker.py::test_is_touching_false_on_fresh_tracker"
        status: pass
      - kind: unit
        ref: "tests/test_tracker.py::test_is_touching_tracks_the_gesture"
        status: pass
      - kind: other
        ref: "python3 -c inline is_touching transition check (plan verify block)"
        status: pass
    human_judgment: false
  - id: D25
    description: "The read loop rebuilds the tracker from a fresh snapshot only when idle and the threshold/tap params actually changed; a rebuild is skipped while a touch is in progress and performed once it ends; an unchanged config causes no churn"
    requirement: DMN-01
    verification:
      - kind: unit
        ref: "tests/test_tracker.py::test_rebuild_tracker_skipped_while_touching"
        status: pass
      - kind: unit
        ref: "tests/test_tracker.py::test_rebuild_tracker_performed_once_touch_has_ended"
        status: pass
      - kind: unit
        ref: "tests/test_tracker.py::test_rebuild_tracker_replaces_when_idle_and_threshold_changed"
        status: pass
      - kind: unit
        ref: "tests/test_tracker.py::test_rebuild_tracker_carries_tap_params_from_the_same_snapshot"
        status: pass
      - kind: unit
        ref: "tests/test_tracker.py::test_rebuild_tracker_noop_when_nothing_changed"
        status: pass
    human_judgment: false
  - id: D26
    description: "read_loop's signature no longer takes a tracker parameter; run_daemon no longer constructs the tracker before calling read_loop"
    requirement: DMN-01
    verification:
      - kind: other
        ref: "python3 -c inspect.signature(g.read_loop) 'tracker' not in parameters (plan acceptance criterion)"
        status: pass
    human_judgment: false
  - id: D27
    description: "A desktop<->gamescope transition applies the newly-entered mode's assigned preset; a null assignment leaves the effective preset unchanged; two consecutive observations of the same mode apply the preset at most once; the first observation after construction counts as a transition"
    requirement: DMN-04
    verification:
      - kind: unit
        ref: "tests/test_modewatcher.py::test_desktop_to_gamescope_applies_gamescope_assignment"
        status: pass
      - kind: unit
        ref: "tests/test_modewatcher.py::test_gamescope_to_desktop_applies_desktop_assignment"
        status: pass
      - kind: unit
        ref: "tests/test_modewatcher.py::test_null_assignment_leaves_effective_preset_unchanged_on_entry"
        status: pass
      - kind: unit
        ref: "tests/test_modewatcher.py::test_two_consecutive_observations_of_same_mode_apply_preset_once"
        status: pass
      - kind: unit
        ref: "tests/test_modewatcher.py::test_first_observation_after_construction_applies_assigned_preset"
        status: pass
    human_judgment: false
  - id: D28
    description: "ModeWatcher applies presets with grab_in_gamescope false (the device's default) -- a test builds exactly that config and asserts a transition still fires"
    requirement: DMN-04
    verification:
      - kind: unit
        ref: "tests/test_modewatcher.py::test_applies_preset_with_grab_in_gamescope_false"
        status: pass
      - kind: other
        ref: "python3 -c inspect.getsource(g.run_daemon) ModeWatcher start site not gated on grab_in_gamescope (plan verify block)"
        status: pass
    human_judgment: false
  - id: D29
    description: "ModeWatcher writes only through ConfigHolder.set_mode_preset, never a read-modify-write of the held AppConfig; a ConfigHolder.set performed after a mode application clears the override"
    requirement: DMN-04
    verification:
      - kind: unit
        ref: "tests/test_modewatcher.py::test_reload_after_mode_application_clears_the_override"
        status: pass
      - kind: other
        ref: "python3 -c inspect.getsource(g.ModeWatcher) contains set_mode_preset, not a config-replace call (plan verify block)"
        status: pass
    human_judgment: false
  - id: D30
    description: "ModeWatcher is started unconditionally in run_daemon, next to but structurally separate from the conditionally-started GrabWatcher"
    requirement: DMN-04
    verification:
      - kind: other
        ref: "python3 -c inspect.getsource(g.run_daemon) ModeWatcher start site found (plan verify block)"
        status: pass
    human_judgment: false
  - id: D31
    description: "On-device: dropping from desktop into Game Mode (and back) makes the daemon apply that mode's assigned preset by itself within about the 2.0s poll interval, with nothing from Decky involved -- grab_in_gamescope confirmed false"
    requirement: DMN-04
    verification: []
    human_judgment: true
    rationale: "Inherently device-dependent (real gamescope process, real mode transitions) per CLAUDE.md's testability constraint. Covered by device/VERIFY-phase-01.md Check 5."
  - id: D32
    description: "On-device: PID unchanged across SIGHUP, a reloaded value applies to the next flick, a glide in flight survives a reload untouched, and curve changes decay shape without changing landing distance"
    requirement: DMN-01
    verification: []
    human_judgment: true
    rationale: "Inherently device-dependent (real systemd unit, real signal delivery, real touchpad) per CLAUDE.md's testability constraint. Covered by device/VERIFY-phase-01.md Checks 1-4; curve's qualitative feel (Check 4) is explicitly flagged there as the one subjective judgment no automated test can settle (RESEARCH.md assumption A5)."
  - id: D33
    description: "On-device: the v1->v2 migration preserved the device's real prior tuning and wrote config.json.v1.bak"
    requirement: DMN-01
    verification: []
    human_judgment: true
    rationale: "Device-dependent per CLAUDE.md's testability constraint; the pytest-side regression test (01-03's test_migration.py) already proves the migration function's correctness against a fixture -- this is the real-hardware confirmation, deferred here per 01-03-SUMMARY.md's Next Phase Readiness note. Covered by device/VERIFY-phase-01.md Check 6."

duration: 3min
completed: 2026-07-30
status: complete
---

# Phase 1 Plan 4: Mode auto-switching, live threshold reload, on-device verification checklist Summary

**`ModeWatcher` thread applies each mode's assigned preset on every desktop<->gamescope transition (started unconditionally, so it works with `grab_in_gamescope` false, the device's default), `read_loop` now rebuilds `TouchTracker` from a fresh config snapshot once per iteration but only when idle so a reload never disturbs a gesture in flight, and `device/VERIFY-phase-01.md` gives the owner a six-check on-device procedure for everything only real hardware can prove.**

## Performance

- **Duration:** 3 min
- **Started:** 2026-07-30T12:03:37Z
- **Completed:** 2026-07-30T12:06:24Z
- **Tasks:** 3
- **Files modified:** 5 (2 created, 3 modified)

## Accomplishments

- `TouchTracker.is_touching`: read-only accessor over the existing private touch flag, purely additive
- `read_loop` now owns the `TouchTracker` for the life of a device connection -- built from `holder.snapshot()` on entry, re-evaluated once per outer read iteration via the new `_rebuild_tracker(tracker, snapshot)` helper, which is gated on `tracker.is_touching` so a reload landing mid-gesture never disturbs the sample buffer a flick in progress needs to complete on. `run_daemon` no longer constructs the tracker; `read_loop`'s signature drops the parameter.
- `ModeWatcher` thread added: structurally mirrors `GrabWatcher` (`threading.Thread`, `POLL = 2.0`) but has no `grab_in_gamescope` gate and is started unconditionally in `run_daemon` -- the single most important correctness property this plan guards, since the device's documented default is `grab_in_gamescope: false`. Writes only through `ConfigHolder.set_mode_preset`, never a read-modify-write of the held `AppConfig`, so it cannot clobber a config a concurrent SIGHUP reload just applied. An injectable `probe` seam and an extracted `_observe(mode)` method make the transition/opt-out/no-op logic testable without starting the thread or sleeping through the real 2.0s cadence.
- `tests/test_tracker.py` widened with `is_touching` transition tests and `_rebuild_tracker` behaviour coverage (skipped while touching, performed once idle, carries all three tap/threshold values from one snapshot, no-op when unchanged)
- `tests/test_modewatcher.py` (new, 7 tests): both transition directions, the `null`-assignment opt-out, same-mode-twice no-op, first-observation-counts-as-transition, `grab_in_gamescope: false` independence, and reload-clears-override
- `device/VERIFY-phase-01.md` (new, 162 lines): six numbered on-device checks -- PID stability across `SIGHUP`, a reloaded value reaching the next flick, a glide in flight surviving a reload, `curve`'s shape-without-distance change, mode switching with `grab_in_gamescope` false, and migration fidelity -- each with the exact command, expected result, failure meaning, and a results table

## Task Commits

Each task followed the RED/GREEN TDD cycle with separate commits:

1. **Task 1: Let a reloaded threshold reach the tracker, but never mid-gesture**
   - `9ad382a` (test) -- failing tests for `is_touching` and `_rebuild_tracker`'s full behaviour list
   - `ecc2b33` (feat) -- `TouchTracker.is_touching`, `_rebuild_tracker`, `read_loop`/`run_daemon` rework
2. **Task 2: ModeWatcher -- apply the mode's assigned preset on every transition, unconditionally**
   - `02ff2f3` (test) -- failing tests for every `ModeWatcher` behaviour
   - `3759758` (feat) -- `ModeWatcher` class and its unconditional start in `run_daemon`
3. **Task 3: Write the on-device verification checklist for the four hardware-only criteria**
   - `8903873` (docs) -- `device/VERIFY-phase-01.md`

## Files Created/Modified

- `src/ggglide/tracker.py` -- `TouchTracker.is_touching` read-only property over the existing private `_touching` flag
- `src/ggglide/glide.py` -- `_rebuild_tracker()` helper; `read_loop` reworked to own and rebuild the tracker (signature drops the `tracker` param); `run_daemon` no longer constructs the tracker before calling `read_loop`; `ModeWatcher` class added and started unconditionally in `run_daemon`, structurally separate from the conditionally-started `GrabWatcher`
- `tests/test_tracker.py` -- `is_touching` transition tests, `_rebuild_tracker` behaviour tests (5 new tests)
- `tests/test_modewatcher.py` (new) -- 7 tests covering every `ModeWatcher` behaviour in the plan
- `device/VERIFY-phase-01.md` (new) -- six-check on-device verification procedure with a results table

## Decisions Made

- `_rebuild_tracker` is a module-level function taking `(tracker, snapshot)` rather than a method or an inline block in `read_loop`, matching the plan's explicit "extract the decision, name it for what it decides, keep it side-effect free" instruction -- it is fully covered by `tests/test_tracker.py` without any evdev stream or real file descriptor.
- `ModeWatcher._observe(mode)` is likewise extracted as its own method rather than inlined in `run()`, so every transition/opt-out/no-op behaviour has direct unit coverage instead of requiring the thread to actually run and sleep through `POLL = 2.0`.
- `ModeWatcher._last_mode` starts at `None`, making the first poll after construction always count as a transition -- this is the plan's explicit choice for settling the daemon into the correct preset shortly after startup, flagged in the plan itself as a flagged assumption (DMN-04's probe result was `unclassified`; CONTEXT.md's D-05 is silent on the boot case).
- `device/VERIFY-phase-01.md`'s Check 4 (curve) is written to accept a "pass" only on landing-point similarity, while explicitly asking the owner to record their subjective feel impression regardless of pass/fail -- matching RESEARCH.md assumption A5's framing that the qualitative feel is unverified until manual on-device testing.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `ModeWatcher`'s docstring tripped its own structural verify check**
- **Found during:** Task 2's inline source-inspection verify command (`'holder.set(' not in s`)
- **Issue:** The class docstring explaining *why* `ModeWatcher` avoids a read-modify-write originally used the literal phrase `holder.set()/dataclasses.replace()` in prose -- the same class of self-inflicted false positive Plan 01's summary documented for `ConfigHolder`'s docstring and the word "threading.Lock". The naive substring check against `inspect.getsource(g.ModeWatcher)` matched the docstring's prose, not any actual read-modify-write call.
- **Fix:** Reworded the docstring to describe the same constraint ("it never reads the held AppConfig, edits a copy and writes the copy back") without the literal trigger substring `holder.set(`. No behavior change.
- **Files modified:** `src/ggglide/glide.py`
- **Verification:** Re-ran the inline check -- passes; full suite re-run green.
- **Committed in:** `3759758` (bundled with the Task 2 feat commit, since it was required for that task's own verify step to pass -- same pattern as Plan 01's and Plan 02's/03's prior fixture/docstring fixes).

---

**Total deviations:** 1 auto-fixed (Rule 1 -- a self-inflicted false positive against the plan's own naive-substring verification command, not a real read-modify-write bug).
**Impact on plan:** Documentation-only; no behavior change; no scope creep.

## Issues Encountered

None beyond the docstring fix above.

## User Setup Required

None -- no external service configuration required. `device/VERIFY-phase-01.md` gives the owner the on-device procedure to confirm this plan's four hardware-only success criteria (D31/D32/D33 above); those checks are not run as part of this plan's execution and remain open until the owner works through the checklist on the real device.

## Next Phase Readiness

- Phase 1 (Daemon config foundation) is now feature-complete: all 4 plans executed, `python3 -m pytest -q` is green at 108 tests, `git diff --stat` against the pre-plan commit shows exactly the five files in this plan's `files_modified`.
- `device/VERIFY-phase-01.md`'s six checks (D31/D32/D33 in the coverage table above) are the only remaining open items for this phase -- they require the real Legion Go 2 device and are outside what any pytest-only environment can settle, per the project's own testability constraint (CLAUDE.md).
- `ConfigHolder.set_mode_preset` and the `mode_presets` schema this plan's `ModeWatcher` reads are the exact surface Phase 3's auto-mode-assignment UI will write into -- no rework anticipated.
- `_rebuild_tracker` and `ModeWatcher._observe`'s "extract a side-effect-free decision, test it directly" pattern is now established twice in this phase (`Glider.start_glide`'s lock-protected snapshot in Plan 01 was the first instance) -- worth reusing for any future live-state consumer of a hot-reloadable `ConfigHolder`.
- Carried-forward tech debt from the pre-Phase-1 daemon review (identity-guard in `Glider`'s `OSError` branch, injection seam for `Glider` tests, `swipe.bin` fixture) is unchanged by this plan and remains open per `PROJECT.md`'s Context section.

---
*Phase: 01-daemon-config-foundation*
*Completed: 2026-07-30*

## Self-Check: PASSED

All created/modified files found on disk; all task/summary commit hashes (`9ad382a`, `ecc2b33`, `02ff2f3`, `3759758`, `8903873`, `bc0b2be`) found in git history.
