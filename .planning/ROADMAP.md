# Roadmap: ggglide — Decky plugin milestone (v1.0)

## Overview

The inertia daemon already works on the device; this milestone makes it tunable from the couch. The journey goes daemon-inward-out, risk-first: first the daemon learns to reload its config live and to hold presets (every plugin feature is gated on that), then the root-flagged plugin backend plus a one-command deploy loop proves the QAM→systemd→SIGHUP path end to end on real hardware, and only then does the React panel get built against an already-verified RPC surface. When the last phase lands, the owner can re-tune touchpad physics mid-game without SSH, and the daemon still runs fine with Decky closed.

## Phases

**Phase Numbering:**

- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Daemon config foundation** - SIGHUP hot-reload, `curve` physics, config v2 presets with per-mode auto-switch and v1 migration (completed 2026-07-30)
- [x] **Phase 2: Plugin backend and deploy loop** - Root-flagged backend with 3 RPC verbs, driven through a one-command deploy that proves the real device path (completed 2026-07-30)
- [x] **Phase 3: QAM control panel** - Live debounced physics controls, preset slots, auto-mode assignment, advanced section, toast errors (completed 2026-07-30)

## Phase Details

### Phase 1: Daemon config foundation

**Goal**: The daemon takes configuration changes from an outside writer while it is running — no restart, no lost tuning — and understands presets and per-mode assignment on its own.
**Depends on**: Nothing (first phase)
**Requirements**: DMN-01, DMN-02, DMN-03, DMN-04, DMN-05
**Success Criteria** (what must be TRUE):

  1. Editing `config.json` and sending SIGHUP changes flick behavior on the very next flick — the service is never restarted, the touchpad grab is never dropped, and a glide in flight is not disturbed.
  2. Moving `curve` from 0 toward 1 visibly changes how a flick decays (steady vs. front-loaded) while the flick still travels about the same distance.
  3. `config.json` carries an immutable `default` preset plus 3 custom slots, and the daemon runs whichever preset the config points at.
  4. Dropping from desktop into Game Mode (and back) makes the daemon apply that mode's assigned preset by itself, with no manual action and no Decky involved.
  5. An existing flat v1 `config.json` loads without error, is upgraded to v2, and every previously tuned value is still in effect afterward.

**Plans**: 5/5 plans executed

Plans:
**Wave 1**

- [x] 01-01-PLAN.md — Tracer: config v2 spine, SIGHUP hot-reload, curve physics

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 01-02-PLAN.md — Immutable `default` preset and config v2 validation

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 01-03-PLAN.md — v1 to v2 migration with backup

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 01-04-PLAN.md — Mode auto-switching, live threshold, on-device checklist

**Wave 5** *(gap closure — blocked on Wave 4 completion)*

- [x] 01-05-PLAN.md — Gap G-01-5: atomic config writes preserve owner/mode so config.json stays deck-editable

### Phase 2: Plugin backend and deploy loop

**Goal**: A root-flagged ggglide plugin installs on the device with one command and its three verbs drive the real daemon — verified through the deployed plugin, not over SSH.
**Depends on**: Phase 1
**Requirements**: BCK-01, BCK-02, BCK-03, BCK-04, BCK-05, DPL-01, DPL-02
**Success Criteria** (what must be TRUE):

  1. One command builds on the mac, syncs to `~/homebrew/plugins/ggglide`, restarts `plugin_loader`, and ggglide appears in the QAM plugin list — and the installed build reports its own version, so "not deployed" is never mistaken for "not working".
  2. Asking the deployed plugin for state returns the daemon's true systemd status and current config values; stopping the service by hand shows up on the next read instead of stale optimistic state.
  3. Toggling from the plugin genuinely stops and starts `ggglide.service` — inertia dies when off, works again when on, and survives a reboot in whichever state it was left.
  4. Saving from the plugin writes `config.json` and the running daemon is applying the new physics about a second later, with no restart.
  5. Hammering the verbs (repeated toggles, many saves in a row) never freezes the Quick Access Menu or the other installed Decky plugins.

**Plans**: 4/4 plans executed

Plans:
**Wave 1**

- [x] 02-01-PLAN.md — Package legitimacy gate for the four SUS-verdict npm packages

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 02-02-PLAN.md — Tracer: `get_state` end-to-end (manifest, build, root backend, QAM panel) + one-command deploy with staleness verdict

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 02-03-PLAN.md — `toggle_service` and `save_config`: durable on/off, atomic config write + SIGHUP, default-preset refusal

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 02-04-PLAN.md — Hammer/timeout concurrency proof, harmless uninstall, on-device checklist

### Phase 3: QAM control panel

**Goal**: The owner tunes touchpad inertia entirely from the Quick Access Menu — live, without a Save button, without SSH.
**Depends on**: Phase 2
**Requirements**: FRT-01, FRT-02, FRT-03, FRT-04, FRT-05, FRT-06
**Success Criteria** (what must be TRUE):

  1. User flips the daemon on/off from the QAM and reads its real status there.
  2. User drags threshold, friction, speed, and curve sliders and feels the change on the next flick shortly after letting go — no Save button, and a single settle produces a single write rather than a storm.
  3. User selects a preset and saves current values into a custom slot; trying to overwrite `default` is refused rather than silently accepted.
  4. User assigns which preset desktop and Game Mode each use, and switching modes then picks up the assigned preset.
  5. Advanced settings (stop_speed, max_speed, tap-click) stay collapsed until asked for and apply the same way; anything the backend refuses appears as a toast instead of failing silently.

**Plans**: 4/4 plans executed
**UI hint**: yes

Plans:
**Wave 1**

- [x] 03-01-PLAN.md — Tracer: status row, Inertia toggle, and one physics slider live end-to-end through the shared per-document debounce

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 03-02-PLAN.md — All four physics sliders, preset selector, copy-to-slot, immutable-preset disabling

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 03-03-PLAN.md — Mode assignment dropdowns and the collapsed Advanced section

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 03-04-PLAN.md — On-device checklist, String Inventory conformance sweep, coverage declaration

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Daemon config foundation | 5/5 | Complete    | 2026-07-30 |
| 2. Plugin backend and deploy loop | 4/4 | Complete    | 2026-07-30 |
| 3. QAM control panel | 4/4 | Complete    | 2026-07-30 |

## Requirement Coverage

| Requirement | Phase |
|-------------|-------|
| DMN-01 | Phase 1 |
| DMN-02 | Phase 1 |
| DMN-03 | Phase 1 |
| DMN-04 | Phase 1 |
| DMN-05 | Phase 1 |
| BCK-01 | Phase 2 |
| BCK-02 | Phase 2 |
| BCK-03 | Phase 2 |
| BCK-04 | Phase 2 |
| BCK-05 | Phase 2 |
| DPL-01 | Phase 2 |
| DPL-02 | Phase 2 |
| FRT-01 | Phase 3 |
| FRT-02 | Phase 3 |
| FRT-03 | Phase 3 |
| FRT-04 | Phase 3 |
| FRT-05 | Phase 3 |
| FRT-06 | Phase 3 |

**Coverage: 18/18 v1 requirements mapped, no orphans, no duplicates.**

## Notes

- Research (`.planning/research/SUMMARY.md`) proposed 4 phases with deploy tooling as its own phase. Deploy is folded into Phase 2 because the backend's own verification requirement — exercise the verbs through the *deployed* plugin, not over SSH (PITFALLS.md #3, #4) — cannot be met without the build/rsync/`plugin_loader`-restart loop already in place. Risk-first ordering is unchanged; granularity is `coarse`.
- Phase 2 includes whatever minimal panel is needed to prove a `call()` round-trip from the deployed bundle. Designed UI work is Phase 3.
- Research flags for planning: Phase 2 — root-flag subprocess environment on loader v3.2.8-pre1 is sparsely documented; Phase 1/3 — the distance-preserving `curve` math has no reference-plugin precedent (physics lands in Phase 1, its slider in Phase 3).

### Phase 4: Distribution

**Goal:** A stranger can install FrickPad without SSH or build tools — packaged plugin ZIP on GitHub Releases (Decky developer-mode "Install from ZIP/URL"), daemon self-install/uninstall from the root-flagged plugin backend, and end-user install docs (incl. device_filter guidance for non-Legion hardware)
**Requirements**: none mapped — all 18 v1 requirement IDs closed in Phases 1-3; this phase is governed by `04-CONTEXT.md`'s locked decisions D-43..D-60
**Depends on:** Phase 3
**Plans:** 1/5 plans executed

Plans:
**Wave 1**

- [x] 04-01-PLAN.md — Tracer: one-press daemon install end-to-end (payload, `install_daemon`, `uninstall_daemon`, install-only panel view)
- [ ] 04-04-PLAN.md — Daemon: touchpad selection heuristic and the migrated-preset label

**Wave 2** *(blocked on Wave 1 completion)*

- [ ] 04-02-PLAN.md — InputPlumber unblock: `--check` dry-run, install's final bootstrap step, one-tap Fix touchpad, cursor icon
- [ ] 04-03-PLAN.md — Release packaging: sideload-shaped ZIP, clean semver, tag-push GitHub Actions pipeline

**Wave 3** *(blocked on Wave 2 completion)*

- [ ] 04-05-PLAN.md — INSTALL.md end-user guide and the on-device verification checklist
