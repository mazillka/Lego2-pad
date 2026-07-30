# Project Research Summary

**Project:** ggglide Decky Loader plugin (touchpad-inertia control panel)
**Domain:** Decky Loader plugin development (SteamOS 3.8, Legion Go 2 handheld) — thin QAM frontend/root-backend controller over an independent, already-existing systemd daemon
**Researched:** 2026-07-30
**Confidence:** HIGH

## Executive Summary

This project builds a Decky Loader plugin that acts as a thin Quick Access Menu remote control for the existing `ggglide` touchpad-inertia daemon — not a new application in its own right. Experts in this space (PowerTools, SimpleDeckyTDP, vibrantDeck) all converge on the same shape: a root-flagged Python backend that shells out to `systemctl`, a React/`@decky/ui` panel that debounces live slider input, and a daemon that survives independently of Decky and the plugin. Research confirms ggglide's already-approved design matches this genre convention closely, with one deliberate, well-justified departure (mode-based auto-switching — desktop vs. Game Mode — instead of the genre-standard per-game profiles) and one genuine differentiator (a physics `curve` slider with distance-preserving math, which no reference plugin in this space exposes).

The recommended approach is: use the current `@decky/api` + `@decky/ui` + `@decky/rollup` stack (not the deprecated `decky-frontend-lib`), keep the backend to exactly three RPC verbs (`get_state`, `toggle_service`, `save_config`) running under `plugin.json`'s `"root"` flag, and treat the daemon's `config.json` as the single source of truth that both plugin and daemon read/write directly — no `SettingsManager`, no direct plugin-daemon IPC. Build order should be daemon-config-work first (SIGHUP reload + config v2/presets), then backend `main.py` validated via SSH/CLI shim, then the React frontend last, since the backend/systemd/root integration is the highest-risk, least-familiar part of this milestone.

The dominant risk cluster is process/environment integration, not product design: blocking the shared asyncio event loop with synchronous `subprocess.run()` calls (which freezes *all* installed Decky plugins, not just this one), stale CEF/plugin_loader caches making "it doesn't work" indistinguishable from "it isn't deployed yet," and root-backend subprocess environment quirks specific to the pre-release loader channel this device runs (v3.2.8-pre1). All are well-documented and preventable with async subprocess calls, an explicit `plugin_loader` restart baked into `deploy.sh`, and testing the actual deployed plugin path (not just SSH) before calling backend work done.

## Key Findings

### Recommended Stack

Full detail: `.planning/research/STACK.md`. Use `@decky/api@^1.1.3` (frontend-backend RPC: `call`/`callable`, `toaster`) and `@decky/ui@^4.11.0` (React QAM components), built via the `@decky/rollup@^1.0.2` preset — this is the current, actively maintained successor to `decky-frontend-lib`, required for `plugin.json`'s `"api_version": 1` path. The backend is pure-stdlib Python (`main.py`, no `pip`/venv, matching the daemon's existing immutable-filesystem constraint) running with `"flags": ["root"]` in `plugin.json` so `systemctl`/`kill -s HUP` calls need no sudo/askpass plumbing. Critical gotcha already caught in research: the plugin template ships an example `"_root"` flag (with leading underscore) that does **not** activate root — verified against `decky-loader` source, must be exactly `"root"`.

**Core technologies:**
- `@decky/api` — frontend-backend RPC (`call`, `callable`, `toaster`) — current, actively maintained; requires `api_version: 1` + `package.json.type: "module"`
- `@decky/ui` — React component library for the panel (`PanelSection`, `SliderField`, `ToggleField`, `Dropdown`) — direct successor of `decky-frontend-lib`'s component layer
- `@decky/rollup` — preconfigured Rollup build preset — eliminates hand-rolled bundler config
- `decky` (Python, injected by loader) — backend runtime (`Plugin` class, lifecycle hooks, logger) — not pip-installed, no third-party deps needed

### Expected Features

Full detail: `.planning/research/FEATURES.md`. ggglide's approved design already matches genre convention; research validates rather than reshapes it. The one deliberate divergence from genre norms — mode-based (desktop/Game Mode) rather than per-game auto-switching — is correct for touchpad inertia and should be defended as intentional in requirements, not "fixed" toward per-game profiles later.

**Must have (table stakes):**
- Service toggle + status display reflecting real state (not optimistic UI)
- Live debounced sliders that apply without a "Save" button (~300ms debounce, matches genre)
- Settings persist across reboot (already satisfied by config.json architecture)
- Daemon keeps working with Decky/plugin closed or broken
- Compact QAM layout with collapsed Advanced section
- Toast-based error feedback (no console access on-device)

**Should have (differentiators):**
- Mode-based auto-switching (desktop vs. gamescope) instead of per-game profiles — deliberate, correct divergence
- Preset slots decoupled from live values (save-to-slot, default-immutability guard)
- Physics `curve` slider (linear-to-exponential decay blend) — no reference plugin has an equivalent

**Defer (v2+):**
- Per-game profiles (explicitly rejected — wrong axis for this daemon)
- Live telemetry/graphs (no meaningful time-series signal for inertia)
- Decky store publication, cloud sync, onboarding wizard — all explicitly out of scope this milestone

### Architecture Approach

Full detail: `.planning/research/ARCHITECTURE.md`. The plugin is a leaf, not a hub: the daemon is the persistent, stateful, always-running system; the plugin is a disposable, restartable, optional viewport. All communication into the daemon is one-directional and coarse-grained (systemctl verbs, SIGHUP, shared config.json file) — there is no live socket/IPC between plugin and daemon, and none should be added without explicitly revisiting that decision.

**Major components:**
1. React panel (`src/index.tsx`) — renders controls, debounces slider input, calls backend via `callable()`, shows toasts on error
2. Plugin backend (`plugin/main.py`, root) — translates exactly 3 verbs (get_state, toggle_service, save_config) into `systemctl` calls, a JSON write, and a SIGHUP; no physics, no daemon-supervision logic
3. systemd (`ggglide.service`) — owns process supervision, boot start, restart-on-crash; plugin never touches the unit file, only issues verbs
4. ggglide daemon — owns all real behavior (physics, evdev/uinput, config schema, migration, auto-mode); independent of Decky entirely

Build order should be risk-first: daemon SIGHUP/config-v2 work, then plugin backend (verified via SSH/CLI before any React exists), then frontend (lowest integration risk, most prior art), then `deploy.sh` plugin-build extension validated early.

### Critical Pitfalls

Full detail: `.planning/research/PITFALLS.md`.

1. **Blocking the shared asyncio event loop** — synchronous `subprocess.run()` in `main.py` freezes the entire `plugin_loader` process (all installed root plugins, not just ggglide). Avoid: `asyncio.create_subprocess_exec` / `run_in_executor` for every systemctl/file call, with timeouts.
2. **`decky-frontend-lib` vs `@decky/api`/`@decky/ui` mismatch** — copy-pasted old-API tutorials silently break (unwrapped return values, unhandled promise rejections instead of toasts). Avoid: start from the current template, grep for `decky-frontend-lib`, wrap every `call()` in try/catch, verify a trivial ping round-trips before writing slider logic.
3. **Root-backend subprocess environment quirks on the pre-release loader channel** — import path and `LD_LIBRARY_PATH` bleed-through can break `systemctl` calls that work fine over plain SSH. Avoid: absolute binary paths, explicit sanitized `env=`, and test the SIGHUP path through the actual deployed plugin, not just SSH.
4. **Dev-deploy staleness** — CEF caches the frontend bundle, `plugin_loader` needs an explicit restart for backend changes, Developer mode must be enabled for the fast-reload path. Avoid: bake `plugin_loader` restart into `deploy.sh`; log a version string to detect stale bundles.
5. **Slider call storms** — `onChange` fires continuously during drag; naive wiring floods the backend with writes+SIGHUPs. Avoid: local React state for instant display, debounce only the backend write (~300ms), verify ~1 call per settle via CEF devtools.

## Implications for Roadmap

Based on research, suggested phase structure:

### Phase 1: Daemon config foundation (SIGHUP reload + config v2/presets)
**Rationale:** Every plugin feature (save_config, preset slots, auto-mode) is gated on the daemon already supporting hot-reload and a presets-capable schema; building plugin RPC against a daemon that can't yet hot-reload means re-testing later.
**Delivers:** SIGHUP handler in the daemon, config v2 schema with presets dict, v1-to-v2 migration.
**Addresses:** Preset selector, save-to-slot, auto-mode assignment (all FEATURES.md P1 items depend on this).
**Avoids:** N/A (prerequisite phase) — but sets up the validation authority referenced in Anti-Pattern 1 (daemon validates, plugin's copy is UX convenience only).

### Phase 2: Plugin backend (`main.py`, root flag, 3 RPC verbs)
**Rationale:** Highest-risk, least-familiar integration work for this team (first Decky/root/systemd integration); should be de-risked in isolation via SSH/CLI testing before any frontend code exists.
**Delivers:** `plugin.json` with `"flags": ["root"]` and `api_version: 1`, `main.py` implementing `get_state`/`toggle_service`/`save_config` as async subprocess calls against systemd and the shared config.json.
**Uses:** `decky` Python module (injected, stdlib-only), `asyncio.create_subprocess_exec`.
**Avoids:** Pitfall 1 (blocking event loop), Pitfall 3 (subprocess env quirks) — verification checklist should include testing through the deployed plugin, not just SSH.

### Phase 3: Deploy tooling (extend `deploy.sh` for the plugin)
**Rationale:** Proving the full build-rsync-restart-panel-appears loop early avoids discovering deploy friction only after all UI work is done; this is also where macOS-to-SteamOS cross-dev issues surface first.
**Delivers:** Plugin build step (`pnpm install && pnpm run build`), curated rsync (excluding `node_modules`/`.DS_Store`), automatic `plugin_loader` restart, Developer-mode/CEF-debug setup documented.
**Avoids:** Pitfall 4 (dev-deploy staleness), Pitfall 6 (macOS/SteamOS toolchain mismatches).

### Phase 4: React frontend panel (`src/index.tsx`)
**Rationale:** Standard React/UI work with far more prior art and lower integration risk than the backend; should be built last against an already-verified, stable backend RPC surface.
**Delivers:** Toggle, status display, live debounced physics sliders (threshold/friction/speed/curve), preset selector with save-to-slot flow, default-immutability guard, auto-mode assignment dropdowns, collapsed Advanced section, toast error handling.
**Uses:** `@decky/api` (`callable`, `toaster`), `@decky/ui` (`PanelSection`, `SliderField`, `Dropdown`, `ToggleField`).
**Implements:** All P1 FEATURES.md items; the `curve` slider is the primary differentiator requiring distance-preserving math.
**Avoids:** Pitfall 2 (DFL/@decky API mismatch — verify ping round-trip first), Pitfall 5 (slider call storms — local state + debounced backend write).

### Phase Ordering Rationale

- Dependency chain from FEATURES.md is strict: SIGHUP reload -> save_config -> preset slots -> auto-mode assignment. This forces daemon work before plugin work regardless of team preference for "faster" frontend iteration.
- ARCHITECTURE.md's Build Order Implications section explicitly recommends backend-before-frontend because the backend/systemd/root integration is the actual unknown being de-risked, while the panel UI is comparatively mechanical.
- Deploy tooling is pulled forward to Phase 3 (before the frontend is polished) specifically because PITFALLS.md flags dev-deploy staleness as a recurring, time-wasting trap that compounds with every later phase if not solved early.

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 2 (plugin backend):** Root-flag subprocess environment behavior on the pre-release loader channel (v3.2.8-pre1) is sparsely documented — treat any weird subprocess failure as a plausible loader bug, check GitHub issues before deep-debugging.
- **Phase 4 (frontend):** `curve` slider's distance-preserving physics math is domain-specific with no reference-plugin precedent — this is genuinely novel work, not a lookup.

Phases with standard patterns (skip research-phase):
- **Phase 1 (daemon config):** Standard SIGHUP/JSON-schema-migration patterns, no Decky-specific unknowns.
- **Phase 3 (deploy tooling):** Well-documented rsync/pnpm/systemctl-restart pattern, directly mirrors the project's existing daemon deploy.sh discipline.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Verified against live `decky-plugin-template` and `decky-loader` source files, not training-data recall; version compatibility cross-checked against actual installed loader release |
| Features | MEDIUM | Cross-checked across 3 independent published plugins (PowerTools, SimpleDeckyTDP, vibrantDeck) plus official docs, but web-search sourced rather than full source-diff verification |
| Architecture | HIGH | Cross-verified against official `decky-loader` source (`plugin.py`, `sandboxed_plugin.py`), official template, and a real production root+systemd plugin (SimpleDeckyTDP) |
| Pitfalls | MEDIUM | Triangulated across GitHub issues/PRs and community docs since no single canonical gotchas page exists; several official wiki pages returned JS-rendered shells with no retrievable body text |

**Overall confidence:** HIGH

### Gaps to Address

- Exact error-handling/debounce conventions in SimpleDeckyTDP's `main.py` were located but not read line-by-line — pull the actual source before treating any specific error-formatting convention as load-bearing.
- Root-backend subprocess environment behavior on the pre-release loader channel (issue #756 pattern) has not been reproduced against this exact device/channel — validate empirically during Phase 2 rather than assuming the documented workaround is sufficient.
- Deckbrew wiki pages (migration guide, root access) were partially inaccessible via automated fetch (JS-rendered shells) — corroborated via search snippets and GitHub source only; if exact wording of official guidance becomes load-bearing, re-fetch manually.

## Sources

### Primary (HIGH confidence)
- `SteamDeckHomebrew/decky-plugin-template` — raw `plugin.json`, `package.json`, `main.py`, `rollup.config.js`, `src/index.tsx` fetched directly
- `SteamDeckHomebrew/decky-loader` — `backend/decky_loader/plugin/plugin.py`, `sandboxed_plugin.py`, `decky.pyi` fetched directly (verified `"root" in self.flags` check, `api_version`/`package.json.type` load-type detection)
- https://wiki.deckbrew.xyz/en/plugin-dev/new-api-migration — official migration guide
- https://github.com/SteamDeckHomebrew/decky-loader/releases — confirmed device's installed version v3.2.8-pre1 (2026-07-25)
- https://github.com/aarron-lee/SimpleDeckyTDP — production root-flag plugin, cross-verifies `"root"` flag spelling

### Secondary (MEDIUM confidence)
- https://deckyloader.org/guide/decky-loader-powertools-guide — official docs site, feature/UX conventions
- https://github.com/libvibrant/vibrantDeck — feature/UX conventions
- decky-loader GitHub issues #756 (subprocess symbol lookup on pre-release channel), #392 (import path failure), PR #827 (PATH handling)
- https://wiki.deckbrew.xyz/en/user-guide/root — root flag semantics (title-only fetch, corroborated by search snippets)
- https://www.npmjs.com/package/@decky/ui, @decky/api, decky-frontend-lib — version/publish-date verification

### Tertiary (LOW confidence)
- SimpleDeckyTDP `main.py` — located, not deep-read line-by-line; needs direct verification if error-handling conventions become load-bearing
- General React debounce pattern articles (developerway.com, dev.to) — generic engineering background only, not Decky-specific

---
*Research completed: 2026-07-30*
*Ready for roadmap: yes*
