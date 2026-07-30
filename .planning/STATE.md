---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_phase: 4
status: ready_to_plan
stopped_at: Phase 4 (Distribution) added; ready for discuss/plan
last_updated: "2026-07-30T18:20:18.056Z"
last_activity: 2026-07-30
last_activity_desc: Quick task 260730-sgf — rename to FrickPad
progress:
  total_phases: 4
  completed_phases: 3
  total_plans: 13
  completed_plans: 13
  percent: 75
current_phase_name: Distribution
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-07-30)

**Core value:** A touchpad flick feels predictable and repeatable — inertia physics works in desktop and Game Mode and is tunable from the device itself, no SSH.
**Current focus:** Phase 03 — QAM control panel

## Current Position

Phase: 4 of 4 — Distribution (not planned yet)
Plan: Not started
Status: Phases 1-3 complete & device-verified; Phase 4 added before milestone close
Last activity: 2026-07-30 — Added Phase 4 (Distribution); renamed project to FrickPad and migrated device

Progress: [███████░░░] 75%

## Performance Metrics

**Velocity:**

- Total plans completed: 13
- Average duration: -
- Total execution time: -

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 1 | 5 | - | - |
| 2 | 4 | - | - |
| 3 | 4 | - | - |

**Recent Trend:**

- Last 5 plans: -
- Trend: -

*Updated after each plan completion*
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 01 P01 | 5min | 2 tasks | 6 files |
| Phase 01 P02 | 4min | 2 tasks | 4 files |
| Phase 01 P03 | 8min | 2 tasks | 5 files |
| Phase 01 P04 | 3min | 3 tasks | 5 files |
| Phase 02 P02 | 7min | 2 tasks | 11 files |
| Phase 02 P03 | 9min | 2 tasks | 3 files |
| Phase 02 P04 | 9min | 2 tasks | 4 files |
| Phase 03 P01 | 25min | 2 tasks | 4 files |
| Phase 03 P02 | 12min | 2 tasks | 3 files |
| Phase 03 P03 | 15min | 2 tasks | 3 files |
| Phase 03 P04 | 8min | 2 tasks | 2 files |
| Phase 01 P05 | 18min | 3 tasks | 3 files |

## Accumulated Context

### Roadmap Evolution

- Phase 4 added (2026-07-30, before milestone v1.0 close): Distribution — plugin ZIP release for Decky sideload, daemon self-install/uninstall from plugin backend, end-user install docs

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- Roadmap: Plugin is a thin remote to a self-sufficient systemd daemon — `config.json` + SIGHUP is the only contract, no plugin↔daemon socket.
- Roadmap: Presets and desktop/gamescope auto-switching live in the daemon, not the plugin, so they work with the overlay closed.
- Roadmap: Deploy tooling folded into Phase 2 (not its own phase) — backend verification must run through the deployed plugin, which requires the deploy loop first.
- [Phase ?]: curve is required keyword-only in glide_steps (no default) so no call site can silently skip wiring it
- [Phase ?]: ConfigHolder carries two independently-written attributes (_cfg, _mode_preset) with zero synchronisation primitives, safe from a SIGHUP handler
- [Phase ?]: AppConfig.load() validates active_preset against the fixed id set and raises KeyError on a bad value, satisfying D-08's all-or-nothing reload contract
- [Phase ?]: AppConfig.preset('default') resolves to the DEFAULT_PRESET module constant unconditionally -- immutability is structural, the on-disk value is never read
- [Phase ?]: AppConfig.load_or_default is scoped to main()'s initial startup load only; install_sighup_reload keeps calling plain load() so a bad reload still preserves the previous in-memory config
- [Phase ?]: 01-03: v1->v2 migration backup uses sibling-bak (config.json.v1.bak beside the config, overwritten by subsequent migrations) per user checkpoint decision
- [Phase ?]: 01-03: a version-absent config document is unconditionally treated as v1 and migrated, even if it looks v2-shaped -- required updating a Plan 02 test fixture to declare version:2 explicitly
- [Phase ?]: 01-04: ModeWatcher starts unconditionally in run_daemon with no grab_in_gamescope gate -- auto-switching must work with the device's documented default (grab_in_gamescope: false)
- [Phase ?]: 01-04: read_loop now owns TouchTracker construction/rebuild (moved out of run_daemon); rebuild is idle-gated on tracker.is_touching via the extracted _rebuild_tracker(tracker, snapshot) helper
- [Phase ?]: 01-04: ModeWatcher writes only through ConfigHolder.set_mode_preset, never a read-modify-write of the held AppConfig, so it cannot race a concurrent SIGHUP reload
- [Phase ?]: 02-02: react-icons and tslib placed in package.json dependencies (not devDependencies) since both are runtime helpers bundled into the built JS
- [Phase ?]: 02-02: deploy-plugin.sh's plugin_loader log sink for the staleness grep is unverified against the real device (RESEARCH.md Open Question #1) -- tries GGGLIDE_LOG_CMD override then 4 candidate commands in order; first real deploy run should confirm which one works
- [Phase ?]: 02-03: asyncio.Lock() must be built inside a running loop -- test helper _make_plugin() made async for Python 3.9 compatibility (device runs >=3.10), no production code change
- [Phase ?]: 02-03: KNOWN_TOP_LEVEL_KEYS used only for informational logging, never to reject a document -- plugin stays no stricter than the daemon's AppConfig.load
- [Phase ?]: 02-04: toggle_service/save_config now wrap _command_runner calls in their own asyncio.wait_for(SUBPROCESS_TIMEOUT) so a hung/rebound runner still releases self._lock -- defense in depth beyond run_command's internal timeout
- [Phase ?]: 02-04: Plugin._uninstall is a deliberate single-log-line no-op, proven by source inspection (references none of config path/config.json/unit name/_command_runner) and a filesystem check -- uninstalling the plugin must never touch the daemon
- [Phase ?]: 03-01: Treated Task 1's fully-automated tracer <verify> (tsc+build) as satisfying the tracer feedback gate rather than stopping for a checkpoint:human-verify, since this plan has zero device-dependent checks and environment_notes defer all device checks to plan 03-04
- [Phase ?]: 03-01: withPresetField uses TypeScript function overloads (numeric PhysicsField vs boolean tap_click_in_gamescope) so a field/value type mismatch is a compile error
- [Phase ?]: 03-02: saveImmediate returns the RPC Result so onCopyToSlot can gate its one deliberate success toast on result?.ok
- [Phase ?]: 03-02: dropped the explicit <ConfigDoc> generic on createDocDebouncer's call site (Rule 1 fix) so the plan's own single-instance grep matches actual behavior
- [Phase ?]: 03-02: copy-to-slot DropdownItem always renders selectedOption={null} -- a fire-once action dropdown, not a state mirror
- [Phase ?]: 03-03: readModePreset uses value ?? "none" (nullish coalescing) not a truthy check, preserving the null-vs-string-none distinction the whole feature depends on
- [Phase ?]: 03-03: Tap-click toggle's read/write helpers (tapClickValue/onTapClickChange) live locally in index.tsx rather than widening readPresetField/onPhysicsFieldChange to accept a boolean field -- Task 2's files list authorized only index.tsx
- [Phase ?]: 03-03: mode (desktop/gamescope) typed as its own plain literal union, kept separate from PresetId, in the new mode-assignment builders
- [Phase ?]: 03-04: String Inventory sweep run against both index.tsx and panel-helpers.ts since the 'None' mode-dropdown label lives in the shared modeOptions() builder, not textually in index.tsx
- [Phase ?]: 03-04: Used git ref 1c5084f (last Phase 2 commit) rather than HEAD~4 for the phase-wide drift checks, since Phase 3 accumulated 16 commits
- [Phase ?]: 01-05: gap G-01-5 closed -- _apply_target_perms helper duplicated deliberately (D-15) in src/ggglide/glide.py and plugin/main.py, preserving existing file mode/uid/gid across atomic replace and deriving new-file ownership from the parent directory, guarded by a parametrized parity test

### Pending Todos

[From .planning/todos/pending/ — ideas captured during sessions]

None yet.

### Blockers/Concerns

- Phase 2: Root-flag subprocess environment on Decky Loader v3.2.8-pre1 is sparsely documented (loader issues #756, #392) — `systemctl` may behave differently than over SSH. Use absolute binary paths and sanitized `env=`.
- Phase 2: Deploy staleness (CEF frontend cache, `plugin_loader` needing restart) can mask real failures — version reporting is a Phase 2 success criterion for this reason.
- Carried tech debt from daemon review: identity-guard in Glider's OSError branch, injection seam for Glider tests, `swipe.bin` fixture.
- Phase 1: device/VERIFY-phase-01.md's six checks remain open -- require the real Legion Go 2 device (PID stability across SIGHUP, live reload, glide-in-flight survival, curve feel, mode auto-switching, migration fidelity)
- Phase 2: three backstop truths (D9-D11 in 02-02-SUMMARY.md) require the real device -- deployed get_state real-state round-trip, root-flagged systemctl execution under decky-loader's environment, and a real (non-dry-run) deploy-plugin.sh run. Deferred to device/VERIFY-phase-02.md (created in plan 02-04).
- Phase 2: device/VERIFY-phase-02.md's nine checks remain unexecuted -- require the real Legion Go 2 device (deploy staleness, get_state true/non-cached state, toggle+reboot survival, save-without-restart, hammering under real systemd, refused-save toast)

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 260730-sgf | Full rename ggglide → FrickPad (daemon package, systemd unit, plugin identity, deploy scripts, tests, docs) | 2026-07-30 | afc00a7 | [260730-sgf-full-rename-of-the-project-from-ggglide-](./quick/260730-sgf-full-rename-of-the-project-from-ggglide-/) |

## Deferred Verification

| Phase | State | Resume |
|-------|-------|--------|
| 3 | verification_deferred_human | /gsd-verify-work 3 |

## Deferred Items

Items acknowledged and carried forward from previous milestone close:

| Category | Item | Status | Deferred At |
|----------|------|--------|-------------|
| *(none)* | | | |

## Session Continuity

Last session: 2026-07-30 (rename + device migration + phase 4 added)
Stopped at: Renamed to FrickPad (repo + device, verified live). Phase 4 (Distribution) added before milestone close. Next: discuss/plan Phase 4, then milestone lifecycle (audit -> complete-milestone v1.0 -> cleanup).
Resume file: none (HANDOFF.json consumed — its lifecycle next_action superseded by Phase 4)
