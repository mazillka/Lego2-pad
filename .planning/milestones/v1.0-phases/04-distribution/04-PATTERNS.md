# Phase 4: Distribution - Pattern Map

**Mapped:** 2026-07-30
**Files analyzed:** 11
**Analogs found:** 9 / 11

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `plugin/main.py` (+ `install_daemon`, `uninstall_daemon`, `fix_touchpad`, extended `get_state`) | controller (RPC backend) | request-response | `plugin/main.py` (existing `toggle_service`/`save_config`/`get_state`) | exact (self-extension) |
| `plugin/src/index.tsx` (+ install-only view, fix-touchpad banner, icon swap) | component | request-response | `plugin/src/index.tsx` (existing `Content()`) | exact (self-extension) |
| `plugin/plugin.json` (`name` → `"FrickPad"`) | config | CRUD (static file) | `plugin/plugin.json` (current) | exact |
| `plugin/scripts/stamp-version.mjs` (+ `FRICKPAD_RELEASE_VERSION` override) | utility | transform | `plugin/scripts/stamp-version.mjs` (current) | exact (self-extension) |
| `device/patch-inputplumber.py` (+ `--check` dry-run mode) | utility | file-I/O | `device/patch-inputplumber.py` (current) | exact (self-extension) |
| `src/frickpad/glide.py::find_touchpad` (heuristic upgrade) | utility (device selection) | transform | `src/frickpad/glide.py::find_touchpad` (current) | exact (self-extension) |
| `src/frickpad/evdev.py::DeviceInfo.is_touchpad` (optional touchscreen deprioritization) | model/property | transform | `src/frickpad/evdev.py::DeviceInfo.is_touchpad` (current) | exact (self-extension) |
| `src/frickpad/glide.py:210` ("Migrated" → "Custom 1" label fix) | utility (migration) | transform | same file, `migrate_v1_to_v2` block around line 210 | exact (self-extension) |
| `plugin/defaults/daemon/config.default.json` (NEW, synthesized v2 doc) | config | CRUD (static file) | no existing analog (no v2 fixture checked in) — closest shape reference is the `AppConfig`/`DEFAULT_PRESET` shape in `plugin/main.py` + `src/frickpad/glide.py` | role-match (shape only) |
| `.github/workflows/release.yml` (NEW) | config (CI) | batch | none in-repo | no analog — use RESEARCH.md's cited `aarron-lee/SimpleDeckyTDP` example |
| `INSTALL.md` (NEW) | docs | — | `device/MIGRATION-frickpad.md`, `setup.md` §8-10 (tone/structure reference) | role-match |

## Pattern Assignments

### `plugin/main.py` — new verbs `install_daemon`, `uninstall_daemon`, `fix_touchpad` (controller, request-response)

**Analog:** same file, existing `toggle_service`/`save_config`/`get_state` (lines 397-467)

**Imports pattern** (lines 26-37) — nothing new needed; reuse existing stdlib imports (`asyncio`, `json`, `os`, `tempfile`) and add `shutil` for `copytree`/`rmtree`:
```python
import asyncio
import json
import logging
import os
import shutil   # NEW — copytree/rmtree for install/uninstall
import tempfile
```

**Module constants pattern** (lines 63-79) — extend with hardcoded, never-RPC-derived paths (Common Pitfalls #4 in RESEARCH.md):
```python
CONFIG_PATH_ENV = "FRICKPAD_CONFIG_PATH"
DEFAULT_CONFIG_PATH = "/home/deck/frickpad/config.json"  # D-25

# NEW, same pattern:
DAEMON_DIR_ENV = "FRICKPAD_DAEMON_DIR"
DAEMON_DIR = "/home/deck/frickpad"
UNIT_FILE_PATH = "/etc/systemd/system/frickpad.service"
```

**Core RPC verb shape — lock + try/except + never raise across RPC** (lines 414-467, `toggle_service`/`save_config`):
```python
async def toggle_service(self, on: bool) -> dict:
    async with self._lock:
        try:
            verbs = ("start", "enable") if on else ("stop", "disable")
            for verb in verbs:
                rc, out, err = await _run_command_with_timeout(SYSTEMCTL, verb, UNIT)
                if rc != 0:
                    return {"ok": False, "error": err.strip() or f"systemctl {verb} {UNIT} failed"}
            return {"ok": True}
        except Exception as e:
            _log_error(f"toggle_service failed: {e}")
            return {"ok": False, "error": str(e)}
```
`install_daemon`/`uninstall_daemon`/`fix_touchpad` must follow this exact shape: `async with self._lock:`, try/except wrapping the whole body, `{"ok": True}` / `{"ok": False, "error": ...}` return, never a raised exception across the RPC boundary (D-13).

**Subprocess pattern — absolute paths, sanitized env, bounded timeout** (lines 319-336, 364-375):
```python
async def run_command(*argv: str, timeout: float = SUBPROCESS_TIMEOUT) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *argv, env=SANITIZED_ENV,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return -1, "", f"command timed out after {timeout}s: {' '.join(argv)}"
    return proc.returncode, stdout.decode(), stderr.decode()
```
Reuse `run_command`/`_run_command_with_timeout`/`_command_runner` indirection unchanged for `systemctl enable --now frickpad`, `systemctl disable`, `kwriteconfig6 ...`, and invoking the vendored `patch-inputplumber.py` (`--check` for `fix_touchpad`'s detection half, no-flag for the fix half). Never build argv with string interpolation/shell.

**Atomic write + permission-preserving pattern** (lines 166-239, `_apply_target_perms` + `atomic_write_json`) — reuse verbatim for writing the synthesized default `config.json` during `install_daemon` (must land `deck:deck 0644`, not root-owned, since the backend runs with the `root` flag):
```python
def atomic_write_json(path: str, data: dict) -> None:
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".frickpad-plugin-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        _apply_target_perms(tmp, path)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
```

**`get_state` extension pattern** (lines 397-412) — add `installed`/`touchpad_blocked` fields to the same single-round-trip payload, don't add a new polling verb:
```python
async def get_state(self) -> dict:
    try:
        installed = os.path.isdir(DAEMON_DIR)
        service = await get_service_status()
        config = read_config(self._config_path) if installed else None
        touchpad_blocked = await _check_touchpad_blocked()  # shells out to patch script --check
        return {
            "ok": True,
            "installed": installed,
            "touchpad_blocked": touchpad_blocked,
            "version": self._version,
            "service": service,
            "config": config,
        }
    except Exception as e:
        _log_error(f"get_state failed: {e}")
        return {"ok": False, "error": str(e)}
```

**Uninstall wipe pattern (D-50, Pitfall #4)** — hardcoded constant only, never a composed path:
```python
async def uninstall_daemon(self) -> dict:
    async with self._lock:
        try:
            await _run_command_with_timeout(SYSTEMCTL, "stop", UNIT)
            await _run_command_with_timeout(SYSTEMCTL, "disable", UNIT)
            if os.path.exists(UNIT_FILE_PATH):
                os.remove(UNIT_FILE_PATH)  # literal constant, never a variable
            if os.path.isdir(DAEMON_DIR):
                shutil.rmtree(DAEMON_DIR)  # literal constant, never a variable
            return {"ok": True}
        except Exception as e:
            _log_error(f"uninstall_daemon failed: {e}")
            return {"ok": False, "error": str(e)}
```

**Existing `_uninstall` no-op — DO NOT TOUCH** (lines 480-484):
```python
async def _uninstall(self) -> None:
    _log_info(
        "plugin uninstalling -- the daemon and its saved tuning are "
        "intentionally left untouched"
    )
```
D-49 requires this stays exactly as-is; the new explicit `uninstall_daemon` RPC verb is a completely separate code path the panel calls on a button tap, never wired into this Decky lifecycle hook.

---

### `plugin/src/index.tsx` — install-only view, fix-touchpad banner, icon swap (component, request-response)

**Analog:** same file, existing `Content()` (lines 58-503)

**Callable pattern** (lines 52-56) — extend the same `callable<>` declarations:
```typescript
const getState = callable<[], State>("get_state");
const toggleService = callable<[on: boolean], Result>("toggle_service");
const saveConfig = callable<[config: Record<string, unknown>], Result>("save_config");
// NEW, same shape:
const installDaemon = callable<[], Result>("install_daemon");
const uninstallDaemon = callable<[], Result>("uninstall_daemon");
const fixTouchpad = callable<[], Result>("fix_touchpad");
```

**State type extension** (lines 39-45):
```typescript
type State = {
  ok: boolean;
  installed?: boolean;        // NEW
  touchpad_blocked?: boolean; // NEW
  version?: string;
  service?: ServiceState;
  config?: ConfigDoc;
  error?: string;
};
```

**Mutation handler shape — toast on failure, always `await refresh()` after** (lines 169-182, `onToggleService`):
```typescript
async function onToggleService(next: boolean) {
  try {
    const result = await toggleService(next);
    if (!result.ok) {
      toaster.toast({ title: "FrickPad", body: result.error ?? "toggle failed" });
    }
  } catch (e) {
    toaster.toast({ title: "FrickPad", body: `toggle_service RPC failed: ${String(e)}` });
  }
  await refresh();
}
```
`onInstallDaemon`/`onUninstallDaemon`/`onFixTouchpad` must follow this exact shape — never-optimistic UI (BCK-02), same toast title `"FrickPad"`, same never-throw-across-catch, same mandatory `await refresh()` afterward so the panel transitions view state from the backend's own next `get_state()` truth, not a locally-assumed result.

**Conditional view branching pattern** (lines 351-355, service error row) — the install-only view (D-44) branches the same way:
```tsx
{state?.service?.error && (
  <PanelSectionRow>
    <div>Status unavailable: {state.service.error}</div>
  </PanelSectionRow>
)}
```
Apply this shape for: `state?.installed === false` → render status line + Install button + hint only (hide all tuning controls); `state?.touchpad_blocked === true` → render the one-tap "Fix touchpad" banner (D-47) above/alongside the existing controls.

**Icon swap** (line 4, 510):
```tsx
import { FaWind } from "react-icons/fa";
// ...
icon: <FaWind />,
```
Replace both with `FaMousePointer` (verified present in the pinned `react-icons@5.3.0`, per RESEARCH.md):
```tsx
import { FaMousePointer } from "react-icons/fa";
// ...
icon: <FaMousePointer />,
```

**Plugin definition (name display)** (lines 505-512) — no structural change needed since `title`/`name` already read `"FrickPad"`; only `plugin.json`'s JSON field needs the D-58 edit.

---

### `plugin/plugin.json` (config)

**Analog:** current file (verbatim, full file — only one field changes)
```json
{
  "name": "frickpad",
  "author": "inkie",
  "flags": ["root"],
  "api_version": 1,
  "publish": {
    "tags": ["utility"],
    "description": "Touchpad flick inertia control for Legion Go 2 -- toggle the FrickPad daemon and tune its physics from the QAM."
  }
}
```
Change only `"name": "frickpad"` → `"name": "FrickPad"`. Per RESEARCH.md's source-verified finding, this does NOT require any device-side directory/log migration — `deploy-plugin.sh`'s rsync target (`homebrew/plugins/frickpad`, lowercase) is unaffected and unrenamed in this phase.

---

### `plugin/scripts/stamp-version.mjs` — clean-semver override (utility, transform)

**Analog:** same file, `buildVersionString()` (lines 66-74)
```javascript
function buildVersionString() {
  const pkgVersion = readPackageVersion();
  const sha = gitShortSha();
  const dirty = isDirty();
  if (dirty) {
    return `${pkgVersion}+${sha}-dirty.${utcTimestamp()}`;
  }
  return `${pkgVersion}+${sha}`;
}
```
Extend per RESEARCH.md's Code Examples (D-56):
```javascript
function buildVersionString() {
  const releaseOverride = process.env.FRICKPAD_RELEASE_VERSION;
  if (releaseOverride && /^\d+\.\d+\.\d+$/.test(releaseOverride)) {
    return releaseOverride; // clean "X.Y.Z" -- no +sha suffix (D-56)
  }
  const pkgVersion = readPackageVersion();
  const sha = gitShortSha();
  const dirty = isDirty();
  if (dirty) {
    return `${pkgVersion}+${sha}-dirty.${utcTimestamp()}`;
  }
  return `${pkgVersion}+${sha}`;
}
```
The rest of the file (writing `version.txt` + `src/version.ts` from the single `version` value, lines 76-85) is untouched — one script remains the single source of truth for both outputs (Don't Hand-Roll table).

---

### `device/patch-inputplumber.py` — `--check` dry-run mode (utility, file-I/O)

**Analog:** same file, `main()` (lines 36-56)
```python
def main() -> int:
    src = open(CONF).read()
    out, n_block = PATTERN.subn("", src)
    out, n_target = re.subn(r"^  - touchpad\n", "", out, flags=re.M)
    if n_block == 0 and n_target == 0:
        print("already patched — nothing to change")
        return 0
    if not os.path.exists(BACKUP):
        shutil.copy(CONF, BACKUP)
    subprocess.run(["steamos-readonly", "disable"], check=True)
    try:
        open(CONF, "w").write(out)
    finally:
        subprocess.run(["steamos-readonly", "enable"], check=True)
    subprocess.run(["systemctl", "restart", "inputplumber"], check=True)
    print(f"patched {CONF} ...")
    return 0
```
Extend per RESEARCH.md's Code Examples: add `--check` (read-only, no `steamos-readonly`/systemd calls) that computes the same `n_block`/`n_target` via `PATTERN.subn`/`re.subn` on a read-only copy of `src` and exits 0 ("patched") or 1 ("blocked") without ever writing `CONF` or touching `steamos-readonly`/`systemctl`. The regex/patch logic itself (`PATTERN`, the `re.subn` calls) must not be duplicated in `plugin/main.py` — the backend only shells out to this script with `--check` and interprets the exit code (Don't Hand-Roll table, "Re-blocked-touchpad detection" row).

---

### `src/frickpad/glide.py::find_touchpad` — device-selection heuristic (utility, transform)

**Analog:** same function (lines 680-687)
```python
def find_touchpad(cfg: AppConfig) -> evdev.DeviceInfo | None:
    for info in evdev.scan_devices():
        if not info.is_touchpad:
            continue
        if cfg.device_filter and cfg.device_filter not in info.name:
            continue
        return info
    return None
```
D-53's heuristic (name-substring preference for "Touchpad", deprioritize touchscreen-like devices) is additive to this loop — keep `device_filter`'s override behavior exactly as-is (it must still short-circuit/narrow the candidate set first), then rank/prefer among the `is_touchpad`-passing candidates by name match before falling back to the first match. `evdev.DeviceInfo.is_touchpad` (below) stays the hard gate; this function only changes *selection order* among devices that already pass it.

### `src/frickpad/evdev.py::DeviceInfo.is_touchpad` (optional touchscreen deprioritization signal)

**Analog:** same property (lines 109-115)
```python
@property
def is_touchpad(self) -> bool:
    return (
        ABS_MT_POSITION_X in self.abs_codes
        and ABS_MT_POSITION_Y in self.abs_codes
        and BTN_TOUCH in self.key_codes
    )
```
If a touchscreen-vs-touchpad distinction beyond name-substring is needed, this dataclass (`DeviceInfo`, lines 102-115) is where an additional derived property (e.g. `looks_like_pointer`) would be added — same `abs_codes`/`key_codes` set-membership style as the existing property, no new ioctl calls per RESEARCH.md Assumption A1 (name-substring alone is sufficient, "low-risk" per D-53).

---

### `src/frickpad/glide.py:210` — "Migrated" label fix (utility, migration)

**Analog:** same file, migration block around line 210 (`migrate_v1_to_v2`)
```python
custom1["label"] = "Migrated"
```
Change the literal string to `"Custom 1"` (D-59) — matches the already-corrected label the RESEARCH.md's Runtime State Inventory confirms exists in the repo's own example fixture. This is a one-line literal change with no structural pattern to copy beyond itself.

---

### `plugin/defaults/daemon/config.default.json` (NEW — no in-repo analog)

**No analog found.** RESEARCH.md's Pitfall #2 explicitly warns against shipping `device/config.legion-go-2.json` verbatim (it's a v1 archival fixture with `_comment` marking it as such, and it still carries the wrong `"Migrated"` label). Synthesize a fresh v2 document instead, matching the shape `validate_structural`/`default_preset_violation` in `plugin/main.py` (lines 242-313) accept:
```json
{
  "version": 2,
  "active_preset": "custom1",
  "mode_presets": null,
  "presets": {
    "custom1": {
      "label": "Custom 1",
      "flick_threshold": 2500.0,
      "friction": 3.0,
      "speed_scale": 0.85,
      "curve": 1.0,
      "stop_speed": 30.0,
      "max_speed": 8000.0,
      "tap_click_in_gamescope": true
    }
  }
}
```
(Field names/types must match `DEFAULT_PRESET`'s shape in `plugin/main.py` lines 84-93 and `PRESET_IDS`/`CUSTOM_PRESET_IDS` in the same file; values are the Legion-tuned physics per D-52/RESEARCH.md Pitfall #2's exact numbers.) This file is written into `~/frickpad/config.json` by `install_daemon` via the `atomic_write_json` pattern above — it is a build-time-baked payload, never itself the target of an RPC call.

---

### `.github/workflows/release.yml` (NEW — no in-repo analog)

**No analog found in this repo.** RESEARCH.md cites a real, verified working example: `aarron-lee/SimpleDeckyTDP`'s `.github/workflows/release.yml` (tag-push trigger, `actions/checkout@v4` + `actions/setup-node@v4` + `pnpm/action-setup@v4` pinned to pnpm 9, a build job uploading the zip as a workflow artifact via `actions/upload-artifact@v4`, and a separate `publish` job gated on `startsWith(github.ref, 'refs/tags/v')` using `softprops/action-gh-release@v2` with `permissions: contents: write` declared explicitly).

The packaging step itself should mirror `deploy-plugin.sh`'s curated file list (lines 39-41) rather than zipping the whole `plugin/` tree (RESEARCH.md Pattern 2 / Pitfall #7):
```bash
# adapted from deploy-plugin.sh's RSYNC_ARGS array
STAGE=out/FrickPad
mkdir -p "$STAGE"
cp -r plugin/dist plugin/main.py plugin/plugin.json plugin/package.json plugin/version.txt "$STAGE/"
cp -r plugin/defaults/daemon "$STAGE/daemon"
cd out && zip -r ../frickpad.zip FrickPad
```
CI must set `FRICKPAD_RELEASE_VERSION` (stripped of leading `v`) from `github.ref_name` before `pnpm run build`, matching `stamp-version.mjs`'s extended override above (D-56).

---

### `INSTALL.md` (NEW — docs)

**Analog (tone/structure reference, not copy-paste):** `device/MIGRATION-frickpad.md` (ordering-constraint runbook style) and `setup.md` §8-10 (KDE flat-profile / InputPlumber background source material, per canonical_refs). No code excerpt to extract — this is prose; follow the existing docs' plain numbered-steps style and the D-54 positioning language ("built and verified on Legion Go 2 + SteamOS; other devices with a raw multitouch touchpad may work via `device_filter` — unsupported but welcome").

---

## Shared Patterns

### RPC verb discipline (lock + never-raise + never-optimistic)
**Source:** `plugin/main.py` lines 397-467 (`get_state`, `toggle_service`, `save_config`)
**Apply to:** `install_daemon`, `uninstall_daemon`, `fix_touchpad`
```python
async with self._lock:
    try:
        ...
        return {"ok": True}
    except Exception as e:
        _log_error(f"<verb> failed: {e}")
        return {"ok": False, "error": str(e)}
```
Never raise across the RPC boundary (D-13); serialize every mutating verb through the single `self._lock` alongside `toggle_service`/`save_config` (D-24) since install/uninstall now also touch the unit and (transitively) `config.json`.

### Subprocess execution (absolute paths, sanitized env, bounded timeout, no shell)
**Source:** `plugin/main.py` lines 65-68, 319-336, 361-375 (`SYSTEMCTL`, `SANITIZED_ENV`, `run_command`, `_run_command_with_timeout`, `_command_runner`)
**Apply to:** every new privileged subprocess call (`systemctl enable --now`, `systemctl disable`, `kwriteconfig6`, invoking the vendored patch script)
```python
SYSTEMCTL = "/usr/bin/systemctl"
SANITIZED_ENV = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C"}
SUBPROCESS_TIMEOUT = 5.0
```
Always absolute binary paths, list-form argv (never shell string interpolation), the shared `SANITIZED_ENV`, and a bounded timeout via `_run_command_with_timeout` — this is the single most load-bearing shared convention across every new privileged verb in this phase (V4 Access Control / Elevation-of-Privilege mitigation per RESEARCH.md's Security Domain section).

### Atomic, permission-preserving file writes
**Source:** `plugin/main.py` lines 166-239 (`_apply_target_perms`, `atomic_write_json`)
**Apply to:** the config.json write inside `install_daemon`
Same-directory `tempfile.mkstemp` + `os.replace`, with `_apply_target_perms` called before the replace so the file is never observable with the wrong owner/mode.

### Frontend mutation handler shape (toast-on-failure, always-refresh)
**Source:** `plugin/src/index.tsx` lines 169-182, 184-197, 247-268 (`onToggleService`, `doSave`, `saveImmediate`)
**Apply to:** `onInstallDaemon`, `onUninstallDaemon`, `onFixTouchpad`
try/catch around the `callable()` call, `toaster.toast({ title: "FrickPad", body: ... })` on failure only, then unconditional `await refresh()` — the panel's next view state comes from the backend's own re-read, never from an assumed result (BCK-02 / D-32 precedent).

### Hardcoded-constant-only deletion targets (no RPC-derived paths)
**Source:** `plugin/main.py` line 71 (`DEFAULT_CONFIG_PATH` pattern) + RESEARCH.md Common Pitfall #4
**Apply to:** `uninstall_daemon`'s `shutil.rmtree`/`os.remove` calls
`DAEMON_DIR` and `UNIT_FILE_PATH` must be module-level literal constants (with an env-var override mirroring `CONFIG_PATH_ENV`/`FRICKPAD_CONFIG_PATH` for tests), never composed from RPC input, config content, or any variable not traceable directly to these constants.

### `_uninstall` no-op stays untouched
**Source:** `plugin/main.py` lines 469-484
**Apply to:** confirm no new code path wires `install_daemon`/`uninstall_daemon` into this Decky lifecycle hook — it must remain the deliberate no-op it already is (D-49).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `plugin/defaults/daemon/config.default.json` | config | CRUD (static) | No v2 fixture is checked into the repo yet — synthesize per Pitfall #2's exact values, matching `DEFAULT_PRESET`'s shape in `plugin/main.py` |
| `.github/workflows/release.yml` | config (CI) | batch | No existing workflow in this repo; use RESEARCH.md's cited external example (`aarron-lee/SimpleDeckyTDP`) as the structural reference instead of an in-repo analog |

## Metadata

**Analog search scope:** `plugin/`, `src/frickpad/`, `device/`, repo root (`deploy-plugin.sh`), `.github/` (confirmed absent)
**Files scanned:** `plugin/main.py`, `plugin/plugin.json`, `plugin/src/index.tsx`, `plugin/scripts/stamp-version.mjs`, `deploy-plugin.sh`, `src/frickpad/glide.py`, `src/frickpad/evdev.py`, `device/patch-inputplumber.py`, `device/frickpad.service`
**Pattern extraction date:** 2026-07-30
