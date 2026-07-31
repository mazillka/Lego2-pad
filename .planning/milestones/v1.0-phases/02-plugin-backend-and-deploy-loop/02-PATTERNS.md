# Phase 2: Plugin backend and deploy loop - Pattern Map

**Mapped:** 2026-07-30
**Files analyzed:** 12
**Analogs found:** 8 / 12 (in-repo) + 4 template-shape files (no in-repo analog, use RESEARCH.md/CLAUDE.md examples verbatim)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|--------------------|------|-----------|-----------------|----------------|
| `plugin/main.py` (`Plugin` class + pure functions) | controller / service (RPC dispatch + subprocess orchestration) | request-response (RPC verbs) + event-driven (systemd/file) | `src/ggglide/glide.py` (`AppConfig.load`, `ConfigHolder`, `install_sighup_reload`) | role-match (sync→async translation needed) |
| `plugin/main.py::atomic_write_json` (or `_atomic_write`) | utility | file-I/O | `src/ggglide/glide.py::migrate_v1_to_v2`'s `_atomic_write` helper (lines 135-149) | exact idiom match |
| `plugin/main.py::_validate_structural` / default-preset-immutability check | utility | transform (validation) | `src/ggglide/glide.py::AppConfig.load` (lines 254-375, esp. 316-330 "default" handling) | role-match (daemon does full validation; plugin does structural subset) |
| `plugin/main.py::_run` / `_run_systemctl` (subprocess wrapper) | utility | event-driven (process control) | No in-repo analog (daemon has no subprocess calls) — use RESEARCH.md Code Examples verbatim | no analog |
| `plugin/main.py::parse_show_output` / `get_service_status` | transform/utility | transform | No in-repo analog — use RESEARCH.md Code Examples verbatim | no analog |
| `tests/test_plugin_backend.py` | test | CRUD (pure-function tests) | `tests/test_config.py` | exact match (pytest conventions, tmp_path, caplog) |
| `deploy-plugin.sh` | config/utility (build+deploy script) | batch | `deploy.sh` | exact match (rsync/ssh idiom to extend) |
| `plugin/plugin.json` | config | — | No in-repo analog — use RESEARCH.md Pattern 2 / CLAUDE.md verbatim | no analog (template shape) |
| `plugin/package.json` | config | — | No in-repo analog — use CLAUDE.md Installation block verbatim | no analog (template shape) |
| `plugin/rollup.config.js` | config | — | No in-repo analog — use CLAUDE.md/RESEARCH.md one-liner verbatim | no analog (template shape) |
| `plugin/src/index.tsx` | component (minimal smoke panel) | request-response (RPC calls) | No in-repo analog — use RESEARCH.md Pattern 1 code example verbatim | no analog (new frontend surface) |
| `plugin/scripts/stamp-version.mjs` | utility (build step) | transform | No in-repo analog — new zero-dependency Node script per RESEARCH.md Alternatives Considered | no analog |

## Pattern Assignments

### `plugin/main.py` — `Plugin` class (controller) + pure functions (service/utility)

**Analog:** `src/ggglide/glide.py`

**Why this analog:** `glide.py` is the only in-repo example of (a) config load/validate/reload orchestration, (b) an atomic-write idiom, and (c) a clean split between pure logic and I/O-touching entry points — exactly the shape D-26 requires (pure functions importable without `decky`, thin class wrapping them). It is synchronous; the plugin must translate every I/O touchpoint to `asyncio`, per D-23/BCK-05 (Anti-Pattern 2 in RESEARCH.md — never carry over blocking `subprocess.run`/blocking file I/O).

**Module docstring / header convention** (glide.py lines 1-11):
```python
"""ggglide daemon: touchpad flick -> cursor inertia.
...
Config is a v2 preset schema (AppConfig + Preset) held lock-free in a
ConfigHolder and hot-swapped on SIGHUP -- see install_sighup_reload().
"""
from __future__ import annotations

import ...

log = logging.getLogger("ggglide")
```
Mirror this shape in `plugin/main.py`: a module docstring explaining the RPC contract, `from __future__ import annotations`, stdlib-only imports, and a module logger — but the plugin backend must guard the `decky` import so pure functions stay testable (D-26):
```python
try:
    import decky
except ImportError:  # importable on the Mac for pytest
    decky = None
```

**Constants-mirroring pattern** (glide.py lines 51-95, `PRESET_IDS`, `DEFAULT_PRESET`, `BOUNDS`): the plugin duplicates these exact constants as data (per CONTEXT.md's Reusable Assets note — "duplicated as data, not imported, since the plugin ships as a separate directory tree"). Copy the literal values:
```python
PRESET_IDS = ("default", "custom1", "custom2", "custom3")
DEFAULT_PRESET = {
    "label": "Default", "flick_threshold": 1000.0, "friction": 3.0,
    "speed_scale": 0.15, "curve": 1.0, "stop_speed": 30.0,
    "max_speed": 8000.0, "tap_click_in_gamescope": True,
}
```
A sync test (per CONTEXT.md: "keep the constants in sync via a test that reads both") should import both `ggglide.glide.DEFAULT_PRESET`/`PRESET_IDS` (via `pytest.ini`'s `pythonpath = src`) and the plugin's copies and assert equality — see Test pattern below.

**Default-preset-refusal pattern** (glide.py lines 316-330 — the daemon's own handling of `presets.default`, which the plugin's D-18 must mirror in spirit but invert in behavior: daemon *drops+logs*, plugin *refuses+errors*):
```python
# glide.py (daemon behavior -- drop and log, D-09 lenient)
if "default" in presets_data:
    presets_data.pop("default")
    log.info("presets.default in config.json is ignored -- the "
              "default preset is built in and cannot be overridden")
```
Plugin's `save_config` must NOT drop silently (D-18 requires refusal):
```python
# plugin/main.py -- structural check, refuse not strip (D-18)
incoming_default = config.get("presets", {}).get("default")
if incoming_default is not None and incoming_default != DEFAULT_PRESET:
    return {"ok": False, "error": "the 'default' preset cannot be modified"}
```

**Atomic write pattern — copy directly** (glide.py lines 135-149, `_atomic_write` inside `migrate_v1_to_v2`):
```python
directory = os.path.dirname(os.path.abspath(path)) or "."

def _atomic_write(target: str, raw: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".ggglide-migrate-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
```
Adapt for the plugin (RESEARCH.md's `atomic_write_json`, same idiom, JSON-specific and synchronous — file I/O this small does not need to move off the event loop per RESEARCH.md, but D-23's spirit says keep it fast/non-blocking; if made async, wrap with `asyncio.to_thread` or keep the write direct since `os.replace` is effectively instantaneous):
```python
def atomic_write_json(path: str, data: dict) -> None:
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".ggglide-plugin-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
```
Use `prefix=".ggglide-plugin-"` (distinct from the daemon's `.ggglide-migrate-`) so any leftover temp files are traceable to their writer.

**Error handling / never-raise-across-RPC pattern** (no direct daemon analog — glide.py's `load_or_default` is the closest philosophical match: catch broadly, log, return a safe fallback instead of propagating):
```python
# glide.py load_or_default (lines 393-404) -- catch-log-fallback shape
try:
    return cls.load(path)
except Exception as e:
    log.error("config load failed at startup, starting on the "
              "built-in default preset: %s", e)
    return cls(...)
```
Apply the same catch-log-return shape to every RPC verb per D-13, but return a dict instead of a fallback object:
```python
async def get_state(self) -> dict:
    try:
        ...
        return {"ok": True, "version": version, "service": service, "config": config}
    except Exception as e:
        decky.logger.error("get_state failed: %s", e)
        return {"ok": False, "error": str(e)}
```

**Async subprocess + lock pattern (no in-repo analog):** use RESEARCH.md's Code Examples verbatim (`_run`, `parse_show_output`, `get_service_status`, `Pattern 3`'s `toggle_service`/`save_config` with `asyncio.Lock`) — these are already phase-specific, reviewed, and cite official `systemctl show -p` docs. Do not reinvent.

---

### `tests/test_plugin_backend.py` (test, CRUD pure-logic)

**Analog:** `tests/test_config.py`

**Conventions to copy:**
- Import shape (test_config.py lines 1-10): `import json`, `from pathlib import Path`, `import pytest`, then `import ggglide.glide as g` / `from ggglide.glide import ...`. For the plugin backend, since `pytest.ini`'s `pythonpath = src` does NOT cover `plugin/` (RESEARCH.md Assumption A3), add a `sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugin"))` at the top of the test file, OR add `plugin` to `pytest.ini`'s `pythonpath` line (planner's choice — either is mechanical).
- `tmp_path`-based fixture pattern for config file tests (test_config.py lines 22-33, `test_partial_override`): write a JSON doc to `tmp_path / "cfg.json"` via `p.write_text(json.dumps({...}))`, then call the function under test with `str(p)`.
- `pytest.raises(ValueError, match="...")` for strict-failure assertions (lines 111-115, `test_unknown_active_preset_raises_valueerror`).
- `caplog.at_level("INFO")` / `caplog.at_level("ERROR")` for log-line assertions (lines 168-176, `test_stray_top_level_key_ignored_and_logged`).
- A dedicated "constants stay in sync" test, following the file's own convention of one-assertion-per-invariant tests (e.g. `test_preset_ids_are_fixed_and_ordered`, lines 43-44):
```python
def test_plugin_constants_match_daemon_constants():
    import ggglide.glide as daemon
    import main as plugin  # plugin/main.py, via sys.path insert above
    assert plugin.PRESET_IDS == daemon.PRESET_IDS
    for f in ("flick_threshold", "friction", "speed_scale", "curve",
              "stop_speed", "max_speed", "tap_click_in_gamescope"):
        assert plugin.DEFAULT_PRESET[f] == getattr(daemon.DEFAULT_PRESET, f)
```
- Test the pure functions directly (`atomic_write_json`, `parse_show_output`, `_validate_structural`, the default-preset-refusal check) exactly as `test_config.py` tests `AppConfig.load` directly — never through the `Plugin`/`decky`-touching class, matching D-26.

---

### `deploy-plugin.sh` (config/utility, batch)

**Analog:** `deploy.sh`

**Imports/header pattern** (deploy.sh lines 1-6):
```bash
#!/usr/bin/env bash
# Deploy ggglide sources to the device. Usage:
#   GLIDE_HOST=deck@192.168.1.42 ./deploy.sh
set -euo pipefail

HOST="${GLIDE_HOST:-deck@steamdeck.local}"
```
Copy this exact preamble shape for `deploy-plugin.sh` (per D-19/D-21, reuse the `GLIDE_HOST` env-var override convention — CONTEXT.md's canonical_refs explicitly says "GLIDE_HOST env var; device host is deck@192.168.50.76" so keep the same variable name for consistency, defaulting per this phase's host).

**rsync core pattern** (deploy.sh lines 8-12):
```bash
# Note: no --delete, so files renamed/removed on the mac will linger on the device.
rsync -av \
  --exclude='__pycache__' --exclude='.DS_Store' \
  src/ device config.example.json setup.md \
  "$HOST:ggglide/"
```
Extend with a curated file list for the plugin (per RESEARCH.md's Pitfall 4 and D-19's explicit file list — `dist/`, `main.py`, `plugin.json`, `package.json`, `version.txt`), targeting `homebrew/plugins/ggglide/` instead of `ggglide/`, and add `--exclude='node_modules'` per Pitfall 4:
```bash
rsync -a --exclude='node_modules' --exclude='.DS_Store' --exclude='.git' \
  plugin/dist plugin/main.py plugin/plugin.json plugin/package.json plugin/version.txt \
  "$HOST:homebrew/plugins/ggglide/"
```

**Trailer / operator-facing echo pattern** (deploy.sh lines 14-17):
```bash
echo
echo "Deployed to $HOST:~/ggglide/"
echo "Diagnostics:  ssh -t $HOST 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.diag'"
echo "Run daemon:   ssh -t $HOST 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.glide'"
```
Mirror this echo-block convention at the end of `deploy-plugin.sh`, but replace the final lines with the DEPLOYED/BUILT staleness check output (D-22, RESEARCH.md's deploy script skeleton) instead of static diagnostic hints — the staleness check *is* this script's diagnostic output.

**New elements deploy.sh has no analog for** (build step, `ssh -t ... sudo systemctl restart plugin_loader`, version grep) — use RESEARCH.md's "Minimal deploy script skeleton" code block verbatim as the starting structure, noting Open Question #1 (exact log path/grep command needs on-device confirmation before finalizing — flag this as an early implementation task, not a blocker for writing the script's structure).

---

### `plugin/plugin.json`, `plugin/package.json`, `plugin/rollup.config.js` (config, template shapes)

**No in-repo analog exists** — these are brand-new files following the decky-plugin-template shape. Use these sources verbatim, already vetted in CLAUDE.md/RESEARCH.md:

`plugin.json` (RESEARCH.md Pattern 2):
```json
{
  "name": "ggglide",
  "author": "you",
  "flags": ["root"],
  "api_version": 1,
  "publish": { "tags": ["utility"], "description": "Touchpad inertia control" }
}
```

`package.json` — must include `"type": "module"` (paired with `api_version: 1`, CLAUDE.md Version Compatibility table) and the exact locked dependency versions from CLAUDE.md's Installation block: `@decky/api@^1.1.3` (runtime), `@decky/ui@^4.11.0`, `@decky/rollup@^1.0.2`, `rollup@^4.53.3`, `typescript@^5.6.2`, `@types/react@19.1.1`/`@types/react-dom@19.1.1` (exact, dev), `react-icons@^5.3.0`, `tslib@^2.7.0`, plus `pnpm.peerDependencyRules.ignoreMissing: ["react","react-dom"]`.

`rollup.config.js` (CLAUDE.md Recommended Project Structure / RESEARCH.md):
```js
import deckyPlugin from "@decky/rollup";
export default deckyPlugin({});
```

---

### `plugin/src/index.tsx` (component, request-response)

**No in-repo analog** (first frontend file in this repo) — use RESEARCH.md's Pattern 1 code example verbatim as the structural template:
```typescript
import { callable, toaster } from "@decky/api";

type ServiceState = { active: boolean; enabled: boolean; pid: number };
type State = { ok: boolean; version: string; service: ServiceState; config: Record<string, unknown> };

const getState = callable<[], State>("get_state");
const toggleService = callable<[on: boolean], { ok: boolean; error?: string }>("toggle_service");
const saveConfig = callable<[config: Record<string, unknown>], { ok: boolean; error?: string }>("save_config");

async function onToggle(next: boolean) {
  const result = await toggleService(next);
  if (!result.ok) {
    toaster.toast({ title: "ggglide", body: result.error ?? "toggle failed" });
    return;
  }
  const state = await getState();  // re-derive truth, never optimistic (D-12)
}
```
Wrap in `definePlugin(...)` per `@decky/ui`'s `PanelSection`/`PanelSectionRow`/`ButtonItem` components (CLAUDE.md Stack Patterns by Variant) — minimal smoke surface only, per Claude's Discretion in CONTEXT.md: enough buttons/fields to invoke all 3 verbs and display raw results, not the full Phase 3 panel design.

**Critical: `result.ok` check, not try/catch** (RESEARCH.md's explicit note on Pattern 1) — because D-13 guarantees verbs never raise, the frontend must branch on `result.ok`, not wrap the `callable()` call in try/catch.

---

## Shared Patterns

### Atomic file write (config persistence)
**Source:** `src/ggglide/glide.py` lines 135-149 (`_atomic_write` inside `migrate_v1_to_v2`)
**Apply to:** `plugin/main.py`'s `save_config` / `atomic_write_json`
Same-directory `tempfile.mkstemp` + `os.replace`, cleanup temp file on any exception via `except BaseException` + `os.unlink`. This is the single most load-bearing pattern to copy exactly — D-15 explicitly requires mirroring it.

### Never-raise, structured-result error handling
**Source:** `src/ggglide/glide.py` lines 393-404 (`AppConfig.load_or_default`) — catch-log-return-fallback shape, generalized
**Apply to:** All three RPC verbs in `plugin/main.py` (`get_state`, `toggle_service`, `save_config`)
Every verb wraps its body in `try/except Exception`, logs via `decky.logger.error`, and returns `{"ok": False, "error": str(e)}` instead of propagating — D-13's hard requirement, extending the daemon's existing catch-log philosophy into RPC-shaped returns.

### Structural validation only, daemon stays authority
**Source:** `src/ggglide/glide.py` lines 254-375 (`AppConfig.load`'s two-severity validation: strict `ValueError` vs lenient log-and-continue)
**Apply to:** `plugin/main.py`'s `_validate_structural` (D-16)
Do NOT port the full bounds-checking/type-coercion logic — only shape/known-id checks (valid JSON object, known preset slot ids, known top-level keys). The daemon's own `AppConfig.load` (unchanged, untouched this phase) remains the single BOUNDS-enforcing authority; duplicating full validation here would violate ARCHITECTURE.md's Anti-Pattern 1 (explicitly called out in RESEARCH.md).

### rsync/ssh deploy idiom
**Source:** `deploy.sh` (full file, 17 lines)
**Apply to:** `deploy-plugin.sh`
Env-var host override (`GLIDE_HOST`), `set -euo pipefail`, `rsync -a[v]` with explicit excludes and an explicit file list (never a whole-directory sync), trailing operator-facing `echo` diagnostics.

### pytest conventions (tmp_path, caplog, direct pure-function testing)
**Source:** `tests/test_config.py` (full file, 350 lines)
**Apply to:** `tests/test_plugin_backend.py`
`tmp_path`-based JSON fixture files, `pytest.raises(..., match=...)` for strict failures, `caplog.at_level(...)` for log assertions, and — critically — testing pure functions directly rather than through any `decky`-touching wrapper (mirrors `test_config.py` calling `AppConfig.load` directly, never through `main()`/daemon process startup).

## No Analog Found

Files with no close match in the codebase (planner should use RESEARCH.md/CLAUDE.md patterns instead — all already vetted HIGH confidence, not novel):

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `plugin/plugin.json` | config | — | First Decky manifest in repo; template shape fully specified in CLAUDE.md/RESEARCH.md Pattern 2 |
| `plugin/package.json` | config | — | First frontend package manifest; exact locked versions already in CLAUDE.md Installation block |
| `plugin/rollup.config.js` | config | — | One-line preset config, no daemon equivalent exists |
| `plugin/src/index.tsx` | component | request-response | First React/frontend file in repo; RESEARCH.md Pattern 1 is the template |
| `plugin/main.py::_run`/`_run_systemctl`/`parse_show_output`/`get_service_status` | utility/transform | event-driven | Daemon has no subprocess-calling code at all (evdev/uinput only); RESEARCH.md Code Examples section is the authoritative template, already cites `systemctl` man page |
| `plugin/scripts/stamp-version.mjs` | utility | transform | No existing build-step scripts in repo (daemon has no build step); RESEARCH.md's "Alternatives Considered" section specifies the zero-dependency approach |

## Metadata

**Analog search scope:** `/Users/inkie/Desktop/LEGO2` top-level, `src/ggglide/`, `tests/`, repo root scripts (`deploy.sh`, `pytest.ini`)
**Files scanned:** `deploy.sh`, `src/ggglide/glide.py` (full, 782 lines, single read), `pytest.ini`, `tests/test_config.py` (full, 350 lines, single read); directory listing of full repo tree for completeness
**Pattern extraction date:** 2026-07-30
