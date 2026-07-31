---
phase: 04-distribution
fixed_at: 2026-07-30T22:17:25Z
review_path: .planning/phases/04-distribution/04-REVIEW.md
iteration: 3
findings_in_scope: 1
fixed: 1
skipped: 0
status: all_fixed
---

# Phase 04: Code Review Fix Report

**Fixed at:** 2026-07-30T22:17:25Z
**Source review:** .planning/phases/04-distribution/04-REVIEW.md
**Iteration:** 3

**Summary:**
- Findings in scope: 1 (Warning only — Info items IN-01/IN-02/IN-03 are out of `critical_warning` scope)
- Fixed: 1
- Skipped: 0

## Fixed Issues

### WR-01: `fix_touchpad` reports false success when the touchpad config is in the "ambiguous" (drifted-but-possibly-still-blocked) state

**Files modified:** `device/patch-inputplumber.py`, `plugin/main.py`, `tests/test_patch_inputplumber.py`, `tests/test_plugin_backend.py`
**Commits:** `7f6af68` (core fix), `f03a65c` (test coverage)
**Applied fix:**

The finding traced a real gap left by the prior iteration's `--check`-only fix: `c35aa74` taught the *detection* path (`--check` mode → `rc 2` → `_check_touchpad_blocked` → `touchpad_blocked: True`) to fail toward showing the repair banner on the ambiguous drifted-format case, but the *repair* path (`fix_touchpad` → `_run_inputplumber_patch`, always invoked in write mode) still hit the pre-existing "zero matches, nothing to change" no-op and unconditionally returned `rc 0` — so the repair button claimed success on a file it never touched, and the banner reappeared on the next `refresh()`.

Three coordinated changes close this gap, mirroring the exact 3-value rc discipline `c35aa74` already established for `--check`:

1. **`device/patch-inputplumber.py` (write-mode `main()`):** the "zero matches" branch now distinguishes the two cases it already detects via `_looks_still_blocked_but_unrecognized`. Genuinely-already-patched still returns `0`. The ambiguous case (a `blocked:true`/`Touchpad` fragment still present, but `PATTERN` didn't match it) now returns `2` — a distinct rc, nothing written, no backup created, no `steamos-readonly`/`systemctl` calls — instead of silently folding into the `rc 0` "success" bucket. A new doc-comment above the branch spells out the write-mode rc contract (`0` / `2`) the same way the `--check` contract is documented above it.

2. **`plugin/main.py` (`_run_inputplumber_patch`):** added an explicit `rc == 2` branch *before* the generic `rc != 0` fallback. This was necessary, not cosmetic: the script only ever prints the ambiguous-case message to **stdout**, never stderr, and the generic branch's message is built from `err.strip() or 'exited non-zero'` — so without this branch, a real ambiguous result would have produced the unhelpful "InputPlumber patch failed: exited non-zero" rather than a message that actually tells the owner what happened. The new branch returns: *"InputPlumber patch could not verify the fix: the touchpad block config's file format appears to have drifted from what this script recognizes, so nothing was changed and the touchpad may still be blocked -- manual check required."* This flows unchanged through both existing call sites:
   - `fix_touchpad()` already maps any non-`None` warning to `{"ok": False, "error": warning}` — no code change needed there. The frontend's existing `onFixTouchpad` (`result.ok` check → toast) was already correct; it was only ever fed a wrong `ok: True` in this one case. No `plugin/src/index.tsx` change was required.
   - `install_daemon()` already folds any non-`None` warning from this same call site into its non-fatal `warnings` list, appended after the KDE step, without affecting the overall `ok` result — no code change needed there either.

3. **Design decision (documented per the finding's own instruction):** `install_daemon`'s handling of the new `rc 2` is **unchanged and deliberately so** — it is treated exactly like any other non-fatal patch-step warning (folded into `warnings`, install still reports `ok: True`). Rationale: this step was already "best-effort" per its own docstring ("Unlike install_daemon's best-effort treatment of this same step..."), a fresh install with a drifted-format touchpad config is a pre-existing condition unrelated to anything the install itself did, and the owner already gets the same accurate signal via `get_state`'s `touchpad_blocked` (correctly `True` here since `c35aa74`) and the resulting repair banner immediately after install completes. Aborting an otherwise-successful daemon install over an unrelated, already-surfaced touchpad config issue would be a worse outcome than a warning in the list.

**Test coverage added:**
- `tests/test_patch_inputplumber.py`: renamed/rewrote `test_write_path_on_drifted_format_still_blocked_prints_distinct_warning` → `test_write_path_on_drifted_format_still_blocked_returns_2_and_writes_nothing`, now asserting `rc == 2` (was `rc == 0`), no bytes written, no backup created, and no subprocess calls recorded — closing the exact gap the review flagged ("neither existing `fix_touchpad` test exercises the ambiguous/drifted input").
- `tests/test_plugin_backend.py`: added `test_fix_touchpad_rc_2_returns_ok_false_with_clear_ambiguous_message` (asserts `ok: False`, message mentions "drifted"/"manual", and explicitly asserts the generic "exited non-zero" fallback text is *not* present — guarding against the stdout/stderr mismatch this fix depends on) and `test_install_daemon_patch_script_rc_2_ambiguous_still_ok_true_with_clear_warning` (asserts `ok: True`, a matching warning present, install artifacts still created — confirming the non-fatal treatment decided in point 3 above).

**Verification:** `python3 -m pytest -q` → **270 passed, 0 failed** (268 pre-existing + 2 new). No TypeScript/frontend changes were required (the RPC response shapes `{ok, error}` / `{ok, warnings}` that `fix_touchpad`/`install_daemon` already used were sufficient — this was purely a backend rc-contract and message-content fix), so `pnpm run typecheck`/`pnpm run build` were not run.

## Skipped Issues

None — the single in-scope finding was fixed.

---

_Fixed: 2026-07-30T22:17:25Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 3_
