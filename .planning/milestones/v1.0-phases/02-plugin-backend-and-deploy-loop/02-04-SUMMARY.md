---
phase: 02-plugin-backend-and-deploy-loop
plan: 04
subsystem: infra
tags: [decky, asyncio, systemd, concurrency, uninstall-safety, device-verification]

requires:
  - phase: 02-plugin-backend-and-deploy-loop
    provides: "02-02: Plugin class, get_state RPC verb, run_command async subprocess helper, deploy-plugin.sh"
  - phase: 02-plugin-backend-and-deploy-loop
    provides: "02-03: toggle_service, save_config, shared asyncio.Lock, _command_runner module-level indirection point"
provides:
  - "Plugin._uninstall: a deliberate, source-inspected, filesystem-proven no-op that never touches config.json or the systemd unit"
  - "_run_command_with_timeout: defense-in-depth wrapper so toggle_service/save_config release self._lock within SUBPROCESS_TIMEOUT even if _command_runner itself never completes"
  - "5 new concurrency/safety pytest tests: 20-way hammering, submission-order-on-disk, read-not-blocked-by-write, hung-subprocess-releases-lock, uninstall-safety (source + filesystem)"
  - "device/VERIFY-phase-02.md: 9 numbered on-device checks covering all 5 Phase 2 roadmap success criteria"
  - "setup.md #11: plugin deploy path documentation"
affects: []

tech-stack:
  added: []
  patterns:
    - "Defense-in-depth timeout: verb call sites wrap the module-level _command_runner indirection point in their own asyncio.wait_for(..., timeout=SUBPROCESS_TIMEOUT), not just relying on run_command's internal timeout, so a rebound runner that never completes still can't hold self._lock forever"
    - "Uninstall-as-no-op: a lifecycle hook proven harmless by two independent checks -- inspect.getsource() asserting it references none of the daemon's identifying constants/strings, and a filesystem assertion that a config file is byte-unchanged after the call"

key-files:
  created:
    - device/VERIFY-phase-02.md
  modified:
    - plugin/main.py
    - tests/test_plugin_backend.py
    - setup.md

key-decisions:
  - "_run_command_with_timeout is a new module-level helper, not a change to run_command itself -- it wraps whatever _command_runner currently resolves to (real or faked) in a fresh asyncio.wait_for, so the guarantee holds even when a test (or a future indirection change) bypasses run_command's own internal timeout entirely"
  - "The _uninstall log message and the marker used to prove submission order (a _test_marker top-level key) both deliberately avoid the literal strings the acceptance criteria forbid (config path, \"config.json\", the unit name) -- validate_structural's lenient unknown-top-level-key handling from 02-03 made an unrecognized marker key a safe, non-invasive way to prove disk-write ordering without needing a new test-only code path"
  - "Nine device checks, not five one-per-roadmap-criterion, because BCK-02's criterion needs two checks (state is both correct AND non-cached) and BCK-03's needs two (toggle works AND survives a reboot); check 9 (refused-save toast) is not itself a roadmap criterion but is the plan's own must_haves backstop truth for D-18/FRT-03's precondition"

patterns-established:
  - "Pattern: defense-in-depth timeout at every call site of a rebindable indirection point, not just inside the thing it points to by default -- protects BCK-05 against any future rebinding of _command_runner, not only the current real implementation"

requirements-completed: [BCK-05, DPL-02]

coverage:
  - id: D1
    description: "Twenty interleaved toggle_service/save_config coroutines (via asyncio.gather) all complete without raising, every result carries an 'ok' key, and the recorded argv list decomposes into contiguous non-interleaved per-call command groups"
    requirement: "BCK-05"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_twenty_interleaved_mutating_calls_do_not_raise_or_interleave"
        status: pass
    human_judgment: false
  - id: D2
    description: "Concurrent saves are applied in submission order -- the file left on disk carries the last-submitted save's marker and parses as one valid JSON document"
    requirement: "BCK-05"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_twenty_interleaved_mutating_calls_do_not_raise_or_interleave (on-disk marker assertion)"
        status: pass
    human_judgment: false
  - id: D3
    description: "get_state completes and returns while a mutating verb holds self._lock -- reads are never blocked by a slow or stuck write (D-24)"
    requirement: "BCK-05"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_get_state_completes_while_mutating_verb_holds_lock"
        status: pass
    human_judgment: false
  - id: D4
    description: "A _command_runner that never completes still causes toggle_service to return {ok: false} within roughly SUBPROCESS_TIMEOUT, and a subsequent mutating call on the same Plugin instance then acquires the lock successfully -- the timeout releases the lock rather than holding it forever"
    requirement: "BCK-05"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_never_returning_command_runner_releases_lock_via_timeout"
        status: pass
    human_judgment: false
  - id: D5
    description: "Plugin._uninstall's source contains no reference to the config path constant, the string 'config.json', the unit-name constant's value, or a call to _command_runner; awaiting it on a Plugin pointed at a real config file leaves that file byte-unchanged"
    requirement: "BCK-05"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_uninstall_source_does_not_reference_daemon_assets, ::test_uninstall_leaves_config_file_untouched"
        status: pass
    human_judgment: false
  - id: D6
    description: "device/VERIFY-phase-02.md exists with 9 numbered checks (each with an Expected paragraph and a What a failure means paragraph) and a Pass/Fail results table, covering all 5 Phase 2 roadmap success criteria: deploy+staleness (check 1), true/non-cached state (checks 2-3), toggle works+survives reboot (checks 4-5), save applies without restart (checks 6-7), hammering doesn't freeze the QAM or other plugins (check 8), plus the default-preset-refusal toast backstop (check 9)"
    requirement: "DPL-02"
    verification:
      - kind: other
        ref: "test -f device/VERIFY-phase-02.md && grep -c 'deploy-plugin.sh' (2) && grep -c 'Pass/Fail' (1) && grep -c 'What a failure means' (9) -- all match plan's <verify>"
        status: pass
    human_judgment: false
  - id: D7
    description: "setup.md gains a plugin deploy section (#11) documenting deploy-plugin.sh's three verdicts, the root-owned-plugins-dir chown remediation, the GGGLIDE_LOG_CMD override, and the CEF remote-debugging dev-only note"
    requirement: "DPL-02"
    verification:
      - kind: other
        ref: "grep -c 'GGGLIDE_LOG_CMD' setup.md == 2"
        status: pass
    human_judgment: false
  - id: D8
    description: "On the device, all 9 checks in device/VERIFY-phase-02.md pass end to end -- deployed plugin drives the real daemon through the QAM, hammering doesn't freeze the Quick Access Menu or other installed plugins, and a tampered default-preset save surfaces as a toast"
    requirement: "BCK-05"
    verification: []
    human_judgment: true
    rationale: "Requires the physical device (deck@192.168.50.76), unreachable during this execution per the orchestrator's environment_notes. This is the phase's own deliverable for exactly this gap -- device/VERIFY-phase-02.md is what /gsd-verify-work 2 runs against."

duration: 9min
completed: 2026-07-30
status: complete
---

# Phase 2 Plan 4: Hammer/timeout concurrency proof, harmless uninstall, on-device checklist Summary

**Twenty-way concurrency and hung-subprocess pytest coverage proving BCK-05 under load, a source-and-filesystem-verified no-op `Plugin._uninstall`, and a 9-check on-device verification checklist covering every Phase 2 roadmap success criterion**

## Performance

- **Duration:** 9 min
- **Started:** 2026-07-30T15:41:00+02:00
- **Completed:** 2026-07-30T15:50:20+02:00
- **Tasks:** 2
- **Files modified:** 4 (1 created, 3 modified)

## Accomplishments
- Added `_run_command_with_timeout`, a defense-in-depth wrapper both mutating verbs now call through instead of `_command_runner` directly: even if the module-level indirection point is rebound to something that never completes, the verb still returns `{ok: false}` within `SUBPROCESS_TIMEOUT` and releases `self._lock`, rather than stalling the shared decky-loader event loop
- Added `Plugin._uninstall` as a single-log-line no-op, proven harmless two ways: `inspect.getsource()` shows it references none of the config path, `"config.json"`, the unit name, or `_command_runner`, and a filesystem assertion confirms a config file it's pointed at is byte-unchanged after the call
- 5 new pytest tests (180 total, no regressions): twenty interleaved `toggle_service`/`save_config` calls complete without raising or interleaving and leave the last-submitted save's marker on disk; `get_state` completes while a mutating verb holds the lock; a never-returning command runner still releases the lock within roughly the (patched) timeout, and the same `Plugin` instance's lock still works for the next call
- Wrote `device/VERIFY-phase-02.md`: 9 numbered checks, each with an Expected paragraph and a What-a-failure-means paragraph, plus a results table -- covering all 5 Phase 2 roadmap success criteria (deploy+staleness, true/non-cached state, toggle survives reboot, save applies without restart, hammering doesn't freeze the QAM or other plugins) plus the default-preset-refusal toast backstop
- Added `setup.md` §11 documenting the plugin deploy path: `deploy-plugin.sh`'s three verdicts, the root-owned-`~/homebrew/plugins` chown remediation, `GGGLIDE_LOG_CMD`, and the CEF `:8081` remote-debugging dev-only note

## Task Commits

Task 1 is `tdd="true"`, so RED and GREEN land as separate commits; Task 2 is doc-only.

1. **Task 1 (RED): failing tests for hammering, read-not-blocked, and uninstall safety** - `46346f5` (test)
2. **Task 1 (GREEN): Plugin._uninstall no-op + defense-in-depth command timeout** - `b250480` (feat)
3. **Task 2: on-device verification checklist and plugin deploy docs** - `c1e1c73` (docs)

**Plan metadata:** _pending — added by the final metadata commit step below_

## Files Created/Modified
- `plugin/main.py` - Adds `_run_command_with_timeout` (wraps `_command_runner` call sites in both mutating verbs with a fresh `asyncio.wait_for`) and `Plugin._uninstall` (single-log-line no-op, with a comment explaining why it must never become an active cleanup step)
- `tests/test_plugin_backend.py` - 5 new tests: 20-way hammering + submission-order-on-disk, read-not-blocked-by-write, hung-subprocess-releases-lock, uninstall source-inspection + filesystem safety
- `device/VERIFY-phase-02.md` - 9 numbered on-device checks + results table, mirroring `device/VERIFY-phase-01.md`'s structure
- `setup.md` - New §11 covering the plugin deploy path

## Decisions Made
- `_run_command_with_timeout` is a new module-level helper rather than a change to `run_command`'s own timeout: it wraps whatever `_command_runner` currently resolves to (real implementation or a test fake) in a fresh `asyncio.wait_for(..., timeout=SUBPROCESS_TIMEOUT)`, so the guarantee holds even when something bypasses `run_command`'s internal timeout entirely -- which is exactly what the never-returning-runner test does by design.
- The submission-order test uses an unrecognized top-level `_test_marker` key on the save document rather than mutating a schema field, relying on `validate_structural`'s already-established lenient handling of unknown top-level keys (02-03) -- a non-invasive way to prove disk-write ordering without adding a test-only code path to `plugin/main.py`.
- Nine device checks rather than a flat five-per-criterion: BCK-02's "true state, not cached" criterion needed two checks (state is correct AND doesn't cache after a hand-stop), BCK-03's "toggle works AND survives reboot" needed two, and a ninth check covers the plan's own default-preset-refusal-toast backstop truth (D-18/FRT-03 precondition), which is not itself a numbered roadmap criterion but is required by this plan's `must_haves`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] toggle_service/save_config lacked their own timeout wrapper around the command-runner indirection point**
- **Found during:** Task 1, writing the never-returning-runner test per the plan's own `<behavior>` spec
- **Issue:** Before this plan, both mutating verbs called `_command_runner(...)` directly. The real `run_command` enforces `SUBPROCESS_TIMEOUT` internally, but since tests (and, in principle, any future rebinding of the module-level indirection point) can replace `_command_runner` with something that bypasses `run_command` entirely, a runner that never completes would hold `self._lock` forever -- exactly the freeze mechanism BCK-05 exists to prevent. Confirmed as a real defect, not a test artifact: the first RED run of the never-returning-runner test hung indefinitely (killed after ~30s of no output) rather than failing fast.
- **Fix:** Added `_run_command_with_timeout`, and routed both `toggle_service`'s per-command loop and `save_config`'s reload call through it instead of `_command_runner` directly.
- **Files modified:** plugin/main.py
- **Verification:** `test_never_returning_command_runner_releases_lock_via_timeout` passes (elapsed well under the real 5s default when `SUBPROCESS_TIMEOUT` is patched to 0.05s in the test), and the full 180-test suite passes in ~1.7s.
- **Committed in:** b250480 (Task 1 GREEN commit)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** This is exactly the defect class the plan's Task 1 was designed to surface ("a subprocess await escaped the timeout wrapper" -- named explicitly in the plan's `<action>` as one of two real-defect outcomes if the tests fail). No scope creep; the fix is the minimal wrap-at-call-site needed to satisfy the plan's own acceptance criteria.

## Issues Encountered
- The RED run of the never-returning-runner test hung rather than failing with an assertion error, since without the timeout wrapper `await asyncio.Event().wait()` genuinely never returns. This was expected given the plan's own framing ("if any of these tests fails... a subprocess await escaped the timeout wrapper") -- confirmed by letting the pre-existing 175 tests pass (visible as dots in the background output) before the hang, then interrupting the process and proceeding directly to the GREEN implementation rather than waiting out an intentionally-infinite hang.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 2 is code-complete: all three RPC verbs (`get_state`, `toggle_service`, `save_config`) exist, are concurrency-proven under a 20-way hammer plus a hung-subprocess timeout case, and `_uninstall` is proven harmless to the daemon by both source inspection and a filesystem check. 180/180 pytest tests pass.
- `device/VERIFY-phase-02.md` is the complete on-device verification artifact `/gsd-verify-work 2` will run against, covering every backstop truth carried forward from 02-02 and 02-03 (D9-D11 in 02-02-SUMMARY.md; D10-D11 in 02-03-SUMMARY.md) plus this plan's own hammering and refusal-toast checks. All nine checks remain **unexecuted** pending physical device access (`deck@192.168.50.76` was not reachable during this or prior Phase 2 executions).
- Phase 3 (QAM control panel) depends on Phase 2's RPC surface being stable, which it now is -- no further backend changes are anticipated for Phase 3's live-slider/preset-picker/auto-mode UI work, only frontend additions calling the same three verbs.

---
*Phase: 02-plugin-backend-and-deploy-loop*
*Completed: 2026-07-30*

## Self-Check: PASSED

All 5 files (`plugin/main.py`, `tests/test_plugin_backend.py`, `device/VERIFY-phase-02.md`, `setup.md`, this SUMMARY) verified present on disk; all 3 task commit hashes (`46346f5`, `b250480`, `c1e1c73`) verified present in git history.
