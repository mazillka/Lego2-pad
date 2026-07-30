# Architecture Research

**Domain:** Decky Loader plugin (Steam Deck / SteamOS) as thin controller over an independent root systemd daemon
**Researched:** 2026-07-30
**Confidence:** HIGH (cross-verified against SteamDeckHomebrew/decky-loader official repo source, SteamDeckHomebrew/decky-plugin-template official source, and a real production root+systemd-adjacent plugin — aarron-lee/SimpleDeckyTDP)

## Standard Architecture

### System Overview

```
┌───────────────────────────────────────────────────────────────────────┐
│                    Steam Game Mode / Desktop (Chromium/CEF UI)         │
│  ┌────────────────────────────────────────────────────────────────┐   │
│  │  ggglide React panel (src/index.tsx, @decky/ui components)     │   │
│  │  - Toggle, preset selector, live sliders, auto-mode section    │   │
│  └───────────────────────────┬────────────────────────────────────┘   │
│                               │ call() / callable()  (@decky/api)      │
│                               │ addEventListener()   (async, one-way   │
│                               │                        backend→frontend)│
├───────────────────────────────┴──────────────────────────────────────┤
│                     decky-loader (plugin_loader.service, root)         │
│  ┌────────────────────────────────────────────────────────────────┐   │
│  │  Local WebSocket RPC router — serializes frontend calls to      │   │
│  │  the matching Python Plugin singleton method; not a new process │   │
│  │  per call, one long-lived asyncio process per plugin.           │   │
│  └───────────────────────────┬────────────────────────────────────┘   │
│                               │ in-process method dispatch              │
│  ┌────────────────────────────▼───────────────────────────────────┐   │
│  │  ggglide backend (plugin/main.py, Plugin class, runs as root    │   │
│  │  because flags:["root"] in plugin.json)                        │   │
│  │  - get_state() / toggle_service() / save_config()               │   │
│  │  - _main / _unload / _uninstall lifecycle hooks                 │   │
│  └───────┬───────────────────────────────────────┬─────────────────┘   │
└──────────┼───────────────────────────────────────┼─────────────────────┘
           │ subprocess: systemctl / systemctl kill │ file write
           ▼                                        ▼
┌─────────────────────┐                 ┌─────────────────────────────┐
│   systemd (PID 1)    │                │  /home/deck/ggglide/config.json│
│  ggglide.service      │◄── SIGHUP ────┤  (owned/shaped by daemon,     │
│  (independent unit,   │                │   plugin only reads/writes    │
│   already root,       │                │   the schema, never invents   │
│   started at boot)    │                │   new fields)                 │
└──────────┬───────────┘                 └─────────────────────────────┘
           │ manages process lifecycle
           ▼
┌───────────────────────────────────────────────────────────────────────┐
│  ggglide daemon (src/ggglide/…, pure stdlib Python, own process)       │
│  - evdev touchpad read, uinput virtual mouse, glide physics            │
│  - SIGHUP handler: reload config, no restart                           │
│  - gamescope-mode poller: auto preset switching                        │
│  - Runs and matters with or without Decky / the plugin present         │
└───────────────────────────────────────────────────────────────────────┘
```

The critical property this diagram must convey: **the plugin is a leaf, not a hub.** The daemon is the persistent, stateful, always-running system. The plugin is a disposable, restartable, optional viewport onto it. Every arrow into the daemon (systemctl, SIGHUP, config.json write) is one-directional and coarse-grained; the plugin never holds a live connection to the daemon and never needs the daemon to know the plugin exists.

### Component Responsibilities

| Component | Responsibility | Typical Implementation |
|-----------|----------------|-------------------------|
| React panel (`src/index.tsx`) | Render controls, debounce slider input, call backend, show toasts on error | `@decky/ui` (`PanelSection`, `PanelSectionRow`, `ToggleField`, `SliderField`, `Dropdown`), `@decky/api` (`call`/`callable`, `toaster`) |
| decky-loader RPC layer | Route frontend `call()` invocations to the right Python method inside the plugin's own asyncio loop; deliver backend `emit()` events back to `addEventListener` | Owned by decky-loader itself — not something this project builds or should try to bypass |
| Plugin backend (`plugin/main.py`) | Translate 3 verbs (get state, toggle service, save config) into `systemctl` calls, a JSON file write, and a `SIGHUP` — **no physics, no validation logic beyond schema shape** | Python `class Plugin`, `async def` methods matching frontend `callable()` names, `asyncio.create_subprocess_exec` for `systemctl`, plain `json.dump` for config |
| systemd | Own process supervision, boot-time start, restart-on-crash, `enable`/`disable` persistence across reboots | Existing `ggglide.service` unit — plugin never touches unit files, only issues verbs against the already-installed unit |
| ggglide daemon | All actual behavior: physics, evdev/uinput, config schema ownership, migration, auto-mode, SIGHUP reload | Independent long-running process; described fully in the daemon's own architecture, out of scope here except as the plugin's one dependency |

## Recommended Project Structure

```
plugin/
├── plugin.json            # name, flags:["root"], api_version:1, publish metadata
├── package.json            # @decky/ui, @decky/api, rollup, typescript devDeps
├── rollup.config.js         # bundles src/index.tsx -> dist/index.js
├── tsconfig.json
├── main.py                  # backend entry point — the Plugin class lives here
└── src/
    └── index.tsx             # single-file frontend: definePlugin + one panel
src/ggglide/…                 # daemon — untouched by plugin work, only consumed
deploy.sh                      # extended: build plugin, rsync to
                                # ~/homebrew/plugins/ggglide, restart plugin_loader
```

### Structure Rationale

- **Flat `plugin/main.py` at plugin root**, not `plugin/backend/src/*` with a compiled binary: the official template has both patterns (simple stdlib-only `main.py` for pure-Python plugins, and a `backend/` + Rust/Go binary path for plugins with a heavier native backend). This project's backend is 3 thin functions with zero third-party dependencies — the simple `main.py` convention is correct and is what the approved design spec already assumes.
- **Single `src/index.tsx`**, not a component tree: the panel is one PanelSection stack rendered top-to-bottom (toggle → preset selector → sliders → save-to-slot → auto-mode → advanced). Splitting into multiple files buys nothing at this size and the official template itself ships a single `index.tsx`.
- **No `py_modules/`**: that convention exists for plugins that vendor third-party Python packages the Deck can't `pip install`. This backend only needs `subprocess`, `json`, and `os` from stdlib — nothing to vendor.
- **No `defaults/` directory**: default physics values are owned and shipped by the daemon (`presets.default` in config v2), not duplicated into the plugin.

## Architectural Patterns

### Pattern 1: `callable()` typed RPC wrapper (frontend) ↔ matching backend method

**What:** `@decky/api` exposes two ways to invoke backend Python: `call(name, ...args)` for one-off calls, and `callable<Args, Return>(name)` to produce a reusable typed function. The backend exposes a matching `async def name(self, ...)` method on the `Plugin` class. Names must match exactly; there is no schema/codegen step.

**When to use:** `callable()` for every stable RPC surface (this project's `get_state`, `toggle_service`, `save_config` — call it once at module scope in `index.tsx` and reuse the returned function).

**Trade-offs:** No compile-time check that the Python method actually exists or that argument order matches — a rename on one side silently breaks the other at runtime. Mitigate by keeping the RPC surface intentionally tiny (3 verbs) and covering it with a manual on-device checklist per the design spec.

**Example (from the official template, adapted to this project's shape):**
```typescript
// src/index.tsx
import { callable, toaster } from "@decky/api";

type State = { service_active: boolean; service_enabled: boolean; config: Record<string, unknown> };

const getState = callable<[], State>("get_state");
const toggleService = callable<[on: boolean], void>("toggle_service");
const saveConfig = callable<[config: Record<string, unknown>], void>("save_config");

// usage
const state = await getState();
try {
  await saveConfig(nextConfig);
} catch (e) {
  toaster.toast({ title: "ggglide", body: String(e) });
}
```
```python
# plugin/main.py
class Plugin:
    async def get_state(self) -> dict: ...
    async def toggle_service(self, on: bool) -> None: ...
    async def save_config(self, config: dict) -> None: ...
```

### Pattern 2: Root-flag backend, no privilege escalation code needed

**What:** `plugin.json` declares `"flags": ["root"]`. decky-loader's own `plugin_loader.service` unit already runs as root on SteamOS; when a plugin sets this flag, its backend process executes with root privileges directly (confirmed by decky's own docs: without the flag the plugin runs as the unprivileged `deck` user resolved via `DECKY_USER`/`DECKY_USER_HOME`; with it, root). This is the same mechanism SimpleDeckyTDP uses to run `systemctl`/hardware-tuning commands without a password prompt.

**When to use:** Always, for this project — `systemctl start/stop/enable/disable/kill` on a root-owned unit and writing `/home/deck/ggglide/config.json` (owned by whichever user runs the daemon) both require it. There is no sudo/askpass code to write in `main.py`; the process is simply already root.

**Trade-offs:** Root flag is a trust escalation reviewed by Decky's plugin store curators for public plugins — irrelevant here since this project is explicitly not publishing to the store (per PROJECT.md), but worth remembering if that changes later. Also means any bug in `main.py` runs with full system privileges — keep the backend to the 3 verbs in the design spec, do not grow it into a general-purpose command executor.

**Example (`plugin.json`, verified against a real shipped root plugin):**
```json
{
  "name": "ggglide",
  "author": "you",
  "flags": ["root"],
  "api_version": 1,
  "publish": { "tags": ["utility"], "description": "Touchpad inertia control" }
}
```

### Pattern 3: Plugin lifecycle hooks — `_main` / `_unload` / `_uninstall` / `_migration`

**What:** The `Plugin` class in `main.py` may implement four special async methods that decky-loader calls automatically:
- `_main(self)` — runs once when the plugin backend process starts (plugin enabled, Decky restarted, or Deck rebooted). Use for logging/init only; **do not start or manage the daemon here** — the daemon is independently supervised by systemd already.
- `_unload(self)` — runs when the plugin is disabled/reloaded but not removed. Backend process is about to stop; release any handles opened in `_main` (none expected for this project — no persistent sockets or background tasks needed since the daemon does all the real work).
- `_uninstall(self)` — runs after `_unload`, only on full removal. This is where a plugin cleans up files it created outside its own plugin directory.
- `_migration(self)` — runs *before* `_main`, intended for moving legacy config/log/settings files to Decky's standardized directories via `decky_plugin.migrate_settings()`/`migrate_logs()`/`migrate_runtime()` helpers.

**When to use:** For this project, `_main`/`_unload` can be near-empty (just a log line) because the plugin holds no state of its own — every value it shows is re-read from the daemon's `config.json` and `systemctl` status on each `get_state()` call rather than cached in the plugin process. `_uninstall` should explicitly **not** touch `/etc/systemd/system/ggglide.service` or `/home/deck/ggglide/config.json` — uninstalling the *plugin* must never stop or break the *daemon* (this is a hard constraint from PROJECT.md: "демон самодостаточен... инерция не должна умирать вместе с оверлеем"). `_migration` is not needed — there is no pre-Decky plugin state to migrate.

**Trade-offs:** None of the four hooks are a substitute for daemon supervision; resist the temptation to use `_main` to `systemctl start ggglide` "for convenience" — that would silently couple the daemon's uptime to Decky's, which the approved design explicitly forbids.

## Data Flow

### Toggle flow (frontend-initiated, changes systemd unit state)

```
User taps toggle
    ↓
onChange handler → toggleService(nextValue)   [@decky/api callable]
    ↓ (decky-loader WS RPC)
Plugin.toggle_service(on: bool)                [plugin/main.py, root]
    ↓ asyncio.create_subprocess_exec
"systemctl start+enable ggglide"  OR  "systemctl stop+disable ggglide"
    ↓
systemd starts/stops/persists the unit
    ↓ (no push-back channel needed — UI re-derives truth)
Frontend re-calls getState() to confirm actual is_active/is_enabled
```

### Save-config flow (live slider → daemon hot-reload)

```
User drags slider
    ↓ debounce ~300ms
saveConfig(updatedConfigObject)                [@decky/api callable]
    ↓ (decky-loader WS RPC)
Plugin.save_config(config: dict)               [plugin/main.py, root]
    ↓ schema validation (same rules as daemon, duplicated intentionally —
    │  see Anti-Pattern 1)
    ↓ json.dump to /home/deck/ggglide/config.json
    ↓ subprocess: "systemctl kill -s HUP ggglide"
systemd delivers SIGHUP to the running daemon process
    ↓
Daemon's SIGHUP handler re-reads config.json, swaps active physics params
    (no restart, no dropped evdev grab, per design spec)
```

### State-read flow (poll-on-demand, not push)

```
Panel mounts / becomes visible
    ↓
getState()                                      [@decky/api callable]
    ↓ (decky-loader WS RPC)
Plugin.get_state()                              [plugin/main.py, root]
    ↓ subprocess: "systemctl is-active/is-enabled ggglide"
    ↓ file read: config.json
    ↓ returns {service_active, service_enabled, config}
Frontend renders sliders/toggle from this snapshot — no local cache carried
across renders beyond React state for the current panel session
```

There is deliberately **no backend→frontend event stream** (`decky.emit`) in this design — the daemon's own auto-mode switching (desktop↔gamescope) happens invisibly inside the daemon and the panel only reflects it on next `get_state()` poll (e.g. panel open, or after a save). Wiring a live event bridge (daemon → plugin → `emit()` → frontend) would need an IPC channel from the daemon back to the plugin process, which does not exist and is out of scope for this milestone — poll-on-open is sufficient for the stated UAT criteria in the design spec.

## Scaling Considerations

Not applicable in the traditional sense — this is a single-user, single-device plugin (per PROJECT.md: "для одного пользователя-владельца устройства"). The only "scale" axis that matters is robustness to plugin lifecycle churn (Decky restarts, SteamOS updates, plugin reinstalls) without ever affecting the daemon's uptime.

| Scenario | Architecture Adjustment |
|----------|--------------------------|
| Decky Loader itself crashes/restarts | No adjustment needed — daemon is systemd-supervised independently; only the panel becomes unavailable until Decky comes back |
| SteamOS update wipes `/usr/share` patches or Decky itself | Daemon keeps running if its own unit/files survive (documented separately in PROJECT.md's InputPlumber patch re-apply flow); plugin reinstall is a rsync + `plugin_loader` restart, unrelated to daemon state |
| Plugin backend throws mid-RPC (e.g., `systemctl` binary path issue) | Exception should propagate as a string back to frontend for toast display (per design spec) — never crash the whole plugin backend process silently |

### Scaling Priorities

Given single-device scope, there is no "first bottleneck" in the usual sense. The one genuine risk is **coupling creep**: over successive phases it will be tempting to move more logic (e.g. curve-shape preview math, preset validation nuance) into the plugin because iterating on TypeScript+rollup feels faster than SSH+SIGHUP. Resist this — every piece of physics/config logic that migrates into the plugin duplicates what the daemon must also do for its own auto-mode/CLI use, and reintroduces the exact "dies with the overlay" failure mode the architecture was chosen to avoid.

## Anti-Patterns

### Anti-Pattern 1: Trusting the plugin's copy of config validation as the source of truth

**What people do:** Implement schema validation once, in the backend that's easiest to iterate on (usually the plugin, since rollup rebuilds are fast), and let the daemon assume its input is always well-formed because "the plugin already checked it."

**Why it's wrong:** The daemon can be edited directly (SSH, other tooling, manual config edits) without going through the plugin at all — per PROJECT.md the daemon must work standalone. If only the plugin validates, a hand-edited or externally-written config.json can crash the daemon on next SIGHUP/start.

**Do this instead:** Keep validation logic in the daemon as the authority (already true — "неизвестные ключи — по-прежнему ValueError" is enforced daemon-side per the design spec) and treat the plugin's `save_config` validation as a fast-fail UX convenience only, not a security/correctness boundary. Some duplication of the *same* rules across Python files is acceptable and expected here — it is not the kind of DRY violation worth fighting, because the two processes have different lifecycles and must independently survive bad input.

### Anti-Pattern 2: Blocking the asyncio event loop with synchronous subprocess calls

**What people do:** Use `subprocess.run(["systemctl", ...])` (blocking) directly inside an `async def` backend method because it's the familiar stdlib call.

**Why it's wrong:** decky-loader's Python backend runs as a single asyncio event loop per plugin; a blocking `subprocess.run` stalls that loop for every other pending RPC (and any daemon-emitted events) for the call's duration. `systemctl` calls are normally fast (tens of ms) so this rarely causes visible bugs today, but it's a landmine if a call ever hangs (e.g. systemd under load, a broken unit file) — the whole plugin becomes unresponsive, not just that one call.

**Do this instead:** Use `asyncio.create_subprocess_exec(...)` with `await proc.communicate()`, or wrap the blocking call in `asyncio.get_event_loop().run_in_executor(None, ...)`. Both are stdlib-only, consistent with the project's "no pip deps" constraint.

### Anti-Pattern 3: Using Decky's `SettingsManager` for the physics config

**What people do:** Reach for the conventional Decky plugin settings pattern — `from settings import SettingsManager; settings = SettingsManager(name="ggglide", settings_directory=decky_plugin.DECKY_PLUGIN_SETTINGS_DIR)` — for anything the plugin needs to persist, because it's the documented convention for plugin state.

**Why it's wrong:** `SettingsManager` writes to a Decky-managed path (`~/homebrew/settings/ggglide/...`) that only the plugin knows about — the daemon has no reason to read from there and every other consumer of the config (SSH edits, `deploy.sh`, the daemon's own migration code) already targets `/home/deck/ggglide/config.json`. Introducing a second settings store would fork the single source of truth the design spec explicitly establishes.

**Do this instead:** The plugin backend reads/writes the *same* `config.json` path the daemon already owns, directly with `json.load`/`json.dump` — no `SettingsManager` involved. If the plugin ever needs genuinely plugin-only UI state that the daemon doesn't care about (none identified yet — e.g. "last selected preset tab" is arguably one candidate for a future phase), *that* would be the appropriate place for `SettingsManager`, kept strictly separate from the physics config.

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|----------------------|-------|
| systemd (`ggglide.service`) | `asyncio.create_subprocess_exec("systemctl", verb, "ggglide")` for start/stop/enable/disable/is-active/is-enabled; `systemctl kill -s HUP ggglide` for reload signal | Plugin never edits the unit file; unit is installed/maintained by `deploy.sh`, entirely outside plugin scope |
| ggglide daemon | Indirect only, via systemd (process control) and shared `config.json` (data) — no direct socket/pipe/IPC between plugin and daemon | This indirection is intentional per the "thin controller" architecture decision; do not introduce a direct channel (unix socket, D-Bus, etc.) without revisiting that decision explicitly |
| decky-loader plugin store | None — explicitly out of scope for this milestone (PROJECT.md: "Публикация в Decky store — сначала пожить с плагином самим") | `publish` block in `plugin.json` can stay minimal/local-only |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|----------------|-------|
| React panel ↔ Plugin backend | `@decky/api` `call`/`callable` (request/response), no push events used in this design | Keep the RPC surface to the 3 verbs in the design spec; resist adding new backend methods for things the frontend could derive from `get_state()` alone |
| Plugin backend ↔ systemd | `subprocess`/`asyncio.create_subprocess_exec` invoking `systemctl` | Root privileges via `plugin.json` `flags:["root"]` — no sudo/askpass code needed |
| Plugin backend ↔ config.json | Direct file I/O, same path and same schema the daemon uses | Plugin validates for fast UX feedback; daemon validates as the actual authority (Anti-Pattern 1) |
| Plugin backend ↔ daemon process | None directly — only systemd (control) and the shared file (data) | This is the core boundary the whole architecture hinges on: daemon must be fully functional and testable with the plugin absent |

## Build Order Implications

Because the plugin backend's entire value is exposing 3 verbs over an *already-correct* daemon contract, backend work here is gated on daemon-side work being done first, not on frontend work:

1. **Daemon: SIGHUP reload + config v2 (presets/migration)** must land and be tested (pytest + manual SIGHUP check) before `save_config` in the plugin has anything meaningful to call — building the plugin's save flow against a daemon that can't yet hot-reload would mean re-testing/re-writing that RPC method once the daemon catches up.
2. **Plugin backend (`main.py`, `plugin.json` with `root` flag)** can be built and manually verified next, independent of the frontend — `get_state`/`toggle_service`/`save_config` are all testable via SSH (`ssh deck@... python3 -c '...'` or a temporary CLI shim) before any React code exists. This validates the systemctl/SIGHUP/file-write mechanics in isolation, which is the highest-risk, least-familiar part of this milestone for this team (first time integrating with Decky's process model).
3. **Frontend (`src/index.tsx`)** is built last against a stable, already-verified backend RPC surface — this is standard React/UI work with far more prior art and lower integration risk than the backend, and matches the "build order = risk-first" principle: the backend/systemd/root integration is the actual unknown being de-risked this milestone; the panel UI is comparatively mechanical once `@decky/ui` component choices are made.
4. **`deploy.sh` plugin build+rsync extension** should be validated as its own step once `main.py` exists (even before the frontend is polished) — proving the full build→rsync→`plugin_loader` restart→panel-appears loop early avoids discovering deploy friction only after all the UI work is done.

This ordering also lines up with the project's own stated priority in PROJECT.md's Active section (SIGHUP/config work listed before the plugin backend, which is listed before the frontend).

## Sources

- [SteamDeckHomebrew/decky-loader — `decky.pyi` (official Python plugin API surface: constants, migration helpers, logger, `emit`)](https://github.com/SteamDeckHomebrew/decky-loader/blob/main/backend/decky_loader/plugin/imports/decky.pyi) — HIGH confidence, official repo source
- [SteamDeckHomebrew/decky-plugin-template — `main.py` (Plugin class, `_main`/`_unload`/`_uninstall`/`_migration` lifecycle, `add`/`long_running` example methods)](https://github.com/SteamDeckHomebrew/decky-plugin-template) — HIGH confidence, official template
- [SteamDeckHomebrew/decky-plugin-template — `src/index.tsx` (`callable`, `definePlugin`, `@decky/ui` panel components, `toaster`)](https://raw.githubusercontent.com/SteamDeckHomebrew/decky-plugin-template/main/src/index.tsx) — HIGH confidence, official template
- [SteamDeckHomebrew/decky-plugin-template — `plugin.json` (schema: name, author, flags, api_version, publish)](https://raw.githubusercontent.com/SteamDeckHomebrew/decky-plugin-template/main/plugin.json) — HIGH confidence, official template
- [aarron-lee/SimpleDeckyTDP — `plugin.json` (`"flags": ["root"]` confirmed on a real shipped root plugin)](https://github.com/aarron-lee/SimpleDeckyTDP) — HIGH confidence, production plugin, cross-verifies the root flag spelling against the template
- [Deckbrew wiki — "Migrating to the new decky API" (confirms `call`/`callable` replaced `ServerAPI.callPluginMethod` from the legacy decky-frontend-lib, `api_version: 1` requirement)](https://wiki.deckbrew.xyz/en/plugin-dev/new-api-migration) — MEDIUM confidence, community wiki, page body not fully retrievable via automated fetch but corroborated by npm/GitHub search snippets
- [Deckbrew wiki — "Root Access" (root flag semantics: plugin runs as root vs as `DECKY_USER`)](https://wiki.deckbrew.xyz/en/user-guide/root) — MEDIUM confidence, community wiki, corroborated by search snippet quoting the exact `DECKY_USER_HOME` conditional behavior
- General web results on `plugin_loader.service` running with elevated/root privileges on SteamOS, and PowerTools/SimpleDeckyTDP cited as the canonical "needs root to touch hardware/services" precedent — MEDIUM confidence, secondary tech-blog sources, consistent with official docs above

---
*Architecture research for: Decky Loader plugin controlling an external root systemd daemon*
*Researched: 2026-07-30*
