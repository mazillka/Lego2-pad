---
phase: 02-plugin-backend-and-deploy-loop
plan: 03
subsystem: infra
tags: [decky, decky-api, decky-ui, asyncio, systemd, atomic-write, root-plugin]

requires:
  - phase: 02-plugin-backend-and-deploy-loop
    provides: "02-02: plugin/main.py's Plugin class, get_state RPC verb, run_command async subprocess helper, asyncio.Lock creation site, plugin/src/index.tsx's callable() scaffold and build loop"
  - phase: 01-daemon-config-foundation
    provides: "config.json v2 schema (AppConfig/Preset/PRESET_IDS/DEFAULT_PRESET/BOUNDS), atomic-write idiom (migrate_v1_to_v2's _atomic_write), SIGHUP reload contract (install_sighup_reload)"
provides:
  - "Plugin.toggle_service(on): start+enable / stop+disable ggglide.service, paired so the choice survives a reboot"
  - "Plugin.save_config(config): whole-document validate -> atomic write -> SIGHUP reload"
  - "atomic_write_json, validate_structural, default_preset_violation: decky-free pure functions reused by save_config"
  - "_command_runner module-level indirection point shared by toggle_service and save_config for test injection"
  - "QAM smoke controls (ToggleField, Save button) exercising both new verbs from the deployed panel"
affects: [02-04]

tech-stack:
  added: []
  patterns:
    - "Single asyncio.Lock shared by both mutating verbs (toggle_service, save_config), get_state stays lock-free (D-24)"
    - "Module-level _command_runner indirection: verbs call through a rebindable module attribute instead of run_command directly, so pytest can inject a recording fake without touching systemd"
    - "Refuse-not-strip pattern for immutable data: default_preset_violation returns an error string rather than silently dropping a tampered presets.default (D-18)"
    - "Structural-only validation: validate_structural checks shape/known-ids and explicitly never enforces numeric ranges -- the daemon's AppConfig.load stays the sole range authority (D-16)"

key-files:
  created: []
  modified:
    - plugin/main.py
    - plugin/src/index.tsx
    - tests/test_plugin_backend.py

key-decisions:
  - "asyncio.Lock() must be constructed inside a running event loop -- this Mac's system python3 is 3.9, which (unlike >=3.10) resolves the current loop eagerly at Lock.__init__ time. The test helper _make_plugin() was made async so the lock is built inside the same asyncio.run() call that drives the test, rather than changing production code (Plugin._main() already only ever runs inside decky-loader's live loop, so this is purely a test-harness accommodation, not a design change)"
  - "KNOWN_TOP_LEVEL_KEYS is used only for a benign informational log line on an unrecognized top-level key, never to reject a document -- mirrors the daemon's own lenient drop-and-log behavior instead of being stricter than AppConfig.load"
  - "CUSTOM_PRESET_IDS (custom1/2/3, excluding default) added as a named constant per the plan's artifact list for future phases (Phase 3's preset picker needs to enumerate writable slots distinct from PRESET_IDS' full four-id set) even though this plan's own validation logic uses the fuller PRESET_IDS set throughout"

patterns-established:
  - "Pattern: refuse-not-strip for immutable fields -- default_preset_violation aborts the whole save with an error string on any presets.default field mismatch, never silently drops the key and continues (D-18)"
  - "Pattern: structural-only backend validation -- plugin/main.py's validate_structural never imports or reimplements BOUNDS; a value the daemon's own range table would reject still structurally validates here, proven by a dedicated test"

requirements-completed: [BCK-01, BCK-03, BCK-04, BCK-05]

coverage:
  - id: D1
    description: "toggle_service issues systemctl start+enable (on) or stop+disable (off) in that exact order, against the fixed unit, through the module's single command-runner indirection point"
    requirement: "BCK-03"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_toggle_service_on_issues_start_then_enable, ::test_toggle_service_off_issues_stop_then_disable"
        status: pass
    human_judgment: false
  - id: D2
    description: "toggle_service short-circuits on a non-zero first command (second never issued) and returns {ok:false, error} on either command's failure without rolling back, never raising"
    requirement: "BCK-03"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_toggle_service_first_command_failure_short_circuits, ::test_toggle_service_second_command_failure_returns_error, ::test_toggle_service_timeout_result_returns_ok_false_not_raises"
        status: pass
    human_judgment: false
  - id: D3
    description: "toggle_service and save_config share one asyncio.Lock -- two overlapping toggle_service calls on the same event loop never interleave their command sequences"
    requirement: "BCK-05"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_toggle_service_overlapping_calls_do_not_interleave"
        status: pass
    human_judgment: false
  - id: D4
    description: "validate_structural accepts the canonical config.example.json document, rejects a missing/v1/boolean-true version naming the field, rejects an unknown active_preset/preset-slot-id/mode_presets value naming the offending id, accepts null mode_presets, and -- critically -- accepts a document whose friction is far outside the daemon's range (proving no BOUNDS duplication)"
    requirement: "BCK-04"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py (validate_structural section, 9 tests)"
        status: pass
    human_judgment: false
  - id: D5
    description: "default_preset_violation returns None when presets.default is absent or matches the canonical constant field for field, and a non-empty refusal message when any field differs -- the key is never stripped"
    requirement: "BCK-04"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py (default_preset_violation section, 3 tests)"
        status: pass
    human_judgment: false
  - id: D6
    description: "atomic_write_json round-trips through json.load, leaves no leftover .ggglide-plugin- temp file on success or on a mid-serialization failure (pre-existing target byte-unchanged), and its output loads cleanly through ggglide.glide.AppConfig.load with matching active_preset and a physics value"
    requirement: "BCK-04"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py (atomic_write_json section, 4 tests, including the daemon round-trip)"
        status: pass
    human_judgment: false
  - id: D7
    description: "save_config sequences validate-before-write-before-reload: an invalid document writes nothing and issues zero commands; a valid document writes the file then issues exactly one systemctl kill -s HUP command; a failing reload command returns {ok:false} while the already-written file stays in place"
    requirement: "BCK-04"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py (save_config section, 3 tests)"
        status: pass
    human_judgment: false
  - id: D8
    description: "Plugin exposes exactly three public RPC verbs (get_state, save_config, toggle_service) -- no fourth method reachable over RPC -- and plugin/main.py contains zero occurrences of the daemon's BOUNDS range table"
    requirement: "BCK-01"
    verification:
      - kind: other
        ref: "python3 -c introspection check (plan Task 2 <verify>) + grep -c 'BOUNDS' plugin/main.py == 0"
        status: pass
    human_judgment: false
  - id: D9
    description: "cd plugin && pnpm run build produces dist/index.js with the new ToggleField and save-config ButtonItem wired to toggle_service/save_config via callable()"
    requirement: "BCK-01"
    verification:
      - kind: other
        ref: "cd plugin && pnpm run build && test -f dist/index.js"
        status: pass
    human_judgment: false
  - id: D10
    description: "On the device, toggling off from the QAM makes touchpad inertia actually stop, toggling on brings it back, and the chosen state survives a reboot (roadmap criterion 3)"
    requirement: "BCK-03"
    verification: []
    human_judgment: true
    rationale: "Requires the physical device (deck@192.168.50.76), unreachable per the orchestrator's environment_notes. Deferred to device/VERIFY-phase-02.md checks 4-5, to be created in plan 02-04."
  - id: D11
    description: "On the device, a save from the QAM is reflected in flick behavior roughly a second later with no service restart and no PID change (roadmap criterion 4)"
    requirement: "BCK-04"
    verification: []
    human_judgment: true
    rationale: "Requires the physical device, unreachable during this execution. Deferred to device/VERIFY-phase-02.md checks 6-7, to be created in plan 02-04."

duration: 9min
completed: 2026-07-30
status: complete
---

# Phase 2 Plan 3: toggle_service and save_config RPC verbs Summary

**Root-flagged toggle_service (start+enable / stop+disable, paired for reboot survival) and save_config (whole-document structural validation, atomic write, SIGHUP reload) added to the get_state tracer slice, with a shared asyncio.Lock and a QAM smoke panel exercising all three verbs**

## Performance

- **Duration:** 9 min
- **Started:** 2026-07-30T15:29:00+02:00
- **Completed:** 2026-07-30T15:38:12+02:00
- **Tasks:** 2
- **Files modified:** 3 (plugin/main.py, plugin/src/index.tsx, tests/test_plugin_backend.py)

## Accomplishments
- Implemented `Plugin.toggle_service(on)`: issues `systemctl start`+`enable` or `stop`+`disable` in order against the fixed unit, short-circuits on the first failure, never rolls back a partial pair, and never raises across the RPC boundary
- Implemented `Plugin.save_config(config)`: validates the whole v2 document structurally, refuses (never strips) a tampered `presets.default`, writes atomically via the same tempfile+`os.replace` idiom `migrate_v1_to_v2` already proved, then delivers `systemctl kill -s HUP` to reload the daemon
- Added `atomic_write_json`, `validate_structural`, `default_preset_violation` as decky-free pure functions, plus a `_command_runner` module-level indirection point so tests exercise both verbs' command sequencing without touching systemd
- Wired one shared `asyncio.Lock` across both mutating verbs (get_state stays lock-free), proven non-interleaving under two overlapping `toggle_service` calls on the same event loop
- Extended the QAM smoke panel with a service `ToggleField` and a "Save config" button, both re-reading real state after the call instead of showing the requested/optimistic value
- 25 new pytest tests (49 total in this file, 175 total in the suite, no regressions), including a daemon round-trip test proving a plugin-written config file loads cleanly through `ggglide.glide.AppConfig.load`

## Task Commits

Both tasks are `tdd="true"`, so RED and GREEN land as separate commits, each followed by its own frontend-wiring commit:

1. **Task 1 (RED): failing tests for toggle_service** - `cebcaf2` (test)
2. **Task 1 (GREEN): implement toggle_service verb** - `7a04f10` (feat)
3. **Task 1 (frontend): toggle control on QAM smoke panel** - `05c671f` (feat)
4. **Task 2 (RED): failing tests for save_config and its helpers** - `38c90ab` (test)
5. **Task 2 (GREEN): implement save_config verb and its structural helpers** - `f56f4ba` (feat)
6. **Task 2 (frontend): save control on QAM smoke panel** - `10fea25` (feat)

**Plan metadata:** _pending — added by the final metadata commit step below_

## Files Created/Modified
- `plugin/main.py` - Adds `toggle_service`/`save_config` to `Plugin`; `atomic_write_json`, `validate_structural`, `default_preset_violation` pure functions; `CUSTOM_PRESET_IDS`/`KNOWN_TOP_LEVEL_KEYS` constants; `_command_runner` indirection point
- `plugin/src/index.tsx` - Adds `toggleService`/`saveConfig` typed `callable<>` bindings, a `ToggleField` bound to `service.active`, and a "Save config" `ButtonItem` that round-trips the held config unchanged
- `tests/test_plugin_backend.py` - 25 new tests: `toggle_service` sequencing/short-circuit/timeout/non-interleaving (6), `validate_structural` (9), `default_preset_violation` (3), `atomic_write_json` (4, incl. daemon round-trip), `save_config` (3)

## Decisions Made
- The test helper `_make_plugin()` is `async` so `asyncio.Lock()` is constructed inside a running event loop, required by this Mac's system Python 3.9 (unlike the device's >=3.10, `Lock.__init__` resolves the current loop eagerly on 3.9). Production code is unaffected -- `Plugin._main()` already only ever runs inside decky-loader's live loop.
- `KNOWN_TOP_LEVEL_KEYS` is used solely for an informational log line on an unrecognized top-level key (mirroring the daemon's own lenient drop-and-log behavior), never to reject a document -- keeping the plugin no stricter than `AppConfig.load`.
- `CUSTOM_PRESET_IDS` was added per the plan's artifact list for a future phase's use (Phase 3's preset picker needs to enumerate the three writable slots distinct from the full `PRESET_IDS` set); this plan's own validation logic uses `PRESET_IDS` throughout since `mode_presets` and `presets` dict keys both legitimately accept `"default"`.

## Deviations from Plan

None - plan executed exactly as written. All acceptance criteria (pytest, greps, the 3-verbs-exactly introspection check, `pnpm run build`) passed on first implementation attempt per task.

## Issues Encountered
- `asyncio.Lock()` raised `RuntimeError: There is no current event loop in thread 'MainThread'` when constructed synchronously outside an `asyncio.run()` call, because this Mac's system `python3` is 3.9 (the daemon's stated `>=3.10` constraint applies to the device, not necessarily every dev machine). Resolved by making the test helper `_make_plugin()` async so the lock is built inside the same running loop that drives each test -- no production code change needed.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- All three RPC verbs BCK-01 requires (`get_state`, `toggle_service`, `save_config`) now exist, are individually pytest-covered, and build clean through `pnpm run build`. Plan 02-04 can proceed to create `device/VERIFY-phase-02.md` and run the real on-device verification pass.
- Four backstop truths now await the device: D9-D11 carried over from 02-02 (get_state real-state round-trip, root-flagged systemctl execution under decky-loader's environment, a real non-dry-run `deploy-plugin.sh` run) plus this plan's D10-D11 (toggle survives reboot, save reflects in flick behavior without a PID change) -- all deferred to `device/VERIFY-phase-02.md`, to be created in plan 02-04.
- Nothing in this plan's scope blocks 02-04 from proceeding on the Mac; the plugin backend and frontend are feature-complete for this milestone's three-verb RPC contract.

---
*Phase: 02-plugin-backend-and-deploy-loop*
*Completed: 2026-07-30*

## Self-Check: PASSED

All 3 modified files (`plugin/main.py`, `plugin/src/index.tsx`, `tests/test_plugin_backend.py`) plus this SUMMARY verified present on disk; all 7 commit hashes (`cebcaf2`, `7a04f10`, `05c671f`, `38c90ab`, `f56f4ba`, `10fea25`, `cdc7e9e`) verified present in git history.
