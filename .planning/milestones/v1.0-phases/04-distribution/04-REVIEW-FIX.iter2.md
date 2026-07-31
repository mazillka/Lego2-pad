---
phase: 04-distribution
fixed_at: 2026-07-30T21:58:41Z
review_path: .planning/phases/04-distribution/04-REVIEW.md
iteration: 1
findings_in_scope: 4
fixed: 4
skipped: 0
status: all_fixed
---

# Phase 04: Code Review Fix Report

**Fixed at:** 2026-07-30T21:58:41Z
**Source review:** .planning/phases/04-distribution/04-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 4 (WR-01 through WR-04; scope is `critical_warning`, so IN-01/IN-02/IN-03 were excluded)
- Fixed: 4
- Skipped: 0

## Fixed Issues

### WR-01: `_run_command_with_timeout`'s outer timeout can fire before the inner `run_command` timeout, leaking the child process

**Files modified:** `plugin/main.py`, `tests/test_plugin_backend.py`
**Commit:** `cc1908b`
**Applied fix:** Two changes, matching both halves of the review's suggested fix:
1. `run_command` now also catches `asyncio.CancelledError` around `proc.communicate()`, killing the child and re-raising, so a cancellation from any source (not just its own internal `asyncio.TimeoutError`) still reaps the subprocess.
2. `_run_command_with_timeout`'s outer `asyncio.wait_for` deadline changed from an identical duration (`effective_timeout`) to `effective_timeout + 1` — a materially larger, genuine last-resort circuit breaker, per the review's explicit alternative suggestion, rather than a duplicate deadline racing the inner timeout. This guarantees `run_command`'s own internal timeout+kill always wins the race under the real code path; the outer wrapper now only ever fires for a rebound `_command_runner` that ignores its own `timeout` argument entirely (exactly the scenario the existing `test_never_returning_command_runner_releases_lock_via_timeout` test exercises).

Added `test_run_command_with_timeout_kills_real_child_via_inner_timeout`, which drives the *real* `run_command` (not a rebound fake) through `_run_command_with_timeout` with a fake `asyncio.create_subprocess_exec` process object, and asserts `.kill()` was actually called — closing the exact end-to-end gap the review flagged as untested. Full suite (`python3 -m pytest -q`, 260 -> 267 across all four fixes) passes.

**Note for human review:** This finding is a subtle async timing/race condition. Both directions of the fix (double-catching cancellation in `run_command`, and widening the outer deadline in `_run_command_with_timeout`) were verified with a new test that exercises the real code path with a fake subprocess, plus the full existing suite. Recommend a manual sanity pass on a real hung `systemctl`/`patch-inputplumber.py` invocation on-device (per `VERIFY-phase-04.md`) since this class of bug is inherently hard to fully prove via unit tests alone.

### WR-02: `eval` of a partially-external string in `deploy-plugin.sh`'s staleness check

**Files modified:** `deploy-plugin.sh`
**Commit:** `b3740fc`
**Applied fix:** Replaced the `CANDIDATES` array of pre-interpolated `ssh "$HOST" '...'` strings passed to `eval` with a `CANDIDATE_REMOTE_CMDS` array of plain remote-command strings, invoked directly as `ssh "$HOST" "$REMOTE_CMD"` (no local `eval`, `$HOST` passed as a normal argv element to `ssh`). `FRICKPAD_LOG_CMD`'s local `eval` was kept (per the review, it's an explicit, documented full-command operator override) but changed to `bash -c "$FRICKPAD_LOG_CMD"`, matching the review's suggested "for the same reason" quoting change. Verified with `bash -n` syntax check and a manual smoke test confirming a `GLIDE_HOST` value containing shell metacharacters (`;`, backticks) is no longer interpretable as local shell code in the candidate loop.

### WR-03: `_copy_payload_package` never removes daemon files that no longer exist in a newer payload

**Files modified:** `plugin/main.py`, `tests/test_plugin_backend.py`
**Commit:** `bd8577f`
**Applied fix:** `_copy_payload_package` now `shutil.rmtree(dst)`s the existing `<target>/frickpad` directory (if present) before a fresh `shutil.copytree(src, dst)`, instead of merging via `dirs_exist_ok=True`. Confirmed safe against the "re-press must never destroy tuning" contract: `config.json` lives in `target` directly, one level above `dst`, and is untouched either way. Added `test_install_daemon_rerun_with_smaller_payload_removes_stale_module`, which installs, writes a stale leftover module file directly under `<daemon_dir>/frickpad/`, re-installs against the same (unchanged) payload, and asserts the stale file is gone while `config.json` survives untouched.

### WR-04: InputPlumber block-detection regex has a silent false-negative failure mode

**Files modified:** `device/patch-inputplumber.py`, `tests/test_patch_inputplumber.py`
**Commit:** `a7278d6`
**Applied fix:** Implemented the review's "at minimum" recommendation (logging, not the longer-term YAML-structural-match rewrite, which is out of scope for an automated fix). Added `_looks_still_blocked_but_unrecognized(src)`, a deliberately loose secondary probe that flags a `blocked: true` line within bounded proximity of a `Touchpad`-naming evdev matcher, independent of exact whitespace/comment placement/key order. When `compute_patch` reports `n_block == 0 and n_target == 0` (the "nothing to change" branch, in both `--check` and write mode) and this probe fires, both code paths now print a distinct, greppable `WARNING: ... config format may have drifted` message instead of the plain `"patched"` / `"already patched — nothing to change"` message — the exit code and existing `"patched"`/`"blocked"`/`"absent"` keyword contract (which `plugin/main.py`'s `_check_touchpad_blocked` and existing tests key off) are intentionally left unchanged, per the review's minimum-scope guidance. Added a `DRIFTED_FORMAT_STILL_BLOCKED_FIXTURE` (same touchpad-blocking semantics as the exact-match fixture, but with `blocked`/`unique` reordered so `PATTERN` reports zero matches) plus six new tests covering: the probe's true/false behavior on all three fixture shapes, and the distinct-warning text appearing in both `--check` and write-mode stdout for the drifted-but-still-blocked case, without altering rc or file contents.

## Skipped Issues

None — all in-scope findings were fixed.

---

_Fixed: 2026-07-30T21:58:41Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
