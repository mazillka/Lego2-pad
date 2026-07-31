---
phase: 04-distribution
fixed_at: 2026-07-30T22:07:30Z
review_path: .planning/phases/04-distribution/04-REVIEW.md
iteration: 2
findings_in_scope: 1
fixed: 1
skipped: 0
status: all_fixed
---

# Phase 04: Code Review Fix Report

**Fixed at:** 2026-07-30T22:07:30Z
**Source review:** .planning/phases/04-distribution/04-REVIEW.md
**Iteration:** 2

**Summary:**
- Findings in scope: 1 (WR-04, the sole carried-forward Warning; scope is `critical_warning`, so IN-01/IN-02/IN-03 remain excluded and out of scope)
- Fixed: 1
- Skipped: 0

## Fixed Issues

### WR-04: InputPlumber block-detection false negative still reaches the user-facing `--check` contract unchanged

**Files modified:** `device/patch-inputplumber.py`, `plugin/main.py`, `tests/test_patch_inputplumber.py`, `tests/test_plugin_backend.py`
**Commit:** `c35aa74`
**Applied fix:** Implemented option (a) from the review's fix guidance — a third, explicit rc signal for the "unrecognized but possibly still blocked" case, propagated through to the panel, rather than the larger structural/YAML-aware regex rewrite (out of scope for an automated fix).

1. `device/patch-inputplumber.py`'s `--check` mode now returns **rc 2** (a new, deliberate value distinct from the existing 0/1 contract) in the branch where `compute_patch` finds zero matches (`n_block == 0 and n_target == 0`) but the loose secondary probe `_looks_still_blocked_but_unrecognized()` still detects a `blocked: true`/`Touchpad` fragment — i.e. the drifted-format-but-still-blocked case the finding described. The printed message changed from `"patched (WARNING: ...)"` to `"ambiguous (WARNING: ...)"` to match the new rc, and a comment block documents the full 0/1/2 contract at the top of the `--check` branch. The write-path (no `--check`) branch is unchanged — it never had a failure mode here since it's a no-op either way; the finding was specifically about the `--check` contract that feeds `get_state`.
2. `plugin/main.py`'s `_check_touchpad_blocked` now maps **both rc 1 and rc 2** to `True` (`return rc in (1, 2)`, was `return rc == 1`), so `get_state()`'s `touchpad_blocked` field — and therefore `plugin/src/index.tsx`'s `touchpadBanner` (gated on `state?.touchpad_blocked === true`, unchanged) — now surfaces the repair banner for the ambiguous case instead of silently reporting `False`. This is a deliberate "fail toward showing the banner" choice for this specific ambiguous state, consistent with the review's framing that "an undetectable state must not nag" is the wrong default specifically when the loose probe still sees a blocking fragment (silence there means inertia stays silently dead). The frontend's own contract (`touchpad_blocked: boolean`) is unchanged — no TS changes were needed.
3. `_run_inputplumber_patch` (the write-path/install/fix_touchpad call site, which never passes `--check` and therefore can never observe rc 2) was left untouched — confirmed rc 2 is only reachable via the `--check` branch, so the existing `rc != 0` failure check there is unaffected.

**Tests added/updated** (closing the review's explicit ask that the RPC-visible signal, not just stdout text, be asserted on the drifted-but-blocked fixture):
- `tests/test_patch_inputplumber.py::test_check_mode_on_drifted_format_still_blocked_prints_distinct_warning` — updated to assert `rc == 2` (was `rc == 0`) and `"ambiguous" in out` (was `"patched" in out`), keeping the existing `WARNING`/`"format may have drifted"` assertions.
- `tests/test_plugin_backend.py::test_check_touchpad_blocked_rc_2_is_true` — new test, mirrors the existing `rc_1_is_true` test, asserting `_check_touchpad_blocked` returns `True` when the (faked) subprocess call reports rc 2.

**Verification:** `python3 -m pytest tests/test_patch_inputplumber.py tests/test_plugin_backend.py -q` → 100 passed. Full suite `python3 -m pytest tests/ -q` → 268 passed, 0 failed (267 prior + 1 new test, no regressions). No TypeScript files were touched (the frontend's `touchpad_blocked: boolean` field and gating logic are unchanged), so `pnpm run typecheck`/`pnpm run build` were not required for this fix.

**Note for human review:** This is a deliberate rc-contract change (0/1/2 instead of 0/1) to a script whose exit code is documented elsewhere as "the whole contract" for its callers. The only two in-repo callers (`_run_inputplumber_patch`, which never passes `--check`, and `_check_touchpad_blocked`, updated here) were traced and confirmed compatible; `device/VERIFY-phase-04.md` Check 7's hand-run `--check` diagnostic step only checks for the `blocked` keyword text in the confirmed-blocked case and is unaffected. No other repo-internal or external caller of this script's exit code was found (`grep -rn "patch-inputplumber\|patch_inputplumber"` across `.py`/`.sh`/`.md`/`.yml`). Recommend confirming on-device (per `VERIFY-phase-04.md` Check 7) that a real drifted-but-blocked InputPlumber config (or the deliberate re-block used in that checklist) now shows the Fix touchpad banner, since this is a behavioral/logic change to an ambiguity classifier that unit tests alone cannot fully exercise against the real on-device YAML shape.

## Skipped Issues

None — the single in-scope finding was fixed.

---

_Fixed: 2026-07-30T22:07:30Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 2_
