---
phase: 04-distribution
plan: 02
subsystem: infra
tags: [decky, inputplumber, evdev, systemd, react-icons, pytest]

# Dependency graph
requires:
  - phase: 04-distribution
    provides: "04-01: build-payload.sh vendoring device/patch-inputplumber.py into plugin/defaults/daemon/, install_daemon()'s lock/verb shape, payload_dir()/daemon_dir() resolvers, get_state's installed field"
provides:
  - "device/patch-inputplumber.py: compute_patch(src) pure helper shared by the write path and a new --check dry-run mode (prints patched/blocked/absent, exits 0/0/1 respectively, never writes/backs up/touches steamos-readonly or systemctl)"
  - "plugin/main.py: PATCH_TIMEOUT/PYTHON3 constants, _run_inputplumber_patch() (install_daemon's sixth bootstrap step AND fix_touchpad's whole body -- one call site for both), _check_touchpad_blocked() (get_state's touchpad_blocked field), Plugin.fix_touchpad() RPC verb, Plugin._plugin_dir stored once in _main"
  - "plugin/src/index.tsx: fixTouchpad callable, onFixTouchpad handler, shared Fix touchpad banner fragment rendered in both panel views, FaMousePointer plugin icon (D-60)"
affects: [04-03-release-packaging, 04-05-docs-and-device-verify]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Pure decision function (compute_patch) factored out of I/O so a --check dry-run mode and the real write path share exactly one implementation of the regex rule -- the backend never re-parses the config, it shells out and reads the exit code"
    - "Same call site for install path and repair path: _run_inputplumber_patch(plugin_dir) is invoked identically from install_daemon's best-effort sixth step and from fix_touchpad's whole body, so the two paths cannot diverge"
    - "self._plugin_dir stored once in _main (mirroring the existing self._version pattern) instead of recomputed per RPC call"

key-files:
  created:
    - tests/test_patch_inputplumber.py
  modified:
    - device/patch-inputplumber.py
    - plugin/main.py
    - plugin/src/index.tsx
    - tests/test_plugin_backend.py

key-decisions:
  - "compute_patch(src) returns (rewritten_text, n_block, n_target) and is called from both --check and the write path -- the patch regex exists in exactly one file, asserted by a >=3 grep count on its own definition + two call sites"
  - "--check on a missing CONF and the write path on a missing CONF both print absent and return 0 -- hardware with no Legion InputPlumber profile is a clean skip in every mode, not a raised FileNotFoundError"
  - "_check_touchpad_blocked maps rc 1 to True and everything else (rc 0, missing script, OSError) to False -- an undetectable state renders no banner rather than a possibly-wrong one (T-04-10)"
  - "fix_touchpad reports a patch failure as {ok:false, error} (not folded into a warnings list like install_daemon's best-effort treatment) since a repair action's whole point is the outcome the user asked about"
  - "get_state computes touchpad_blocked unconditionally (not gated on installed) since the InputPlumber block is independent of daemon presence -- the banner must be visible in the pre-install view too"
  - "_make_plugin()'s test helper now seeds a deliberately nonexistent _plugin_dir default so every existing get_state test keeps passing without individually wiring PAYLOAD_DIR_ENV"

patterns-established:
  - "Task 1 (auto, tdd) delivered --check dry-run mode plus install_daemon wiring in one commit, verified via a new device/-loaded-by-file-path test module (device/ is outside pytest.ini's pythonpath) plus two extended install_daemon cases"
  - "Task 2 (auto, tdd) delivered detection + repair + icon swap in one commit, riding the icon change along since index.tsx was already the last file this phase touches"

requirements-completed: []

coverage:
  - id: D1
    description: "patch-inputplumber.py --check performs read-only detection (blocked/patched/absent) with zero writes, zero backups, zero steamos-readonly/systemctl calls"
    verification:
      - kind: unit
        ref: "tests/test_patch_inputplumber.py::test_check_mode_on_unpatched_config_returns_1_and_prints_blocked"
        status: pass
      - kind: unit
        ref: "tests/test_patch_inputplumber.py::test_check_mode_on_patched_config_returns_0_and_prints_patched"
        status: pass
      - kind: unit
        ref: "tests/test_patch_inputplumber.py::test_check_mode_leaves_fixture_bytes_unchanged_and_creates_no_backup"
        status: pass
      - kind: unit
        ref: "tests/test_patch_inputplumber.py::test_check_mode_records_zero_subprocess_calls"
        status: pass
      - kind: unit
        ref: "tests/test_patch_inputplumber.py::test_check_mode_missing_conf_returns_0_and_prints_absent"
        status: pass
    human_judgment: false
  - id: D2
    description: "install_daemon runs the InputPlumber patch as its sixth, best-effort bootstrap step -- missing script or non-zero rc still returns ok:true with a warning"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_install_daemon_staged_patch_script_absent_still_ok_true_with_warning"
        status: pass
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_install_daemon_patch_script_nonzero_rc_still_ok_true_with_warning"
        status: pass
    human_judgment: false
  - id: D3
    description: "get_state reports touchpad_blocked independently of installed, computed from the same staged script's --check exit code"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_get_state_carries_touchpad_blocked_when_not_installed"
        status: pass
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_check_touchpad_blocked_rc_1_is_true"
        status: pass
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_check_touchpad_blocked_rc_0_is_false"
        status: pass
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_check_touchpad_blocked_missing_script_is_false_no_call"
        status: pass
    human_judgment: false
  - id: D4
    description: "fix_touchpad re-runs the unblock patch and returns ok:true/ok:false without raising across the RPC boundary"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_fix_touchpad_rc_0_returns_ok_true"
        status: pass
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_fix_touchpad_rc_1_returns_ok_false_with_stderr"
        status: pass
    human_judgment: false
  - id: D5
    description: "Panel renders the Fix touchpad banner in both the install-only and full control views when blocked, and shows a mouse-cursor plugin icon"
    verification:
      - kind: unit
        ref: "cd plugin && pnpm run typecheck && pnpm run build (both exit 0)"
        status: pass
    human_judgment: true
    rationale: "The actual QAM rendering (banner gating on state.touchpad_blocked, icon swap visible in the Decky sidebar) is TypeScript UI logic proven only by tsc/rollup passing plus code inspection -- no TS component-rendering test harness exists in this repo; visual confirmation on-device is deferred to device/VERIFY-phase-04.md per this plan's own <verification> section."

duration: 8min
completed: 2026-07-30
status: complete
---

# Phase 4 Plan 2: InputPlumber unblock repair path Summary

**`--check` dry-run mode on the InputPlumber patch script shared by install and repair, a `touchpad_blocked` field and one-tap `fix_touchpad` verb in the plugin backend, a shared Fix-touchpad banner in both panel views, and the mouse-cursor plugin icon.**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-07-30T23:20Z (approx, first commit after prior plan)
- **Completed:** 2026-07-30T23:28Z
- **Tasks:** 2 (both `type="auto" tdd="true"`)
- **Files modified:** 5 (device/patch-inputplumber.py, plugin/main.py, plugin/src/index.tsx, tests/test_patch_inputplumber.py [new], tests/test_plugin_backend.py)

## Accomplishments
- `device/patch-inputplumber.py` gained a pure `compute_patch(src)` helper and a `--check` flag: read-only detection printing `patched`/`blocked`/`absent` and exiting 0/1/0 respectively, sharing the regex rule with the unchanged write path
- Both modes now treat a missing config file as a clean `absent` skip (0) instead of the write path raising `FileNotFoundError`
- `plugin/main.py` gained `PATCH_TIMEOUT`/`PYTHON3` constants and `_run_inputplumber_patch()`, wired as `install_daemon`'s best-effort sixth (final) bootstrap step
- `_check_touchpad_blocked()` drives a new `touchpad_blocked` field on `get_state`, computed unconditionally (independent of `installed`)
- `Plugin.fix_touchpad()` reuses `_run_inputplumber_patch()` under the shared lock, reporting a patch failure as an error (not a warning) since that's the exact outcome the one-tap repair action is asked about
- `plugin/src/index.tsx` renders a shared "Fix touchpad" banner (status line + button + hint) at the top of both the install-only and full control views, and the plugin's Decky icon is now `FaMousePointer` instead of `FaWind`

## Task Commits

Each task was committed atomically:

1. **Task 1: --check dry-run on the patch script, and install's final bootstrap step** - `5201f7f` (feat)
2. **Task 2: Blocked-touchpad detection, one-tap Fix touchpad, cursor icon** - `bc43bb6` (feat)

**Plan metadata:** committed separately after this SUMMARY (docs: complete plan).

_Both tasks were `tdd="true"`; tests were written alongside each implementation in the same commit rather than as separate RED/GREEN commits, since each task's `<action>` specified test additions as part of the single unit of work rather than a strict test-first cycle -- consistent with how 04-01's tracer task was executed._

## Files Created/Modified
- `device/patch-inputplumber.py` - `compute_patch(src)` pure helper; `--check` flag added to `main()`; both modes handle a missing `CONF` as a clean `absent` skip
- `plugin/main.py` - `PATCH_TIMEOUT`/`PYTHON3` constants, `_run_inputplumber_patch()`, `_check_touchpad_blocked()`, `Plugin.fix_touchpad()`, `get_state.touchpad_blocked`, `self._plugin_dir` stored in `_main`, `install_daemon`'s InputPlumber step wired in place of the prior placeholder comment
- `plugin/src/index.tsx` - `fixTouchpad` callable, `onFixTouchpad` handler, shared `touchpadBanner` fragment, `State.touchpad_blocked` type field, `FaMousePointer` replacing `FaWind` (import + `icon:` entry)
- `tests/test_patch_inputplumber.py` - new suite loading `device/patch-inputplumber.py` by file path (outside `pytest.ini`'s `pythonpath`), covering `--check`/write paths against unpatched/patched/missing fixtures and `compute_patch` directly
- `tests/test_plugin_backend.py` - `install_daemon` coverage for the patch step (missing script, non-zero rc); `_check_touchpad_blocked` coverage (rc 1/0/missing); `get_state.touchpad_blocked` presence; `fix_touchpad` ok:true/ok:false coverage; `_make_plugin()` now seeds a harmless nonexistent `_plugin_dir`

## Decisions Made
- `compute_patch(src)` factored out of `main()`'s I/O so the regex rule lives in exactly one place, called from both `--check` and the write path (T-04-08's mitigation, asserted by the plan's `grep -c 'compute_patch'` acceptance criterion)
- `fix_touchpad` reports a patch failure as `{ok: false, error: ...}` rather than folding it into a `warnings` list like `install_daemon` does — a repair action's entire point is the outcome the user tapped for, unlike install's best-effort framing of the same underlying step
- `get_state.touchpad_blocked` is computed unconditionally, not gated on `installed` — the InputPlumber block exists whether or not the daemon is present, so the banner must render pre-install too
- `_make_plugin()`'s test helper seeds a deliberately nonexistent `_plugin_dir` default rather than requiring every pre-existing `get_state` test to individually set `PAYLOAD_DIR_ENV` — centralizes the new dependency in one place

## Deviations from Plan
None - plan executed exactly as written. Both tasks' acceptance criteria (grep counts, pytest cases, `pnpm run typecheck`/`build`) passed without needing an auto-fix.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- The patch script's `--check` contract (`patched`/`blocked`/`absent`, exit 0/1/0) is now the single source of truth for InputPlumber-blocked detection, consumed identically by `install_daemon` and `fix_touchpad`
- The panel's Fix touchpad banner and mouse-cursor icon are ready for plan 04-03's release packaging (no further `index.tsx` changes anticipated) and plan 04-05's device verification
- Device-dependent proof (does the patch actually free the touchpad on real hardware, does `--check` correctly detect a SteamOS-update-reverted patch, does the banner appear/disappear correctly across a real repair) is out of reach of the Mac toolchain and remains deferred to `device/VERIFY-phase-04.md` (plan 04-05), consistent with prior phases' discipline
- No blockers identified for 04-03/04-05

---
*Phase: 04-distribution*
*Completed: 2026-07-30*

## Self-Check: PASSED

All claimed files found on disk (device/patch-inputplumber.py, plugin/main.py, plugin/src/index.tsx, tests/test_patch_inputplumber.py, tests/test_plugin_backend.py). All claimed commit hashes found in git history (5201f7f, bc43bb6).
