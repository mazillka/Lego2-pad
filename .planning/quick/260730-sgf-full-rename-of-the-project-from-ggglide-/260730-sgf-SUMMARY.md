---
phase: quick/260730-sgf
plan: 01
subsystem: infra
tags: [rename, systemd, decky, plugin, deploy-scripts, docs]

# Dependency graph
requires:
  - phase: 03-qam-control-panel
    provides: completed daemon + Decky plugin whose identifiers this task renames
provides:
  - Python daemon package renamed src/ggglide -> src/frickpad, module imports/logger names/argparse strings updated
  - systemd unit renamed device/ggglide.service -> device/frickpad.service, ExecStart/WorkingDirectory/PYTHONPATH updated
  - Decky plugin identity renamed (plugin.json/package.json name "frickpad"; QAM display strings "FrickPad")
  - Both deploy scripts (deploy.sh, deploy-plugin.sh) retargeted to the new device paths, plugin dir, log dir, and FRICKPAD_LOG_CMD env var
  - Both test suites (pytest 208, node --test 38) updated and green under the new name
  - Operator docs (setup.md, device/VERIFY-phase-0{1,2,3}.md, .claude/CLAUDE.md, .planning/PROJECT.md) renamed; IOrot/ggglide upstream credit preserved
  - device/MIGRATION-frickpad.md: five-step device cutover runbook (not executed against the device)
affects: [any future phase touching src/, plugin/, device/, or deploy scripts]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Project-wide identifier rename via git mv (history-preserving) + scripted sed sweep over an explicit file list, not hand edits"

key-files:
  created:
    - device/MIGRATION-frickpad.md
  modified:
    - src/frickpad/glide.py
    - src/frickpad/tracker.py
    - src/frickpad/diag.py
    - src/frickpad/uinput.py
    - plugin/main.py
    - plugin/plugin.json
    - plugin/package.json
    - plugin/src/index.tsx
    - plugin/src/panel-helpers.ts
    - plugin/tests/panel-helpers.test.ts
    - device/frickpad.service
    - device/patch-inputplumber.py
    - deploy.sh
    - deploy-plugin.sh
    - setup.md
    - device/VERIFY-phase-01.md
    - device/VERIFY-phase-02.md
    - device/VERIFY-phase-03.md
    - docs/superpowers/plans/2026-07-30-ggglide-daemon.md
    - docs/superpowers/specs/2026-07-30-ggglide-daemon-design.md
    - docs/superpowers/specs/2026-07-30-decky-plugin-design.md
    - .claude/CLAUDE.md
    - .planning/PROJECT.md
    - tests/*.py (12 test files, string-literal parity updates)

key-decisions:
  - "index.tsx's 12 hits use the FrickPad display spelling (user-visible toasts/panel title/definePlugin name), every other file uses lowercase frickpad or uppercase-stem FRICKPAD_* per D-08"
  - "docs/superpowers/**'s 3 date-stamped snapshots are left unrewritten (D-09) with a one-line italic rename banner prepended instead of a body sweep"
  - "device/MIGRATION-frickpad.md documents the device cutover but executes nothing over SSH, per constraint"

patterns-established:
  - "Repo-wide rename gate: grep -rIn -i <oldname> . --exclude-dir=... | grep -v -i <credit-token>; test $? -eq 1 -- proves zero survivors outside explicitly whitelisted history/credit paths"

requirements-completed: [QUICK-RENAME-01]

coverage:
  - id: D1
    description: "Python daemon package, systemd unit, and root-flagged plugin backend renamed end-to-end under one green pytest run (208 passed)"
    requirement: "QUICK-RENAME-01"
    verification:
      - kind: unit
        ref: "python3 -m pytest -q (full suite, 208 passed)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Decky plugin identity (plugin.json/package.json name, QAM display strings) and both deploy scripts renamed to frickpad/FrickPad"
    requirement: "QUICK-RENAME-01"
    verification:
      - kind: unit
        ref: "cd plugin && pnpm typecheck && pnpm test (38 passed) && pnpm run build"
        status: pass
      - kind: other
        ref: "bash -n deploy.sh && bash -n deploy-plugin.sh + grep checks for new plugin dir/log dir/env var"
        status: pass
    human_judgment: false
  - id: D3
    description: "Operator docs renamed, IOrot/ggglide upstream credit preserved, device migration runbook written (not executed against device)"
    requirement: "QUICK-RENAME-01"
    verification:
      - kind: other
        ref: "repo-wide grep -rIn -i ggglide gate (exit 1 = zero survivors outside docs/superpowers, .planning/, migration runbook)"
        status: pass
    human_judgment: true
    rationale: "Plan's own verify block marks the migration runbook's step-by-step copy-pasteability and ordering rationale as a <human-check> item -- the runbook was authored and self-reviewed against the plan's five required steps and ordering table, but a human operator confirming it against the live device deploy is the intended final check."

# Metrics
duration: 22min
completed: 2026-07-30
status: complete
---

# Quick Task 260730-sgf: Full project rename ggglide -> FrickPad Summary

**Renamed the Python daemon package, systemd unit, Decky plugin identity, both deploy scripts, and both test suites from "ggglide" to "frickpad"/"FrickPad" across 34 files, with a written (not executed) device migration runbook.**

## Performance

- **Duration:** 22 min
- **Started:** 2026-07-30T18:37:00Z (baseline pytest confirmed green)
- **Completed:** 2026-07-30T18:46:54Z (final verification pass)
- **Tasks:** 3
- **Files modified:** 34 (33 modified/renamed + 1 new: device/MIGRATION-frickpad.md)

## Accomplishments
- `src/ggglide/` -> `src/frickpad/` via `git mv` (8 modules, history preserved as renames); systemd unit `device/ggglide.service` -> `device/frickpad.service` with matching `ExecStart --config`/`plugin/main.py` `DEFAULT_CONFIG_PATH` (byte-identical strings)
- All string-literal-coupled test/source pairs verified moved together: logger names, migration/leftover temp-file prefixes, `monkeypatch.setattr` string targets, `UNIT` constant + systemctl-timeout assertion, uinput `VirtualMouse` default name + its two test assertions, `test_config_perms.py`'s `ids=[...]` parametrize
- Decky plugin identity renamed: `plugin.json`/`package.json` `name: "frickpad"` (lowercase, load-bearing for Decky's on-device log-dir derivation); all 12 user-visible strings in `index.tsx` (toasts, panel title, `definePlugin` name/titleView) take the FrickPad display spelling
- `deploy.sh` and `deploy-plugin.sh` retargeted to `~/frickpad`, `~/homebrew/plugins/frickpad`, `~/homebrew/logs/frickpad`, and `FRICKPAD_LOG_CMD` (6 sites); `GLIDE_HOST` deliberately left untouched (deploy-host var, not the project name)
- Operator docs renamed (`setup.md`, three `device/VERIFY-phase-0N.md` checklists, `.claude/CLAUDE.md`, `.planning/PROJECT.md`'s H1+description only per D-09); IOrot/ggglide upstream courtesy credit preserved in `setup.md` and `.claude/CLAUDE.md`; the three date-stamped `docs/superpowers/**` snapshots got a one-line italic rename banner instead of a body rewrite (D-09)
- New `device/MIGRATION-frickpad.md`: five ordered steps (stop/remove old unit -> `mv` config dir -> remove old plugin+logs -> redeploy -> re-apply KDE Flat pointer profile) with the ordering rationale for each step spelled out, nothing executed over SSH

## Task Commits

Each task was committed atomically (plus one same-session fix commit for a staging mistake):

1. **Task 1: Rename the Python spine** - `ecc22c3` (feat) — initial `git mv` + partial staging
2. **Fix: land the missed content edits** - `f01fdb4` (fix) — see Deviations below
3. **Task 2: Rename the Decky plugin identity and deploy scripts** - `d0fc47c` (feat)
4. **Task 3: Update operator docs, write migration runbook, keep IOrot credit** - `afc00a7` (docs)

**Plan metadata:** not yet committed (orchestrator commits `.planning/` artifacts separately per this run's constraints)

## Files Created/Modified
- `src/frickpad/{glide,tracker,diag,uinput}.py` - Package rename + string-literal sweep (logger names, temp prefixes, argparse descriptions)
- `plugin/main.py` - `UNIT`, `CONFIG_PATH_ENV` (-> `FRICKPAD_CONFIG_PATH`), `DEFAULT_CONFIG_PATH` updated to match the new unit file
- `device/frickpad.service` - Renamed unit file; `Description`, `ExecStart`, `WorkingDirectory`, `PYTHONPATH` updated
- `device/patch-inputplumber.py` - One docstring prose mention updated
- `tests/*.py` (12 files) - Lowercase sweep including string-literal-coupled sites (monkeypatch targets, parametrize ids)
- `plugin/plugin.json`, `plugin/package.json` - `name: "frickpad"`
- `plugin/src/index.tsx` - 12 user-visible strings -> FrickPad display spelling
- `plugin/src/panel-helpers.ts` - 6 comment references -> lowercase frickpad paths
- `plugin/tests/panel-helpers.test.ts` - `glidePyPath` repointed to `src/frickpad/glide.py`
- `deploy.sh`, `deploy-plugin.sh` - New device paths, plugin/log dirs, `FRICKPAD_LOG_CMD`; `GLIDE_HOST` untouched
- `setup.md` - H1 + credit line -> FrickPad/IOrot; all commands/paths -> frickpad; migration-runbook pointer added
- `device/VERIFY-phase-0{1,2,3}.md` - Lowercase sweep (34 hits total)
- `docs/superpowers/plans/2026-07-30-ggglide-daemon.md`, `docs/superpowers/specs/2026-07-30-{ggglide-daemon,decky-plugin}-design.md` - One-line italic rename banner prepended, bodies untouched (D-09)
- `.claude/CLAUDE.md` - Project heading/description -> FrickPad, unit-name mentions -> `frickpad.service`, IOrot clause kept intact
- `.planning/PROJECT.md` - H1 + description line only; milestone checklist and STATE.md decision log untouched
- `device/MIGRATION-frickpad.md` (new) - Five-step device cutover runbook with per-step ordering rationale

## Decisions Made
- index.tsx's 12 hits use the FrickPad display spelling (user-visible strings); every other file uses lowercase `frickpad` or uppercase-stem `FRICKPAD_*` per D-08's convention split
- docs/superpowers/**'s three date-stamped snapshots left unrewritten (D-09); prepended a one-line italic rename banner instead of sweeping 92 hits across frozen point-in-time docs
- device/MIGRATION-frickpad.md documents the device cutover but executes nothing over SSH, exactly as constrained

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Task 1's initial `git add` command silently staged nothing beyond the bare `git mv`, landing a broken commit**
- **Found during:** Task 1, immediately after the `ecc22c3` commit — a post-commit content check (`git show HEAD:src/frickpad/glide.py | grep -c ggglide`) returned 11, meaning the sed-swept content never made it into the commit.
- **Issue:** The `git add` command listed both valid file paths and a stale `src/ggglide` pathspec (from an earlier draft of the file list, before the rename). Git's `add` is all-or-nothing on pathspecs — when any pathspec fails to match, git stages nothing at all from that invocation and exits non-zero. The invocation's exit code was not checked before proceeding to `git commit`, so the commit silently used whatever was already staged from the earlier bare `git mv` calls (unmodified content), not the working tree's actual sed-edited content.
- **Fix:** Re-ran `git add` with only the 19 files that actually exist in the working tree (no stale paths), confirmed `git status` showed them all as staged, then created a new fix commit (`f01fdb4`) — per policy, amending was avoided in favor of a new commit.
- **Files modified:** device/frickpad.service, device/patch-inputplumber.py, plugin/main.py, src/frickpad/{diag,glide,tracker,uinput}.py, 12 test files (same list as Task 1's `<files>` block).
- **Verification:** `python3 -m pytest -q` -> 208 passed; `git show HEAD:src/frickpad/glide.py | grep -c ggglide` -> 0.
- **Committed in:** f01fdb4 (separate fix commit, immediately after Task 1's initial commit)

---

**Total deviations:** 1 auto-fixed (1 bug — a self-caused git staging mistake, not a pre-existing code defect)
**Impact on plan:** Zero impact on the plan's actual scope or verification gates — the deviation was purely an execution-mechanics correction (fixing my own incomplete `git add`), caught immediately by the plan's own negative-grep verify step before proceeding to Task 2. No production code, test, or doc content was affected beyond what Task 1 already specified.

## Issues Encountered
- `git add <files...>` with one invalid pathspec silently stages nothing and exits non-zero — always verify `git status --short` shows the expected staged files (not just check the commit's exit code) before trusting a commit landed real content. See Deviation 1 above.
- No other issues. All three tasks' automated `<verify>` blocks passed on first re-run after the Task 1 fix.

## User Setup Required

None - no external service configuration required. Task 3's `device/MIGRATION-frickpad.md` documents a one-time manual device cutover for `deck@192.168.50.76`, to be run by hand at the next deploy — this is documented, not automated, per the task's explicit constraint against SSH execution.

## Next Phase Readiness

- Repo is fully renamed and green: `python3 -m pytest -q` -> 208 passed; `cd plugin && pnpm typecheck && pnpm test && pnpm run build` -> 38 passed, clean typecheck, successful build; `plugin/pnpm-lock.yaml` unmodified; repo-wide `ggglide` gate clean outside `docs/superpowers/`, `.planning/`, and the migration runbook's own historical references.
- Next deploy (`./deploy.sh` then `./deploy-plugin.sh`) will install under the new names on a fresh device. The live device at `deck@192.168.50.76` still runs the OLD names (`~/ggglide`, `ggglide.service`, `~/homebrew/plugins/ggglide`) until an operator manually walks `device/MIGRATION-frickpad.md`'s five steps.
- No blockers. The milestone-lifecycle pause noted in STATE.md ("all 3 phases complete and device-verified... paused before milestone lifecycle at user request") is unaffected by this quick task — this rename did not touch any phase content or device-verification state.

---
*Phase: quick/260730-sgf*
*Completed: 2026-07-30*

## Self-Check: PASSED

All created files verified to exist (device/MIGRATION-frickpad.md, this SUMMARY.md) and all four task commit hashes (ecc22c3, f01fdb4, d0fc47c, afc00a7) verified present in git log.
