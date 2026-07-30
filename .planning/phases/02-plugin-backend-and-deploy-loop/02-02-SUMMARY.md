---
phase: 02-plugin-backend-and-deploy-loop
plan: 02
subsystem: infra
tags: [decky, decky-api, decky-ui, rollup, pnpm, asyncio, systemd, root-plugin]

requires:
  - phase: 02-plugin-backend-and-deploy-loop
    provides: "02-01: npm package legitimacy gate approval for @decky/ui, @decky/rollup, typescript, rollup"
  - phase: 01-daemon-config-foundation
    provides: "config.json v2 schema (AppConfig/Preset/PRESET_IDS/DEFAULT_PRESET), SIGHUP reload contract"
provides:
  - "plugin/ tree: Decky manifest, frontend build, get_state RPC verb, minimal QAM smoke panel"
  - "deploy-plugin.sh: one-command build/rsync/restart/staleness-check deploy loop"
  - "version stamping: version.txt + src/version.ts agree on one build string"
  - "pytest coverage of every decky-free pure function in plugin/main.py"
affects: [02-03, 02-04]

tech-stack:
  added: ["@decky/api ^1.1.3", "@decky/ui ^4.11.0", "@decky/rollup ^1.0.2", "rollup ^4.53.3", "typescript ^5.6.2", "react-icons ^5.3.0", "tslib ^2.7.0"]
  patterns:
    - "asyncio.create_subprocess_exec with absolute path + sanitized env + asyncio.wait_for timeout for all systemctl calls"
    - "never-raise-across-RPC: every verb wraps its body in try/except and returns {ok, ...} or {ok: false, error}"
    - "decky-free pure functions vs thin decky-touching Plugin class, so pytest can exercise backend logic without the loader"
    - "prebuild version stamp (pnpm auto-runs before build) so JS bundle and version.txt can never disagree"

key-files:
  created:
    - plugin/plugin.json
    - plugin/package.json
    - plugin/tsconfig.json
    - plugin/rollup.config.js
    - plugin/.gitignore
    - plugin/scripts/stamp-version.mjs
    - plugin/main.py
    - plugin/src/index.tsx
    - deploy-plugin.sh
    - tests/test_plugin_backend.py
  modified:
    - pytest.ini

key-decisions:
  - "react-icons and tslib placed in package.json dependencies (not devDependencies) since both are runtime helpers bundled into the built JS, not type-only dev tooling"
  - "Removed the literal string 'shell=True' from a main.py docstring (reworded to 'no shell interpretation ever enabled') because the acceptance criteria's zero-count grep for that exact string would otherwise false-positive on the comment"

patterns-established:
  - "Pattern: RPC verb contract -- every Plugin method returns {ok: true, ...} or {ok: false, error: str}, never raises across the decky-loader RPC boundary (D-13)"
  - "Pattern: constants-sync guard -- a dedicated pytest test asserts plugin/main.py's PRESET_IDS/DEFAULT_PRESET equal src/ggglide/glide.py's, catching drift between the two duplicated copies"

requirements-completed: [BCK-01, BCK-02, BCK-05, DPL-01, DPL-02]

coverage:
  - id: D1
    description: "get_state RPC name matches character-for-character between src/index.tsx's callable() and main.py's async def get_state"
    requirement: "BCK-01"
    verification:
      - kind: other
        ref: "grep -c 'callable<\\[\\], State>(\"get_state\")' plugin/src/index.tsx && grep -c 'async def get_state' plugin/main.py"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every decky-free pure function (parse_show_output, service_state_from_props, read_config, config_path, read_version, run_command, and the daemon-constant sync guard) is covered by pytest"
    requirement: "BCK-05"
    verification:
      - kind: unit
        ref: "tests/test_plugin_backend.py (24 tests)"
        status: pass
    human_judgment: false
  - id: D3
    description: "plugin/main.py contains no synchronous subprocess call and no shell-interpreted command; every systemctl call uses the absolute /usr/bin/systemctl path"
    requirement: "BCK-05"
    verification:
      - kind: other
        ref: "grep -c 'shell=True' plugin/main.py == 0, grep -c 'subprocess\\.run' plugin/main.py == 0, grep -c '/usr/bin/systemctl' plugin/main.py == 1"
        status: pass
    human_judgment: false
  - id: D4
    description: "Version string built on the Mac (package.json version + git short SHA, dirty-build UTC suffix) is readable identically by version.txt and src/version.ts, matching the locked format regex"
    requirement: "DPL-02"
    verification:
      - kind: other
        ref: "node -e version-agreement-and-regex-check (plan Task 1 <verify>)"
        status: pass
    human_judgment: false
  - id: D5
    description: "plugin.json carries flags:[\"root\"] and api_version:1; package.json carries type:\"module\" and no react/react-dom runtime dependency"
    requirement: "BCK-01"
    verification:
      - kind: other
        ref: "node -e plugin.json/package.json field checks (plan Task 1 <verify>)"
        status: pass
    human_judgment: false
  - id: D6
    description: "pnpm install && pnpm run build produces dist/index.js, version.txt, and src/version.ts on the Mac"
    requirement: "BCK-01"
    verification:
      - kind: other
        ref: "cd plugin && pnpm install && pnpm run build && test -f dist/index.js"
        status: pass
    human_judgment: false
  - id: D7
    description: "deploy-plugin.sh --dry-run builds and prints every remote command (mkdir, curated rsync list, plugin_loader restart) without contacting the device, and exits zero"
    requirement: "DPL-01"
    verification:
      - kind: other
        ref: "bash -n deploy-plugin.sh && ./deploy-plugin.sh --dry-run"
        status: pass
    human_judgment: false
  - id: D8
    description: "deploy-plugin.sh has exactly three terminal staleness verdicts (match/mismatch/not-found), only match exits zero, and 'not deployed' is never reported as success"
    requirement: "DPL-02"
    verification:
      - kind: other
        ref: "code review of deploy-plugin.sh's staleness-check branch (match: exit 0; mismatch: exit 1; not-found: exit 1)"
        status: pass
    human_judgment: false
  - id: D9
    description: "On the deployed plugin, the QAM's refresh button shows the real MainPID that `systemctl show -p MainPID ggglide` reports over SSH, and stopping ggglide.service via SSH flips the panel to inactive on the next refresh (BCK-02 backstop truth)"
    requirement: "BCK-02"
    verification: []
    human_judgment: true
    rationale: "Requires the physical device (deck@192.168.50.76), which was not reachable during this execution per the orchestrator's environment_notes. Deferred to device/VERIFY-phase-02.md, created in plan 02-04, as checks 2 and 3."
  - id: D10
    description: "The deployed root-flagged plugin backend actually executes /usr/bin/systemctl under decky-loader's process environment on loader v3.2.8-pre1 (RESEARCH.md Pitfall 2 -- invisible to SSH-only testing)"
    requirement: "BCK-01"
    verification: []
    human_judgment: true
    rationale: "This is a device-environment-specific risk (root-flag subprocess environment quirks) that cannot be reproduced on the Mac. Requires a real deploy-plugin.sh run against the device. Deferred to device/VERIFY-phase-02.md, created in plan 02-04."
  - id: D11
    description: "A real (non-dry-run) deploy-plugin.sh run against the device prompts for sudo, reports DEPLOYED == BUILT, and a second run after editing plugin/src/ reports a different version, proving plugin_loader actually reloaded rather than serving a cached bundle"
    requirement: "DPL-01"
    verification: []
    human_judgment: true
    rationale: "Requires live SSH/rsync access to deck@192.168.50.76, unreachable during this execution. Deferred to device/VERIFY-phase-02.md check 1, created in plan 02-04."

duration: 7min
completed: 2026-07-30
status: complete
---

# Phase 2 Plan 2: Backend get_state RPC + deploy loop Summary

**End-to-end `get_state` tracer slice -- root-flagged Decky plugin reads real systemd state and config.json through async, timed-out, absolute-path subprocess calls, plus a one-command deploy loop with a mechanized DEPLOYED-vs-BUILT staleness verdict**

## Performance

- **Duration:** 7 min
- **Started:** 2026-07-30T13:21:27Z
- **Completed:** 2026-07-30T13:26:12Z
- **Tasks:** 2
- **Files modified:** 11 (10 created, 1 modified)

## Accomplishments
- Scaffolded `plugin/` as a CLAUDE.md-locked Decky frontend workspace (`@decky/api`, `@decky/ui`, `@decky/rollup`, root flag + `api_version: 1`) that builds clean with `pnpm install && pnpm run build`
- Implemented `plugin/main.py`'s `get_state` RPC verb: reads real systemd status (`systemctl show -p ActiveState,SubState,UnitFileState,MainPID`) and the live `config.json` fresh on every call, never caches, never raises across the RPC boundary
- Built the zero-dependency `stamp-version.mjs` prebuild step so the JS bundle (`src/version.ts`) and the Python backend (`version.txt`) always agree on one build string, including a UTC-timestamped dirty-build suffix so two consecutive dirty builds never collide
- Wrote `deploy-plugin.sh`: build, curated rsync, `plugin_loader` restart, and a staleness check that tries an operator override then four candidate log commands, distinguishing "not deployed" from "not working" (`--dry-run` verified end to end on the Mac with the device unreachable)
- 24 new pytest tests (150/150 total, no regressions) covering every decky-free pure function plus a daemon-constant sync guard

## Task Commits

Each task was committed atomically (Task 1 is `tdd="true"`, so RED and GREEN land as separate commits, followed by the frontend scaffold that completes the same tracer task):

1. **Task 1 (RED): failing tests for plugin backend pure functions** - `e7e88f9` (test)
2. **Task 1 (GREEN): implement plugin/main.py get_state RPC verb** - `1e7d449` (feat)
3. **Task 1 (frontend scaffold): Decky plugin frontend workspace + build loop** - `297b551` (feat)
4. **Task 2: deploy-plugin.sh one-command build/deploy/staleness loop** - `1c38e94` (feat)

**Plan metadata:** _pending — added by the final metadata commit step below_

## Files Created/Modified
- `plugin/plugin.json` - Decky manifest: `name`, `flags: ["root"]`, `api_version: 1`, `publish` metadata
- `plugin/package.json` - `type: "module"`, locked dependency set, `prebuild`/`build`/`watch` scripts
- `plugin/tsconfig.json` - ES2020/ESNext/react-jsx/strict/bundler resolution
- `plugin/rollup.config.js` - two-line `@decky/rollup` preset
- `plugin/.gitignore` - ignores `node_modules`, `dist`, and the two generated version files
- `plugin/scripts/stamp-version.mjs` - zero-dependency prebuild step writing `version.txt` + `src/version.ts`
- `plugin/main.py` - `Plugin` class (`_main`, `_unload`, `get_state`) plus decky-free pure functions and async subprocess helpers
- `plugin/src/index.tsx` - minimal QAM smoke panel invoking `get_state` via `callable<[], State>("get_state")`
- `deploy-plugin.sh` - one-command build/rsync/restart/staleness-check deploy loop, beside the untouched daemon `deploy.sh`
- `tests/test_plugin_backend.py` - 24 pytest tests over every decky-free function
- `pytest.ini` - `pythonpath` extended from `src` to `src plugin` so `import main` resolves in tests

## Decisions Made
- Placed `react-icons` and `tslib` in `package.json`'s `dependencies` (not `devDependencies`): both are bundled at runtime into the compiled JS (an icon component and the TS interop helper), unlike `@types/react`/`@types/react-dom` which are type-only. CLAUDE.md's Supporting Libraries table doesn't split dependencies/devDependencies explicitly; this follows the standard decky-plugin-template convention.
- Reworded a `main.py` docstring away from the literal substring `shell=True` (kept the meaning -- "no shell interpretation ever enabled") because the plan's own acceptance-criteria grep for that exact string would otherwise false-positive on the comment itself, not on any actual `shell=True` usage.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Removed literal "shell=True" substring from a docstring comment**
- **Found during:** Task 1, running the plan's automated `<verify>` grep checks
- **Issue:** `run_command`'s docstring originally said "never shell=True", which caused `grep -c 'shell=True' plugin/main.py` to report 1 instead of the required 0 -- a false positive from prose, not actual insecure usage
- **Fix:** Reworded the docstring to "no shell interpretation ever enabled", preserving the documented guarantee without the literal string
- **Files modified:** plugin/main.py
- **Verification:** `grep -c 'shell=True' plugin/main.py` now returns 0; full pytest suite still 150/150
- **Committed in:** 1e7d449 (Task 1 GREEN commit)

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** Cosmetic docstring wording fix required to satisfy the plan's own acceptance criteria. No behavior change, no scope creep.

## Issues Encountered
None beyond the docstring wording fix above.

## Device Verification Deferred

Per the orchestrator's environment_notes, the device (`deck@192.168.50.76`) was not confirmed reachable during this execution. Every acceptance criterion verifiable on the Mac passed (pytest, `pnpm run build`, `deploy-plugin.sh --dry-run`, all greps). Three items require the real device and are recorded as pending in coverage D9-D11 above, to be exercised via `device/VERIFY-phase-02.md` once that checklist is created in plan 02-04:
1. QAM panel's `get_state` shows the real `MainPID`; stopping the service over SSH flips the panel to inactive on refresh.
2. The deployed root-flagged backend actually executes `/usr/bin/systemctl` under decky-loader's real process environment (RESEARCH.md Pitfall 2).
3. A real (non-dry-run) `deploy-plugin.sh` run reports `DEPLOYED == BUILT`, and a second run after a `src/` edit reports a different version, proving the loader reloaded rather than serving a cached bundle.

This matches the plan's own design -- Task 1's `<verify>` explicitly defers its `<human-check>` to "device/VERIFY-phase-02.md (created in plan 02-04)".

## User Setup Required

None - no external service configuration required. The device itself (SSH key, sudo password) was already set up in Phase 1's setup.md.

## Next Phase Readiness

- The `get_state` tracer slice is proven end-to-end on the Mac side; `toggle_service` and `save_config` (plan 02-03) can now be added to the same `Plugin` class and `deploy-plugin.sh` skeleton without changing their shape.
- `deploy-plugin.sh`'s staleness-check candidate log commands are unverified against the real `plugin_loader` log sink (RESEARCH.md Open Question #1) -- the first on-device deploy run should confirm which candidate (or `GGGLIDE_LOG_CMD` override) actually finds the `version=` line, and that finding should be folded into plan 02-04's device checklist.
- Three backstop truths (D9-D11) remain open pending device access; nothing in this plan's scope blocks plan 02-03 from proceeding on the Mac.

---
*Phase: 02-plugin-backend-and-deploy-loop*
*Completed: 2026-07-30*

## Self-Check: PASSED

All 11 files created/modified in this plan verified present on disk; all 4 task commit hashes (`e7e88f9`, `1e7d449`, `297b551`, `1c38e94`) verified present in git history.
