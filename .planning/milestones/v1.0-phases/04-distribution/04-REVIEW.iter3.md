---
phase: 04-distribution
reviewed: 2026-07-30T22:02:49Z
depth: standard
files_reviewed: 19
files_reviewed_list:
  - build-payload.sh
  - package-release.sh
  - deploy-plugin.sh
  - .github/workflows/release.yml
  - device/patch-inputplumber.py
  - device/VERIFY-phase-04.md
  - plugin/defaults/daemon/config.default.json
  - plugin/defaults/daemon/frickpad.service
  - plugin/main.py
  - plugin/plugin.json
  - plugin/scripts/stamp-version.mjs
  - plugin/src/index.tsx
  - src/frickpad/evdev.py
  - src/frickpad/glide.py
  - tests/test_config_perms.py
  - tests/test_evdev.py
  - tests/test_migration.py
  - tests/test_patch_inputplumber.py
  - tests/test_plugin_backend.py
findings:
  critical: 0
  warning: 1
  info: 3
  total: 4
status: issues_found
---

# Phase 04: Code Review Report (auto-fix iteration 2 re-review)

**Reviewed:** 2026-07-30T22:02:49Z
**Depth:** standard
**Files Reviewed:** 19
**Status:** issues_found

## Summary

This is a re-review of the 04-distribution phase after auto-fix commits `cc1908b`, `b3740fc`, `bd8577f`, `a7278d6` addressed the 4 warnings from the prior review (`ad3d8c5` / `04-REVIEW.md`). Scope for this pass: verify each fix is correct and complete, check for regressions, and re-surface the 3 out-of-scope Info items as carried-forward only. Full test suite (`pytest tests/ -q`) passes: 267 passed, 0 failed.

**WR-01 (subprocess timeout race), WR-02 (`eval`'d `$HOST` in `deploy-plugin.sh`), and WR-03 (`copytree` leaving stale daemon files)** are all verified fully and correctly fixed, with no regressions:

- **WR-01**: `_run_command_with_timeout`'s outer `asyncio.wait_for` deadline is now `effective_timeout + 1` (strictly larger than the timeout handed to `_command_runner`), so the real `run_command`'s own internal timeout+kill always wins the race under production conditions; `run_command` additionally now kills the child on `asyncio.CancelledError` (not just `asyncio.TimeoutError`) as defense-in-depth for the case where a rebound `_command_runner` ignores its own timeout entirely (only reachable in tests). A new test drives the *real* `run_command` (not a fake) through a hung fake subprocess and asserts `.kill()` is actually called via the inner path — this closes the exact untested combination the original finding flagged. Traced call sites (`toggle_service`, `save_config`, `install_daemon`, `uninstall_daemon`, `_run_inputplumber_patch`, `_check_touchpad_blocked`) all route through the fixed wrapper; no site was left on the old dual-deadline pattern.
- **WR-02**: `deploy-plugin.sh`'s candidate-log-command loop no longer builds an `eval`-able string with `$HOST` spliced in. `CANDIDATE_REMOTE_CMDS` now holds remote-side-only command text, and each iteration calls `ssh "$HOST" "$REMOTE_CMD"` directly as argv elements — a `GLIDE_HOST` value containing shell metacharacters can no longer be interpreted as local shell syntax. The operator-only `FRICKPAD_LOG_CMD` override still runs through `bash -c` (equivalent capability to `eval`, but that variable is explicit, locally-typed operator input, not derived from `$HOST`/`GLIDE_HOST` — the exact distinction the original finding drew). Confirmed no other `eval` call sites remain in the script (`grep -n eval deploy-plugin.sh` → 0 hits).
- **WR-03**: `_copy_payload_package` now does `rmtree(dst)` (guarded by `isdir`) before `copytree(src, dst)` instead of a merge-only `copytree(..., dirs_exist_ok=True)`, so a module removed/renamed in a newer payload is actually gone after a re-press of Install. `dst` is `os.path.join(daemon_dir(), "frickpad")` — `daemon_dir()` is env-override-or-hardcoded-constant, never RPC-derived, so this still honors the project's "deletion paths must be hardcoded constants" convention. Confirmed `config.json` (which lives one level up, directly under `target`) is untouched by this function either way — the re-press-must-never-destroy-tuning contract is intact. New regression test simulates a stale leftover module and asserts it's gone after a second `install_daemon()` call while `config.json` and a still-current module both survive.

**WR-04 is only partially fixed** and is carried forward below as a still-open Warning, not closed — the underlying behavioral defect (silent false negative reaching the panel) is unchanged; only diagnosability was improved.

## Warnings

### WR-01 (carried, partial fix): InputPlumber block-detection false negative still reaches the user-facing `--check` contract unchanged

**File:** `device/patch-inputplumber.py:80-102`, `plugin/main.py:653-674`
**Issue:** The `a7278d6` fix added `_looks_still_blocked_but_unrecognized()`, a loose secondary regex probe, and wired it into both the `--check` and write-path "zero matches" branches to print a distinct `WARNING: ... format may have drifted` string to stdout. This closes the diagnosability half of the original finding (an operator can now `journalctl`-grep to tell "confirmed patched" apart from "regex format mismatch"). However, the commit's own code comment and its own new test (`test_check_mode_on_drifted_format_still_blocked_prints_distinct_warning`) both explicitly confirm: *"the rc/return-value contract (0, `patched`) stays unchanged for existing callers."* `--check` mode still `return 0` (never `return 1`) in the drifted-but-still-blocked case. `plugin/main.py`'s `_check_touchpad_blocked` maps `rc == 1` to `touchpad_blocked: True` and everything else — including this now-detected-but-still-`rc==0` case — to `False` (`return rc == 1` at line 674, unchanged by any of the 4 fix commits). Concretely: if the stock InputPlumber YAML is ever reformatted (reordered keys, added blank line — anything that changes shape without changing meaning) while the touchpad entry is still present and blocking, `get_state()` still reports `touchpad_blocked: False`, and `plugin/src/index.tsx`'s `touchpadBanner` (gated on `state?.touchpad_blocked === true`) still stays hidden — the exact user-facing symptom the original finding described ("the panel hides the 'Fix touchpad' banner even though the touchpad is, in fact, still blocked") is unresolved. The new WARNING text is only visible via a device-side log grep, which is friction the project's own stated core value explicitly exists to eliminate ("настраивается с самого девайса без SSH").
**Fix:** This was flagged in the original review as an acceptable "at minimum" step with an explicit "longer-term" ask; that longer-term step is still open. To actually close the user-facing gap, either (a) have `--check` mode return a third signal (e.g. exit code 2, or a stdout token `_check_touchpad_blocked` also parses) for the "unrecognized but possibly still blocked" case and have the panel treat that the same as "blocked" (fail toward showing the repair banner, not hiding it — consistent with the project's own "an undetectable state must not nag" comment being the *wrong* default for this specific ambiguous case, since silence here means inertia stays silently dead), or (b) replace the raw regex with a structural/YAML-aware match so the false-negative mode stops being reachable in the first place. Either way, add a test asserting `_check_touchpad_blocked` (or `get_state`'s `touchpad_blocked` field) actually flips to a repair-worthy value when fed the drifted-but-blocked fixture — the current test suite only asserts the stdout text changed, never that the RPC-visible signal did.

## Info

_Carried forward unchanged from the prior review — explicitly out of this fix iteration's scope, still present, verified via direct re-inspection._

### IN-01: Dead constant `CUSTOM_PRESET_IDS`

**File:** `plugin/main.py:98`
**Issue:** `CUSTOM_PRESET_IDS = ("custom1", "custom2", "custom3")` is still defined and still has zero other usages anywhere in `plugin/main.py` or the test suite.
**Fix:** Use it in `validate_structural`'s slot-diffing check, or remove it.

### IN-02: Install-only view still omits the stale-frontend-bundle banner

**File:** `plugin/src/index.tsx:435-455` vs `631-637`
**Issue:** Unchanged. The stale-bundle warning (`version !== undefined && version !== VERSION`, line 631) is still only rendered in the full control-panel return path; the `state?.installed === false` early return (line 435) still does not include it.
**Fix:** Hoist the stale-bundle check above both return branches, or duplicate the `PanelSectionRow` into the install-only view.

### IN-03: `install_daemon` can still leave `daemon_dir()` present but incompletely populated after a mid-sequence failure

**File:** `plugin/main.py:806-859`
**Issue:** Unchanged. `_ensure_daemon_dir()` still runs first and creates `daemon_dir()` before any of the steps that can fail; `get_state`'s `installed` flag is still bare `os.path.isdir(daemon_dir())`. WR-03's fix does not touch this ordering.
**Fix:** Treat "installed" as unit-file-present or config.json-present rather than bare directory presence, or roll back the just-created empty `daemon_dir()` on a fatal step failure.

---

_Reviewed: 2026-07-30T22:02:49Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
