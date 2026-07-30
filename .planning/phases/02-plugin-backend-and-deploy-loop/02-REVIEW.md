---
phase: 02-plugin-backend-and-deploy-loop
reviewed: 2026-07-30T00:00:00Z
depth: standard
files_reviewed: 9
files_reviewed_list:
  - plugin/main.py
  - plugin/src/index.tsx
  - plugin/plugin.json
  - plugin/package.json
  - plugin/rollup.config.js
  - plugin/scripts/stamp-version.mjs
  - deploy-plugin.sh
  - tests/test_plugin_backend.py
  - device/VERIFY-phase-02.md
findings:
  critical: 0
  warning: 6
  info: 4
  total: 10
status: fixed
fixed_at: 2026-07-30T14:05:42Z
---

# Phase 02: Code Review Report

**Reviewed:** 2026-07-30T00:00:00Z
**Depth:** standard
**Files Reviewed:** 9
**Status:** fixed (all 6 Warning findings; Info findings out of fix scope, left as-is)

## Summary

Reviewed the Decky plugin backend (`plugin/main.py`), frontend smoke panel (`plugin/src/index.tsx`), build/deploy tooling (`plugin/rollup.config.js`, `plugin/scripts/stamp-version.mjs`, `deploy-plugin.sh`), config files (`plugin/plugin.json`, `plugin/package.json`), the backend test suite, and the phase's on-device verification checklist.

The core subprocess-hygiene contract the phase claims (absolute paths, no shell, sanitized env, bounded timeouts via `asyncio.wait_for`, one `asyncio.Lock` serializing the two mutating verbs) is genuinely implemented and well covered by `tests/test_plugin_backend.py` (54 tests in this file, 180 across the whole suite, all passing locally). No injection, hardcoded-secret, or shell-interpolation vulnerabilities were found in `main.py` — argv is always list-form and every element is a fixed constant, never interpolated from caller input.

No Critical/BLOCKER-severity findings. Six Warning-level issues were found, mostly at the seams the standard-review checklist targets first: a frontend that never fetches initial state, an RPC-transport failure path with no try/catch, a logging path that silently drops output on-device, a file-permission side effect of `atomic_write_json` that contradicts the phase's own verification checklist, an in-band error field the frontend never reads, and a deploy script whose dry-run preview can drift from what actually executes. Four Info-level notes (dead code, minor subprocess/deploy-script hygiene, an unused local) round out the list.

## Warnings

### WR-01: Frontend never fetches state on mount

**File:** `plugin/src/index.tsx:29-41`
**Issue:** `Content()` initializes `state` to `null` and only ever populates it via the `refresh` button's `onClick` or as a side effect of `onToggleService`/`onSaveConfig`. There is no `useEffect(() => { refresh(); }, [])` (and `useEffect` isn't even imported). When the QAM panel is opened, `state?.service?.active ?? false` renders the `ToggleField` as unchecked and all read-out rows show `"-"` regardless of the daemon's actual state, until the owner manually taps "Refresh state". A real-but-active service will visibly render as "off" on first open.
**Fix:**
```tsx
import { useEffect, useState } from "react";
...
function Content() {
  const [state, setState] = useState<State | null>(null);

  useEffect(() => {
    refresh();
  }, []);
  ...
```

**Fix outcome:** fixed. Added `useEffect(() => { refresh(); }, [])` and imported `useEffect` in `plugin/src/index.tsx`. Build verified (`pnpm run build`). Commit `17cf78a`.

### WR-02: No error handling around RPC calls in the frontend

**File:** `plugin/src/index.tsx:32-66`
**Issue:** `refresh`, `onToggleService`, and `onSaveConfig` all `await` a `callable(...)`-wrapped RPC with no `try`/`catch`. The code comment on `refresh` ("D-13 guarantees `get_state` resolves rather than throws, so there is no try/catch here") only covers the backend's own business logic never raising across the RPC boundary — it says nothing about the `@decky/api` transport layer itself (WS RPC disconnect, plugin not yet loaded, method-name mismatch, decky-loader restart mid-call). Any of those produce a rejected promise with no `.catch`, which becomes an unhandled promise rejection inside a React event handler instead of a toast the owner can see.
**Fix:**
```tsx
async function refresh() {
  try {
    const result = await getState();
    if (!result.ok) {
      toaster.toast({ title: "ggglide", body: result.error ?? "get_state failed" });
      return;
    }
    setState(result);
  } catch (e) {
    toaster.toast({ title: "ggglide", body: `RPC failed: ${String(e)}` });
  }
}
```
Apply the same pattern to `onToggleService`/`onSaveConfig`.

**Fix outcome:** fixed. Wrapped `refresh`, `onToggleService`, and `onSaveConfig`'s RPC calls in `try`/`catch` with `toaster.toast(...)` on the caught error, in `plugin/src/index.tsx`. Build verified (`pnpm run build`). Commit `3e6e990`.

### WR-03: Informational/debug log lines bypass `decky.logger` and are silently dropped on-device

**File:** `plugin/main.py:192-195, 290`
**Issue:** `validate_structural`'s "unrecognized top-level key(s)" note and `get_service_status`'s `systemctl show -> props` line call the raw stdlib `log.info(...)`/`log.debug(...)` (the module-level `logging.getLogger("ggglide-plugin")`), not `_log_info`/`decky.logger` the way `_main`, `_unload`, and the RPC verbs' error paths do. Nothing in this module ever calls `logging.basicConfig()` or attaches a handler to `"ggglide-plugin"`, so under decky (where `decky` is importable) these two calls go to a logger with no configured handler and are effectively silent — they never reach the plugin's log file the way the docstrings claim ("mirroring the daemon's own lenient... logging").
**Fix:** Add a `_log_debug` wrapper next to `_log_info`/`_log_error` and route both call sites through the `decky`-aware wrappers:
```python
def _log_debug(msg: str, *args) -> None:
    if decky is not None:
        decky.logger.debug(msg % args if args else msg)
    else:
        log.debug(msg, *args)
```

**Fix outcome:** fixed. Added `_log_debug` wrapper and routed `validate_structural`'s and `get_service_status`'s call sites through `_log_info`/`_log_debug` in `plugin/main.py`. `python3 -m pytest -q`: 180 passed. Commit `b0728dd`.

### WR-04: `atomic_write_json` silently narrows `config.json` to root-only 0600 on every save

**File:** `plugin/main.py:159-178`
**Issue:** `tempfile.mkstemp` always creates its temp file with mode `0600`, regardless of umask (verified: `oct(os.stat(tmp).st_mode) == 0o100600`), owned by the effective user of the calling process. `atomic_write_json` never calls `os.chmod`/preserves the target's prior mode before `os.replace(tmp, path)`, so the replaced file inherits the temp file's `0600` mode. Since the plugin backend runs with `"flags": ["root"]`, every `save_config` call (not just the one-time v1→v2 migration in `src/ggglide/glide.py` that this helper mirrors) leaves `/home/deck/ggglide/config.json` as `-rw------- root:root`. This directly breaks the diagnostic instruction the phase's own checklist tells the tester to run as the unprivileged `deck` user:
```
device/VERIFY-phase-02.md:190  ssh deck@192.168.50.76 'cat /home/deck/ggglide/config.json'
```
After the first save via the QAM panel, that command fails with `Permission denied` for `deck` (root can still read it, so the daemon itself is unaffected — but on-device troubleshooting for the human owner is not).
**Fix:** Preserve permissions across the atomic replace, e.g.:
```python
try:
    mode = os.stat(path).st_mode & 0o777
except FileNotFoundError:
    mode = 0o644
os.chmod(tmp, mode)
```
placed just before `os.replace(tmp, path)`.

**Fix outcome:** fixed. `atomic_write_json` now stats the existing target, copies its mode + uid/gid onto the temp file via `os.chmod`/`os.chown` before `os.replace`, and defaults to `0644` with unchanged ownership when the target is new (`os.chown` failures are swallowed -- best-effort only, matters when running unprivileged e.g. under pytest). `python3 -m pytest -q`: 180 passed; manually verified mode preservation for both an existing 0644 target and a brand-new file. Commit `d691422`.

### WR-05: A failed `systemctl show` is indistinguishable from a genuinely inactive service in the UI

**File:** `plugin/main.py:276-291`, `plugin/src/index.tsx:8, 78`
**Issue:** When `systemctl show` fails (`rc != 0`), `get_service_status` returns `{"active": False, "enabled": False, "pid": 0, "error": <msg>}`. `Plugin.get_state()` does not treat this as a failure (`ok` stays `True`, since no exception was raised), and the frontend's `ServiceState` type (`index.tsx:8`) and render (`index.tsx:78`) never reference `service.error` — the extra field is present on the wire but nothing reads it. The result: exactly the class of failure `device/VERIFY-phase-02.md` Check 2 warns about ("Pitfall 2 ... invisible over SSH") renders identically to an honestly-off service, with no toast and no visible signal that the query itself failed.
**Fix:** Extend the frontend type and render/toast on presence of the field:
```tsx
type ServiceState = { active: boolean; enabled: boolean; pid: number; error?: string };
...
if (result.ok && result.service?.error) {
  toaster.toast({ title: "ggglide", body: `service query failed: ${result.service.error}` });
}
```

**Fix outcome:** fixed. Extended `ServiceState` with an optional `error` field, added a toast when `result.service?.error` is present in `refresh()`, and added a visible inline `PanelSectionRow` rendering the error, in `plugin/src/index.tsx`. Build verified (`pnpm run build`). Commit `8517975`.

### WR-06: `deploy-plugin.sh`'s dry-run preview can silently diverge from the real execution path

**File:** `deploy-plugin.sh:33-35, 49, 53-55, 63`
**Issue:** `REMOTE_MKDIR`/`REMOTE_RSYNC`/`REMOTE_RESTART` are built once (lines 33-35) and used only to print the `--dry-run` preview. The real execution path (`mkdir` on line 49, `rsync` on lines 53-55, `restart` on line 63) independently re-implements the same three commands rather than `eval`-ing the stored strings. If one copy is edited (e.g., adding an `--exclude` to the real rsync call) without updating the other, `--dry-run` stops accurately previewing what a real run will do — undermining the exact "prove the running build is the built one instead of trusting a clean exit code alone" goal this script states as its purpose.
**Fix:** Build each command once (as an array, to avoid the existing `eval`-of-a-string pattern) and reuse the same array for both the dry-run echo and the real invocation, e.g. `RSYNC_ARGS=(-a --exclude=node_modules ... "$HOST:homebrew/plugins/ggglide/")` then `rsync "${RSYNC_ARGS[@]}"` in both branches.

**Fix outcome:** fixed. Replaced `REMOTE_MKDIR`/`REMOTE_RSYNC`/`REMOTE_RESTART` strings with `MKDIR_ARGS`/`RSYNC_ARGS`/`RESTART_ARGS` arrays in `deploy-plugin.sh`, reused for both the `--dry-run` echo and the real invocation. `bash -n deploy-plugin.sh` passed; `./deploy-plugin.sh --dry-run` ran end-to-end (build + preview) and exited 0. Commit `30a6c24`.

## Info

### IN-01: `CUSTOM_PRESET_IDS` is unused dead code in this phase

**File:** `plugin/main.py:90`
**Issue:** `CUSTOM_PRESET_IDS = ("custom1", "custom2", "custom3")` is defined but never referenced anywhere in `main.py`; `validate_structural`'s slot check uses the broader `PRESET_IDS` throughout (`"default"` is a structurally-legal slot key, just a value-immutable one via `default_preset_violation`). Per `02-03-SUMMARY.md` this is intentionally pre-staged for Phase 3's preset picker, so it's a deliberate forward-looking artifact rather than an oversight — flagged here only because, as shipped, it's genuinely dead code with no current caller.
**Fix:** No action required if the Phase 3 dependency is confirmed; otherwise remove until needed.

### IN-02: Subprocess calls don't redirect stdin

**File:** `plugin/main.py:261-266`
**Issue:** `asyncio.create_subprocess_exec(*argv, env=SANITIZED_ENV, stdout=PIPE, stderr=PIPE)` leaves `stdin` unspecified, so the child inherits the parent's stdin by default. None of the invoked `systemctl` verbs read stdin, and `SUBPROCESS_TIMEOUT` already bounds any accidental hang, so impact is minimal — but it's a small gap in an otherwise deliberately hardened subprocess call (absolute path, sanitized env, bounded timeout).
**Fix:** `stdin=asyncio.subprocess.DEVNULL` alongside the existing `stdout`/`stderr` redirection.

### IN-03: `eval` usage in the deploy script's staleness check

**File:** `deploy-plugin.sh:89, 96`
**Issue:** `eval "$GGGLIDE_LOG_CMD"` and `eval "$CMD"` execute operator-supplied/candidate shell strings. This is a documented, intentional escape hatch for a single-owner local deploy tool (the operator sets `GGGLIDE_LOG_CMD` themselves), so it isn't an externally-exploitable vulnerability in this context, but `eval` is a pattern worth a one-line comment noting the trust boundary explicitly, since it's the kind of construct that gets copy-pasted into less trusted contexts later.
**Fix:** Add a comment above line 87 noting `GGGLIDE_LOG_CMD`/candidate commands are operator-trusted input only, never derived from remote/untrusted data.

### IN-04: Unused `out` local in the two mutating verbs

**File:** `plugin/main.py:363, 393`
**Issue:** `rc, out, err = await _run_command_with_timeout(...)` in both `toggle_service`'s loop and `save_config` never uses `out`. Harmless, but slightly noisy.
**Fix:** `rc, _, err = await _run_command_with_timeout(...)`.

---

_Reviewed: 2026-07-30T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
