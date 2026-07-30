# Requirements — ggglide v1.0 (Decky plugin milestone)

## v1 Requirements

### Daemon: config & physics (DMN)

- [x] **DMN-01**: Daemon reloads config on SIGHUP without restart, preserving active glide state and device grab
- [x] **DMN-02**: Physics parameter `curve` (0..1) blends decay shape linear↔exponential while preserving total glide distance
- [x] **DMN-03**: Config schema v2 with presets: built-in immutable `default` + 3 custom slots
- [x] **DMN-04**: Daemon auto-switches active preset by mode (desktop vs gamescope) per per-mode assignment in config
- [x] **DMN-05**: Config v1 (flat) migrates to v2 (presets) automatically without losing user settings

### Plugin backend (BCK)

- [x] **BCK-01**: Plugin backend runs as root (`"flags": ["root"]`, `api_version: 1`) and exposes exactly 3 RPC verbs: `get_state`, `toggle_service`, `save_config`
- [x] **BCK-02**: `get_state` reports real daemon/service status (systemd state + current config), not optimistic UI state
- [x] **BCK-03**: `toggle_service` starts/stops `ggglide.service` via systemctl
- [x] **BCK-04**: `save_config` writes config.json and delivers SIGHUP to the daemon
- [x] **BCK-05**: All subprocess/file operations are async (`asyncio.create_subprocess_exec` / executor) with timeouts — never block the shared plugin_loader event loop

### Plugin frontend (FRT)

- [x] **FRT-01**: User can toggle the daemon on/off from QAM and see its real status
- [x] **FRT-02**: User can adjust physics live via sliders (threshold, friction, speed, curve) with ~300ms debounced apply — no Save button
- [x] **FRT-03**: User can select a preset and save current values to a custom slot; `default` preset is immutable
- [x] **FRT-04**: User can assign presets to desktop and gamescope modes (auto-mode dropdowns)
- [x] **FRT-05**: Advanced section (collapsed): stop_speed, max_speed, tap-click toggle
- [x] **FRT-06**: Backend errors surface as toasts (only feedback channel on-device)

### Deploy (DPL)

- [x] **DPL-01**: One-command plugin deploy: build on mac (pnpm/rollup), rsync to `~/homebrew/plugins/ggglide`, restart plugin_loader
- [x] **DPL-02**: Deploy detects staleness (version string in bundle/logs) so "not working" vs "not deployed" is distinguishable

## v2 Requirements (deferred)

- Decky store publication — live with the plugin first
- Live telemetry/graphs — no meaningful time-series signal for inertia

## Out of Scope

- Per-game profiles — wrong axis for touchpad inertia; mode-based switching is the deliberate design
- Ease-in acceleration after finger lift — breaks inertia physics; speed_scale covers start speed
- Right/two-finger tap-click, scroll gestures — not needed for core value
- Inertia for other devices — single-device project, YAGNI
- Game Mode EVIOCGRAB — experimentally proven to kill the gamescope cursor
- Direct plugin↔daemon IPC (socket) — config.json + SIGHUP is the contract; revisit explicitly if ever needed

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| DMN-01 | Phase 1 | Complete |
| DMN-02 | Phase 1 | Complete |
| DMN-03 | Phase 1 | Complete |
| DMN-04 | Phase 1 | Complete |
| DMN-05 | Phase 1 | Complete |
| BCK-01 | Phase 2 | Complete |
| BCK-02 | Phase 2 | Complete |
| BCK-03 | Phase 2 | Complete |
| BCK-04 | Phase 2 | Complete |
| BCK-05 | Phase 2 | Complete |
| DPL-01 | Phase 2 | Complete |
| DPL-02 | Phase 2 | Complete |
| FRT-01 | Phase 3 | Complete |
| FRT-02 | Phase 3 | Complete |
| FRT-03 | Phase 3 | Complete |
| FRT-04 | Phase 3 | Complete |
| FRT-05 | Phase 3 | Complete |
| FRT-06 | Phase 3 | Complete |

**Coverage: 18/18 v1 requirements mapped to exactly one phase each.**
