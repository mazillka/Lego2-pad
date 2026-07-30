---
phase: 04-distribution
reviewed: 2026-07-30T22:11:25Z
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

# Phase 04: Code Review Report (auto-fix iteration 3 re-review, final)

**Reviewed:** 2026-07-30T22:11:25Z
**Depth:** standard
**Files Reviewed:** 19
**Status:** issues_found

## Summary

Re-review of the `04-distribution` phase after commit `c35aa74`, which was intended to close the single remaining Warning from iteration 2 (`WR-04`: `device/patch-inputplumber.py --check` silently reported `rc 0` for a "format drifted but still blocked" touchpad config, which `plugin/main.py`'s `_check_touchpad_blocked` then mapped to `touchpad_blocked: False`, hiding the repair banner in exactly the case where it mattered most). Full suite (`pytest tests/ -q`) passes: **268 passed, 0 failed**.

**WR-04's detection-side defect is now fully and correctly fixed.** `--check` mode now returns a distinct `rc 2` ("ambiguous") when `PATTERN` matches zero touchpad-block entries but the loose secondary probe (`_looks_still_blocked_but_unrecognized`) still sees a `blocked:true`/`Touchpad` fragment nearby. `plugin/main.py`'s `_check_touchpad_blocked` was updated in the same commit to map `rc in (1, 2)` to `True`, and a new test (`test_check_touchpad_blocked_rc_2_is_true`) exercises the RPC-visible signal directly (not just the stdout text, which iteration 2's fix had only covered). Traced both call sites that use `--check` mode — `_check_touchpad_blocked` is the *only* one — confirming there is no second caller that could be broken by the new `rc 2` value.

Traced the write-mode (non-`--check`) call sites too, since a 3-value rc contract change always carries a cross-caller regression risk: `install_daemon`'s sixth step and `fix_touchpad` both invoke `_run_inputplumber_patch`, which always runs the script *without* `--check` (write mode). Write mode's `main()` body was **not** touched by `c35aa74` — it still only ever returns `0` or (on a `steamos-readonly`/`systemctl` failure) propagates a `CalledProcessError`; it never returns `2`. So neither `install_daemon` nor `fix_touchpad` can receive an `rc 2` they aren't prepared for — no regression there.

However, tracing `fix_touchpad`'s actual behavior on the exact ambiguous input the fix targets surfaced a real, user-facing gap in the *repair* path that mirrors the just-fixed *detection* path — see WR-01 below. This was not introduced by `c35aa74` (write mode's "already patched — nothing to change" no-op on zero matches predates it), but the commit's own scope — "make the ambiguous case fail toward showing the repair banner, not toward hiding it" — was only applied to the detection half (`get_state`/`_check_touchpad_blocked`), leaving the repair action itself still silently claiming success on the identical input.

The three previously carried-forward Info items (IN-01, IN-02, IN-03) were out of this iteration's fix scope and remain present, verified by direct re-inspection.

Also confirmed: `plugin/defaults/daemon/patch-inputplumber.py` on disk (a build artifact, gitignored per `.gitignore`) still reflects an earlier, pre-WR-04 version of the script. This is not a source-tracked regression — `build-payload.sh` regenerates it fresh from `device/patch-inputplumber.py` (the single source of truth) on every run, and it is not part of the reviewed file scope — but it is a reminder that any pre-release step must run `./build-payload.sh` (or `package-release.sh`/`deploy-plugin.sh`, which already call it) before shipping, or a stale bundled copy would silently ship the pre-fix behavior.

## Warnings

### WR-01: `fix_touchpad` reports false success when the touchpad config is in the "ambiguous" (drifted-but-possibly-still-blocked) state

**File:** `plugin/main.py:626-651` (`_run_inputplumber_patch`), `plugin/main.py:760-779` (`fix_touchpad`), `device/patch-inputplumber.py:115-138` (write-mode `main()`)
**Issue:** `c35aa74` correctly taught the *detection* path (`--check` mode → `_check_touchpad_blocked`) to treat the ambiguous drifted-format case as `touchpad_blocked: True`, so the panel now correctly shows the "Fix touchpad" banner for this case. But the *repair* action the banner's button triggers (`fix_touchpad` → `_run_inputplumber_patch`, always invoked in write mode, never with `--check`) still hits the code path added before `c35aa74` (unchanged by it): when `compute_patch` finds zero matches, write-mode `main()` prints an "already patched — nothing to change (WARNING: ... format may have drifted ...)" message to stdout and unconditionally `return`s `0` — it never attempts a fuzzy/best-effort rewrite and never signals the ambiguity through its exit code the way `--check` mode now does. `_run_inputplumber_patch` treats any `rc 0` as "patched, or already-patched, or absent — no warning" (its own docstring), so `fix_touchpad` returns `{"ok": True}` with no error and no warning field. `plugin/src/index.tsx`'s `onFixTouchpad` reads `result.ok` only, toasts "Touchpad unblocked" on success, then calls `refresh()`. That `refresh()` re-runs `_check_touchpad_blocked` (`--check` mode) against the same unchanged file, which still returns `rc 2` (nothing was actually written), so `touchpad_blocked` flips back to `True` and the banner reappears immediately after the owner is told the touchpad was fixed. Net effect: the exact case WR-04 was fixed to surface now has a working banner but a repair button that lies about having repaired it, on a device where the config format has drifted from `PATTERN`'s exact-match shape. Confirmed by tracing `tests/test_plugin_backend.py`'s existing `fix_touchpad` tests (`test_fix_touchpad_rc_0_returns_ok_true`, `test_fix_touchpad_rc_1_returns_ok_false_with_stderr`): neither one exercises the ambiguous/drifted input, so this gap has no test coverage in either direction.
**Fix:** Make write-mode `main()` return a distinct non-zero code (e.g. reuse `2`) for the same "zero matches but `_looks_still_blocked_but_unrecognized` is true" branch it already detects (mirroring the `--check` branch `c35aa74` just added), and have `_run_inputplumber_patch` treat that rc as a warning/failure (e.g. `"InputPlumber patch could not verify the fix: config format may have drifted, manual check required"`) rather than folding it into the silent-success `rc == 0` bucket. Add a regression test asserting `fix_touchpad()`'s *result* (not just the script's stdout) is `ok: False` (or `ok: True` with a non-empty `warnings`/`error` the frontend actually surfaces) when fed the `DRIFTED_FORMAT_STILL_BLOCKED_FIXTURE`, matching the rigor `test_check_touchpad_blocked_rc_2_is_true` already applies to the detection side.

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

**File:** `plugin/main.py:822-866`
**Issue:** Unchanged. `_ensure_daemon_dir()` still runs first and creates `daemon_dir()` before any of the steps that can fail; `get_state`'s `installed` flag is still bare `os.path.isdir(daemon_dir())`. Neither WR-03's fix (iteration 2) nor `c35aa74` (iteration 3) touches this ordering.
**Fix:** Treat "installed" as unit-file-present or config.json-present rather than bare directory presence, or roll back the just-created empty `daemon_dir()` on a fatal step failure.

---

_Reviewed: 2026-07-30T22:11:25Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
