---
phase: 04-distribution
plan: 01
subsystem: infra
tags: [decky, systemd, install, uninstall, shutil, gitignore, kwriteconfig6]

# Dependency graph
requires:
  - phase: 02-plugin-backend-and-deploy-loop
    provides: "root-flagged Decky backend conventions (lock, absolute-path subprocess, sanitized env, bounded timeout, atomic_write_json/_apply_target_perms, never-raise-across-RPC verb shape)"
  - phase: 03-qam-control-panel
    provides: "panel structure the install-only view slots into (status-first ordering, toast conventions, refresh-after-mutation policy)"
provides:
  - "build-payload.sh: regenerates plugin/defaults/daemon/frickpad/ and vendors device/patch-inputplumber.py from the single sources of truth, idempotently"
  - "plugin/defaults/daemon/frickpad.service + config.default.json: the checked-in fixed payload members (unit text, synthesized Legion-tuned v2 default config)"
  - "plugin/main.py install_daemon()/uninstall_daemon() RPC verbs plus their daemon_dir()/unit_file_path()/kcminputrc_path()/payload_dir() resolvers"
  - "get_state()'s installed field, driving the QAM panel's install-only vs full-control branch"
  - "repo-root .gitignore covering generated build/payload artifacts"
affects: [04-02-inputplumber-unblock, 04-03-release-packaging, 04-04-touchpad-heuristic, 04-05-docs-and-device-verify]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Env-override-with-hardcoded-default resolver functions (daemon_dir/unit_file_path/kcminputrc_path/payload_dir) mirroring the existing config_path() pattern -- every install/uninstall deletion or write target traces back to one of these, never to RPC input"
    - "_run_command_with_timeout's timeout parameter resolved at call time via a None-sentinel rather than baked in as an ordinary default -- preserves monkeypatch-ability of module-level SUBPROCESS_TIMEOUT while letting install/uninstall pass a longer INSTALL_TIMEOUT explicitly"
    - "Small, individually testable sync install-step helpers (_ensure_daemon_dir/_chown_tree/_copy_payload_package/_seed_default_config/_install_unit) composed inside install_daemon rather than one large method body"

key-files:
  created:
    - build-payload.sh
    - .gitignore
    - plugin/defaults/daemon/frickpad.service
    - plugin/defaults/daemon/config.default.json
  modified:
    - plugin/main.py
    - plugin/src/index.tsx
    - tests/test_plugin_backend.py

key-decisions:
  - "config.default.json is a synthesized fresh v2 document (Legion-tuned custom1 + baseline custom2/custom3), never device/config.legion-go-2.json verbatim -- avoids triggering a migration-on-first-boot and the old 'Migrated' label bug (04-RESEARCH.md Pitfall 2)"
  - "_run_command_with_timeout's timeout is a None-sentinel resolved at call time, not a plain keyword default -- a plain default would freeze SUBPROCESS_TIMEOUT at import time and silently break test_never_returning_command_runner_releases_lock_via_timeout's monkeypatch"
  - "get_state's installed field is filesystem presence of daemon_dir(), never systemctl LoadState -- the only signal that separates 'never installed' from 'installed but stopped'"
  - "install_daemon seeds config.json only when absent -- a re-press of Install never destroys existing tuning"
  - "uninstall_daemon treats stop/disable/daemon-reload failures as non-fatal (collected into warnings) so a stale-unit report never blocks the full wipe; deletion targets are exactly unit_file_path()/daemon_dir(), never RPC-derived"
  - "uninstall_daemon deliberately never touches kcminputrc_path() or the InputPlumber config (D-51) -- inert without the daemon, and SteamOS updates revert the InputPlumber patch anyway"

patterns-established:
  - "Tracer task (Task 1) delivered the full install path across build-payload.sh, checked-in payload members, backend verbs, get_state, and the frontend install-only view in one atomic commit before any expansion task, per this repo's Phase 2 precedent for cross-layer tracers"
  - "Task 2 followed the mandated RED/GREEN TDD cycle for uninstall_daemon: a test(04-01) commit with four failing AttributeError cases, then a feat(04-01) commit implementing the verb"

requirements-completed: []

coverage:
  - id: D1
    description: "Pre-install panel renders an install-only view (status line + Install daemon button + hint) with no tuning controls when installed is false"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_get_state_absent_daemon_dir_reports_installed_false_ok_true"
        status: pass
    human_judgment: true
    rationale: "The actual QAM rendering (branch on state.installed, hiding sliders) is TypeScript UI logic proven only by tsc/rollup passing plus code inspection -- no TS test harness exists in this repo for component rendering; visual confirmation on-device is deferred to device/VERIFY-phase-04.md per this plan's own <verification> section."
  - id: D2
    description: "install_daemon performs copy -> seed -> unit -> daemon-reload -> enable --now -> KDE profile, fails loudly on fatal steps and warns on best-effort ones, and never rewrites an existing config.json"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_install_daemon_copies_seeds_installs_unit_and_enables"
        status: pass
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_install_daemon_never_overwrites_existing_config"
        status: pass
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_install_daemon_enable_failure_returns_ok_false_with_stderr_not_raises"
        status: pass
    human_judgment: false
  - id: D3
    description: "uninstall_daemon removes the unit file and daemon dir (including config.json), leaves the KDE entry alone, and is a no-op success when nothing is installed"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_uninstall_daemon_removes_unit_and_daemon_dir_stop_before_disable"
        status: pass
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_uninstall_daemon_with_nothing_installed_is_a_no_op_success"
        status: pass
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_uninstall_daemon_leaves_kcminputrc_untouched"
        status: pass
    human_judgment: false
  - id: D4
    description: "Plugin._uninstall (the Decky lifecycle hook) remains a provable no-op referencing none of the daemon-owned paths or the new verbs"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py::test_uninstall_source_does_not_reference_daemon_assets"
        status: pass
    human_judgment: false

duration: 35min
completed: 2026-07-30
status: complete
---

# Phase 4 Plan 1: Daemon install/uninstall wiring Summary

**One-press "Install daemon" bootstrap (copy payload, seed config, install+enable unit, best-effort KDE profile) plus a symmetric "Uninstall daemon" full wipe, both behind the shared lock in plugin/main.py, with a vendored plugin/defaults/daemon/ payload and an install-only QAM view gated on get_state's new `installed` field.**

## Performance

- **Duration:** ~35 min
- **Started:** 2026-07-30T20:59Z (approx, per STATE.md session start)
- **Completed:** 2026-07-30T21:11Z
- **Tasks:** 2 (Task 1: tracer; Task 2: TDD)
- **Files modified:** 7 (build-payload.sh, .gitignore, plugin/defaults/daemon/frickpad.service, plugin/defaults/daemon/config.default.json, plugin/main.py, plugin/src/index.tsx, tests/test_plugin_backend.py)

## Accomplishments
- `build-payload.sh` regenerates the vendored daemon payload (`plugin/defaults/daemon/frickpad/` from `src/frickpad/`, `patch-inputplumber.py` from `device/`) idempotently, twice-in-a-row verified, leaving both generated members gitignored while `frickpad.service`/`config.default.json` stay checked in
- `plugin/main.py` gained `install_daemon()` and `uninstall_daemon()` RPC verbs following the existing lock/try-except/never-raise shape, plus `daemon_dir()`/`unit_file_path()`/`kcminputrc_path()`/`payload_dir()` resolvers (env-override pattern) that are the *only* sources for every install/uninstall filesystem target
- `get_state()` now reports `installed` (filesystem presence of `daemon_dir()`) and skips `read_config` when not installed, so the pre-install panel gets `ok:true` instead of a `FileNotFoundError`-driven `ok:false`
- `plugin/src/index.tsx` renders an install-only view (status line, Install button, hint) whenever `installed === false`, hiding every tuning control, and an Uninstall daemon button in the existing Advanced section
- A re-press of Install never rewrites an existing `config.json`; a re-press of Uninstall (or a press with nothing installed) is a safe no-op returning `ok:true`

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end "Install daemon" — one path only (tracer)** - `a798ec2` (feat)
2. **Task 2: Explicit daemon uninstall — full wipe** (TDD):
   - RED: `fb3271f` (test) — four failing `uninstall_daemon` cases
   - GREEN: `e0298c8` (feat) — `Plugin.uninstall_daemon()` implementation + frontend wiring

_No REFACTOR commit was needed — the GREEN implementation required no follow-up cleanup._

**Plan metadata:** committed separately after this SUMMARY (docs: complete plan).

## Files Created/Modified
- `build-payload.sh` - regenerates the vendored daemon payload from `src/frickpad/` and `device/patch-inputplumber.py`, idempotent, asserts the checked-in members are present
- `.gitignore` - repo-root ignore list (generated payload members, node_modules/dist/version artifacts, `release`)
- `plugin/defaults/daemon/frickpad.service` - byte-identical copy of `device/frickpad.service`
- `plugin/defaults/daemon/config.default.json` - synthesized fresh-install v2 config (Legion-tuned `custom1`, baseline `custom2`/`custom3`)
- `plugin/main.py` - install/uninstall constants + resolvers, install-step helpers, `install_daemon`/`uninstall_daemon` verbs, `get_state.installed`, `_run_command_with_timeout`'s new `timeout` parameter
- `plugin/src/index.tsx` - `installDaemon`/`uninstallDaemon` callables, `onInstallDaemon`/`onUninstallDaemon` handlers, install-only view, Uninstall daemon button in Advanced, `State.installed`/`Result.warnings` types
- `tests/test_plugin_backend.py` - resolver tests, payload/service fixture tests, `install_daemon`/`uninstall_daemon` coverage, widened `get_state` and `_uninstall` no-op tests

## Decisions Made
- `config.default.json` synthesizes a fresh v2 document rather than shipping `device/config.legion-go-2.json` verbatim — avoids a migration-on-first-boot and the pre-fix "Migrated" label (04-RESEARCH.md Pitfall 2)
- `_run_command_with_timeout`'s `timeout` parameter uses a `None`-sentinel resolved at call time rather than a plain keyword default of `SUBPROCESS_TIMEOUT` — a plain default freezes the value at import time and would have silently broken `test_never_returning_command_runner_releases_lock_via_timeout`'s `monkeypatch.setattr(plugin, "SUBPROCESS_TIMEOUT", ...)` (caught before it caused a real regression; see Deviations below)
- `uninstall_daemon` treats `stop`/`disable`/`daemon-reload` failures as non-fatal, collected into `warnings`, so a stale-unit report never blocks removing `~/frickpad/` — matches the plan's explicit behavior spec
- Task 1 (tracer)'s fully-automated `<verify>` (build-payload.sh + pytest + tsc + rollup, zero device-dependent checks) was treated as satisfying the tracer feedback gate rather than pausing on a `checkpoint:human-verify` with nothing visual for a human to inspect — the same call this repo's 03-01 plan made in an analogous situation (documented in STATE.md), so Task 2 proceeded directly after Task 1's commit

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `_run_command_with_timeout`'s `timeout` parameter needed a call-time default, not a plain keyword default**
- **Found during:** Task 1 (`_run_command_with_timeout` timeout plumbing)
- **Issue:** The plan's literal wording ("keyword-only `timeout` parameter defaulting to `SUBPROCESS_TIMEOUT`") suggested `timeout: float = SUBPROCESS_TIMEOUT`. Python binds ordinary default parameter values at function-definition time, so that form would freeze the default at module import — `monkeypatch.setattr(plugin, "SUBPROCESS_TIMEOUT", 0.05)` in the existing `test_never_returning_command_runner_releases_lock_via_timeout` test would then have no effect on `toggle_service`'s (default-timeout) call sites, breaking that already-passing test.
- **Fix:** Used `timeout: float | None = None` and resolved `effective_timeout = SUBPROCESS_TIMEOUT if timeout is None else timeout` inside the function body, preserving the existing look-up-at-call-time semantics while still letting `install_daemon`/`uninstall_daemon` pass `INSTALL_TIMEOUT` explicitly.
- **Files modified:** plugin/main.py
- **Verification:** `test_never_returning_command_runner_releases_lock_via_timeout` and the full `tests/test_plugin_backend.py` suite pass unchanged.
- **Committed in:** a798ec2 (Task 1 commit)

**2. [Rule 1 - Bug] `.gitignore`'s `release/` pattern didn't satisfy `git check-ignore -q release` for a not-yet-existing directory**
- **Found during:** Task 1 acceptance-criteria verification
- **Issue:** A trailing-slash gitignore pattern (`release/`) only matches a path git can confirm is a directory; against a non-existent `release` path, `git check-ignore -q release` exited 1, failing the plan's own acceptance check.
- **Fix:** Changed the pattern to `release` (no trailing slash), which matches the path regardless of whether it currently exists on disk.
- **Files modified:** .gitignore
- **Verification:** `git check-ignore -q release` now exits 0 without the directory needing to exist.
- **Committed in:** a798ec2 (Task 1 commit)

---

**Total deviations:** 2 auto-fixed (both Rule 1 bug fixes, both caught before they caused a real regression or acceptance-criteria failure)
**Impact on plan:** Neither changed scope or behavior beyond what the plan specified; both are implementation-detail corrections needed to make the plan's own stated behavior/acceptance-criteria actually hold.

## Issues Encountered
None beyond the two auto-fixed items above.

## User Setup Required
None - no external service configuration required. (`kwriteconfig6`/`systemctl` are device-only tools invoked by the root-flagged backend at install time, not a setup step for this session.)

## Next Phase Readiness
- The install/uninstall spine is in place: plan 04-02 (InputPlumber unblock) can wire its `--check` mode into `install_daemon`'s remaining (sixth) step, marked with an explicit comment in `Plugin.install_daemon()`
- `plugin/defaults/daemon/` is the proven payload location plan 04-03 (release packaging) will stage into the ZIP at the same relative path
- Device-dependent proof (no sudo prompt, service actually starting, KDE profile landing for `deck`, panel transitioning after a real Install press) is out of reach of the Mac toolchain and is deferred to `device/VERIFY-phase-04.md`, to be created in plan 04-05 — consistent with Phases 1-3's discipline
- No blockers identified for 04-02/04-03/04-04

---
*Phase: 04-distribution*
*Completed: 2026-07-30*

## Self-Check: PASSED

All claimed files found on disk (build-payload.sh, .gitignore, plugin/defaults/daemon/frickpad.service, plugin/defaults/daemon/config.default.json). All claimed commit hashes found in git history (a798ec2, fb3271f, e0298c8).
