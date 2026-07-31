---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
status: Awaiting next milestone
stopped_at: Completed 04-05-PLAN.md
last_updated: "2026-07-31T07:26:24.597Z"
last_activity: 2026-07-31
last_activity_desc: Milestone v1.0 completed and archived
progress:
  total_phases: 4
  completed_phases: 4
  total_plans: 18
  completed_plans: 18
  percent: 100
current_phase: 04
current_phase_name: distribution
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-07-30)

**Core value:** A touchpad flick feels predictable and repeatable — inertia physics works in desktop and Game Mode and is tunable from the device itself, no SSH.
**Current focus:** Phase 04 — distribution

## Current Position

Phase: Milestone v1.0 complete
Plan: —
Status: Awaiting next milestone
Last activity: 2026-07-31 - Completed quick task 260731-d9y: README.md landing page

## Performance Metrics

**Velocity:**

- Total plans completed: 18
- Average duration: -
- Total execution time: -

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 1 | 5 | - | - |
| 2 | 4 | - | - |
| 3 | 4 | - | - |
| 04 | 5 | - | - |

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
| Phase 04 P01 | 35min | 2 tasks | 7 files |
| Phase 04 P04 | 15min | 2 tasks | 5 files |
| Phase 04 P02 | 8min | 2 tasks | 5 files |
| Phase 04 P03 | 22min | 2 tasks | 5 files |
| Phase 04 P05 | 12min | 2 tasks | 3 files |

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
- [Phase ?]: 04-01: config.default.json synthesizes a fresh v2 document rather than shipping device/config.legion-go-2.json verbatim -- avoids migration-on-first-boot and the pre-fix Migrated label
- [Phase ?]: 04-01: _run_command_with_timeout's timeout uses a None-sentinel resolved at call time, not a plain keyword default -- preserves monkeypatch-ability of module-level SUBPROCESS_TIMEOUT
- [Phase ?]: 04-01: get_state.installed is filesystem presence of daemon_dir(), never systemctl LoadState -- the only signal separating never-installed from installed-but-stopped
- [Phase ?]: 04-01: uninstall_daemon treats stop/disable/daemon-reload failures as non-fatal (collected into warnings) so a stale-unit report never blocks the full wipe; deliberately never touches kcminputrc_path() or the InputPlumber config (D-51)
- [Phase ?]: 04-04: touchpad_preference checks the winning token before any deprioritized token, so a hypothetical name containing both still ranks best
- [Phase ?]: 04-04: find_touchpad replaces its best candidate only on a strictly better rank, preserving first-in-scan-order as the tie-break instead of re-sorting by path string
- [Phase ?]: 04-04: migrated custom1 label reads _SLOT_LABELS["custom1"] directly rather than a second hardcoded literal, so the two values can never drift
- [Phase ?]: 04-02: compute_patch(src) pure helper shared by --check dry-run and the write path so the InputPlumber regex exists in exactly one file
- [Phase ?]: 04-02: _run_inputplumber_patch is the single call site for both install_daemon's best-effort sixth step and fix_touchpad's whole body -- install and repair paths can never diverge
- [Phase ?]: 04-02: fix_touchpad reports a patch failure as ok:false/error (not a warning like install_daemon) since a repair action's outcome is exactly what the user asked about
- [Phase ?]: 04-02: get_state.touchpad_blocked is computed unconditionally, independent of installed, so the Fix touchpad banner renders in both panel views
- [Phase ?]: 04-03: package-release.sh stages into a repo-root .release-stage/FrickPad/ directory (removed/recreated each run, cleaned via an EXIT trap) rather than a system tmp dir
- [Phase ?]: 04-03: frickpad.zip.sha256 is generated from the repo root with the archive's repo-relative path, so shasum -c verifies correctly when run from the repo root
- [Phase ?]: 04-03: deploy-plugin.sh's build-payload.sh call added before RSYNC_ARGS construction; plugin/defaults added as a sixth RSYNC_ARGS entry, never a second rsync invocation
- [Phase ?]: 04-03: release.yml adds actions/setup-python@v5 (not in the plan's required-pin list) to pin the pytest interpreter version, alongside the six required pinned actions
- [Phase ?]: 04-05: device_filter has no panel control this milestone -- INSTALL.md documents it as a manual config.json edit plus a service toggle/reload, not a panel workflow
- [Phase ?]: 04-05: device/VERIFY-phase-04.md distinguishes the real sideload's capitalized ~/homebrew/plugins/FrickPad/ directory from deploy-plugin.sh's lowercase frickpad/ dev-deploy directory -- only Check 1 exercises the former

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
- Phase 4: device/VERIFY-phase-04.md's thirteen checks remain unexecuted -- require the real Legion Go 2 device (real ZIP sideload, one-press install effects, no-password confirmation, blocked-touchpad repair, D-59 live label, full-wipe uninstall, plugin-removal-is-harmless, KDE flat profile, cold end-to-end run)

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 260730-sgf | Full rename ggglide → FrickPad (daemon package, systemd unit, plugin identity, deploy scripts, tests, docs) | 2026-07-30 | afc00a7 | [260730-sgf-full-rename-of-the-project-from-ggglide-](./quick/260730-sgf-full-rename-of-the-project-from-ggglide-/) |
| 260731-d9y | Short README.md landing page (what/why/features/manual, links INSTALL.md) | 2026-07-31 | eaa9723 | [260731-d9y-write-a-short-readme-md-for-the-github-r](./quick/260731-d9y-write-a-short-readme-md-for-the-github-r/) |

## Deferred Verification

| Phase | State | Resume |
|-------|-------|--------|

## Deferred Items

Items acknowledged and deferred at milestone close:

| Category | Item | Status | Deferred At |
|----------|------|--------|-------------|
| uat_gap | 04-UAT.md test 3 (sentinel-config check) skipped — not executable as written (checklist sequencing defect); never-clobber property covered by unit tests | documented N/A | 2026-07-31 |

## Session Continuity

Last session: 2026-07-30T21:44:47.191Z
Stopped at: Completed 04-05-PLAN.md
Resume file: None

## Operator Next Steps

- Start the next milestone with /gsd-new-milestone
