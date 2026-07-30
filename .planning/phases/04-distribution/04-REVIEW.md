---
phase: 04-distribution
reviewed: 2026-07-30T21:50:26Z
depth: standard
files_reviewed: 18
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
  warning: 4
  info: 3
  total: 7
status: issues_found
---

# Phase 04: Code Review Report

**Reviewed:** 2026-07-30T21:50:26Z
**Depth:** standard
**Files Reviewed:** 18
**Status:** issues_found

## Summary

Phase 04 adds daemon payload bundling, install/uninstall/fix_touchpad RPC verbs to `plugin/main.py`, an install-only panel view to `plugin/src/index.tsx`, an InputPlumber `--check` dry-run mode, release ZIP packaging/CI, and a touchpad name-preference heuristic in `src/frickpad/evdev.py`/`src/frickpad/glide.py`. The install/uninstall/fix_touchpad backend logic is careful about the security posture this project requires: every deletion/write target traces back to a hardcoded constant or env override, never to RPC input; subprocess calls are list-form (no shell) against absolute paths with a sanitized env and bounded timeouts; the config-write path is atomic and permission-preserving; the `_uninstall` no-op is directly tested by source inspection. No SQL/command-injection, hardcoded-secret, or XSS-class issues were found in application code.

The most significant finding is a latent double-timeout race in `plugin/main.py`'s `_run_command_with_timeout` wrapper that can leak an un-killed root-owned child process (`systemctl`, `kwriteconfig6`, or the InputPlumber patch script) instead of the outer wrapper's own timeout ever engaging the inner `run_command`'s `proc.kill()` cleanup — the test suite covers each half of this mechanism in isolation but never the combination, so the gap is untested. The remaining findings are lower-severity robustness/quality items: an `eval` of a partly-hardcoded, partly-operator-supplied string in `deploy-plugin.sh`, a payload copy step that never removes files an older install left behind, a brittle regex-detection false-negative mode in the InputPlumber patch script, and one dead constant.

## Warnings

### WR-01: `_run_command_with_timeout`'s outer timeout can fire before the inner `run_command` timeout, leaking the child process

**File:** `plugin/main.py:523-548`
**Issue:** `_run_command_with_timeout` wraps every real subprocess call (`_command_runner = run_command`) in its own `asyncio.wait_for(_command_runner(*argv, timeout=effective_timeout), timeout=effective_timeout)` — an *outer* timeout with the identical duration as the *inner* timeout `run_command` itself applies to `proc.communicate()`. Because the outer `wait_for`'s clock starts before `run_command` even reaches `asyncio.create_subprocess_exec`/its own internal `asyncio.wait_for`, the outer deadline is reached strictly earlier than the inner one for the same duration. When a real command hangs long enough to approach the timeout, the outer `wait_for` cancels the `_command_runner(...)` task first; the resulting `CancelledError` propagates out of `run_command` at whatever `await` point it is blocked on (typically inside its own `proc.communicate()` wait), which is a different exception than the `asyncio.TimeoutError` `run_command`'s own `except` clause is written to catch — so `run_command`'s `proc.kill()` / `proc.wait()` cleanup never executes. The task returns "command timed out" to the caller (so the lock is correctly released and the RPC still resolves — `test_never_returning_command_runner_releases_lock_via_timeout` only exercises this half, using a monkeypatched `_command_runner` that has no subprocess to leak), but the real `systemctl`, `kwriteconfig6`, or `patch-inputplumber.py` child process spawned by the genuine `run_command` is left running unsupervised as root, orphaned from the plugin's bookkeeping.
**Fix:** Remove the redundant outer timeout and rely solely on `run_command`'s own internal timeout+kill (which already returns a well-formed `(-1, "", "timed out...")` tuple on timeout), or explicitly propagate cancellation into `run_command` so its `finally`/`except` block still kills the child, e.g.:
```python
async def run_command(*argv, timeout=SUBPROCESS_TIMEOUT):
    proc = await asyncio.create_subprocess_exec(*argv, env=SANITIZED_ENV,
                                                 stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.PIPE)
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        proc.kill()
        await proc.wait()
        if isinstance(sys.exc_info()[1], asyncio.CancelledError):
            raise
        return -1, "", f"command timed out after {timeout}s: {' '.join(argv)}"
    return proc.returncode, stdout.decode(), stderr.decode()
```
and drop `_run_command_with_timeout`'s own `asyncio.wait_for` layer (or give it a materially larger timeout than the wrapped call's own budget, e.g. `effective_timeout + 1`, purely as a last-resort circuit breaker rather than a duplicate deadline). Add a test that patches `asyncio.create_subprocess_exec` with a real (fake) process object and asserts `.kill()` was called when the *real* `run_command` is driven through `_run_command_with_timeout` and allowed to exceed the timeout — the current suite never proves this end-to-end.

### WR-02: `eval` of a partially-external string in `deploy-plugin.sh`'s staleness check

**File:** `deploy-plugin.sh:99,106`
**Issue:** The DEPLOYED-vs-BUILT staleness check does `OUTPUT=$(eval "$FRICKPAD_LOG_CMD" || true)` and, for each hardcoded candidate, `OUTPUT=$(eval "$CMD" || true)` where `$CMD` was built with `$HOST` string-interpolated in (line 88-91). `$HOST` defaults to a hardcoded IP but can come from the `GLIDE_HOST` environment variable (line 13) with no validation. `FRICKPAD_LOG_CMD` is deliberately meant to be a full shell command, so `eval` there is somewhat by design, but combining `eval` with an interpolated, unvalidated `$HOST` in the candidate list means a `GLIDE_HOST` value containing shell metacharacters (e.g. from a copy-pasted or scripted invocation) executes as code rather than being treated as a hostname.
**Fix:** For the candidate list, avoid `eval` entirely — build the SSH invocation as an array and exec it directly instead of interpolating `$HOST` into a string that then gets `eval`'d:
```bash
CANDIDATES=(
  "cat ~/homebrew/logs/frickpad/*.log 2>/dev/null"
  "cat ~/homebrew/logs/*.log 2>/dev/null"
  "journalctl --user -u plugin_loader --no-pager -n 300 2>/dev/null"
  "sudo journalctl -u plugin_loader --no-pager -n 300 2>/dev/null"
)
for REMOTE_CMD in "${CANDIDATES[@]}"; do
  OUTPUT=$(ssh "$HOST" "$REMOTE_CMD" || true)
  ...
done
```
This still needs one remote-side `eval`/shell (for the glob and `||`), but removes the local `eval` and the risk of `$HOST` itself being interpreted as shell syntax. `FRICKPAD_LOG_CMD`'s `eval` can stay (it is an explicit operator override, documented as accepting a full command), but consider quoting it into `bash -c "$FRICKPAD_LOG_CMD"` instead of bare `eval` for the same reason.

### WR-03: `_copy_payload_package` never removes daemon files that no longer exist in a newer payload

**File:** `plugin/main.py:440-451`
**Issue:** `_copy_payload_package` uses `shutil.copytree(src, dst, dirs_exist_ok=True)`, which merges the payload's `frickpad/` package into `<daemon_dir>/frickpad/` but never deletes a file that exists in `dst` but not in `src`. Because `install_daemon` is also the mechanism a returning owner would press again after sideloading a newer release ZIP (the "re-press must never destroy existing tuning" contract explicitly covers `config.json`, but says nothing about the code payload), a daemon-package module renamed or removed in a newer release would leave its old `.py`/`__pycache__` file behind under `~/frickpad/frickpad/` after every subsequent "Install daemon" press, silently growing stale until a manual `rm -rf ~/frickpad`.
**Fix:** Either delete `dst` before repopulating it from a fresh payload copy, or reconcile file sets explicitly:
```python
def _copy_payload_package(payload: str, target: str) -> None:
    src = os.path.join(payload, "frickpad")
    dst = os.path.join(target, "frickpad")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    ...
```
(Confirm this doesn't reintroduce the config-clobber concern — it does not, since `config.json` lives in `target` directly, one level up from `target/frickpad`, and is untouched by this function either way.)

### WR-04: InputPlumber block-detection regex has a silent false-negative failure mode

**File:** `device/patch-inputplumber.py:24-46`, `plugin/main.py:617-638`
**Issue:** `PATTERN` requires an exact literal match of the comment/indentation shape around the `blocked: true` touchpad entry (`"  # Block all evdev touchpads\n"` followed by zero or more `"  #...\n"` comment lines, then the exact `group: mouse` / `blocked: true` / `unique: false` / `evdev:` / `name: .{*Touchpad}.` block). If a future SteamOS/InputPlumber release reformats this stock YAML file even slightly (e.g. inserts a blank line inside the comment block, changes indentation, or reorders the mapping keys — none of which change the file's *meaning*), `compute_patch` returns `n_block == 0, n_target == 0` — indistinguishable from the genuinely-already-patched case. In `--check` mode this prints `"patched"`/returns 0, so `_check_touchpad_blocked` reports `touchpad_blocked: False` and the panel hides the "Fix touchpad" banner even though the touchpad is, in fact, still blocked (the regex simply didn't recognize the new format). This is exactly the class of failure the project's own `04-RESEARCH.md` and `VERIFY-phase-04.md` Check 7 flag as a real risk area, but the code has no fallback signal (e.g. actually probing whether the touchpad evdev node is readable/producing events) to distinguish "not blocked" from "block format not recognized."
**Fix:** At minimum, log distinctly when the file exists but the pattern doesn't match at all versus matching zero times as an already-patched no-op, so a device-side `journalctl` grep can distinguish the two cases; longer-term consider a more format-tolerant match (e.g. YAML-parse the devices list and match by structure rather than raw regex) or a secondary check (e.g. attempt to read raw touchpad events for N ms) before declaring "not blocked" in `--check` mode.

## Info

### IN-01: Dead constant `CUSTOM_PRESET_IDS`

**File:** `plugin/main.py:98`
**Issue:** `CUSTOM_PRESET_IDS = ("custom1", "custom2", "custom3")` is defined with a docstring explaining its purpose ("Preset ids that may appear as a *slot key*...") but is never referenced anywhere else in `plugin/main.py` or the test suite (`grep` confirms zero other usages).
**Fix:** Either use it in `validate_structural`'s `unknown_slots = sorted(set(presets) - set(PRESET_IDS))` check (which currently diffs against the full `PRESET_IDS` including `"default"`, relying on the later per-slot loop to be structurally fine with a `"default"` key surviving into `presets`) or remove the constant if it was superseded.

### IN-02: Install-only view omits the stale-frontend-bundle banner

**File:** `plugin/src/index.tsx:435-455` vs `631-637`
**Issue:** The stale-bundle warning (`version !== undefined && version !== VERSION`) is only rendered in the full control-panel return path, not in the `state?.installed === false` early-return install-only view. A stale CEF-cached frontend bundle during the pre-install state (exactly the scenario `VERIFY-phase-04.md`'s own top-of-file staleness warning calls out as capable of "making a missing Install button look like a working panel") would go undetected by this banner until after the daemon is installed and the panel switches views.
**Fix:** Hoist the stale-bundle check above both return branches, or duplicate the `PanelSectionRow` into the install-only view.

### IN-03: `install_daemon` can leave `daemon_dir()` present but incompletely populated after a mid-sequence failure

**File:** `plugin/main.py:770-823`
**Issue:** `get_state`'s `installed` flag is defined as `os.path.isdir(daemon_dir())` (D-11/D-44's documented signal). `install_daemon`'s first fatal step, `_ensure_daemon_dir()`, creates that directory before any of the steps that can actually fail (`_copy_payload_package`, `_install_unit`, `daemon-reload`, `enable --now`). If any of those later steps raises or returns a fatal `rc != 0` (e.g. the release archive's payload is incomplete, or `systemctl enable --now` fails), `daemon_dir()` already exists, so a subsequent `get_state()` call reports `installed: true` even though no config/unit was ever successfully installed — `read_config` would then raise `FileNotFoundError` inside `get_state`'s own try/except, producing `{"ok": False, ...}` back to a frontend that (per `index.tsx`) leaves the previous (install-only) view in place with just a toast, so the practical UX impact is limited, but the on-disk state is inconsistent with the "installed" concept the rest of the design relies on.
**Fix:** Not necessarily a design flaw worth a structural change (a retry is self-healing since every step is idempotent/`exist_ok`), but consider treating "installed" as "unit file present" or "config.json present" rather than bare directory presence, or wrapping the whole step sequence so a fatal failure removes the just-created empty `daemon_dir()` before returning, to avoid a half-created directory being load-bearing for a status flag.

---

_Reviewed: 2026-07-30T21:50:26Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
