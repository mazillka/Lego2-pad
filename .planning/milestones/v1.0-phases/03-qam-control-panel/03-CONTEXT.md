# Phase 3: QAM control panel - Context

**Gathered:** 2026-07-30
**Status:** Ready for planning

<domain>
## Phase Boundary

The owner tunes touchpad inertia entirely from the Quick Access Menu — live, without a Save button, without SSH. Requirements: FRT-01..06. This phase replaces Phase 2's smoke panel in `plugin/src/index.tsx` with the real control panel. The backend's three verbs and the daemon are NOT modified — the panel is a pure consumer of `get_state`/`toggle_service`/`save_config` (D-11..D-18 contract).

</domain>

<decisions>
## Implementation Decisions

### Panel layout & hierarchy
- **D-27:** Section order: Status+toggle → Preset selector → Physics sliders (threshold, friction, speed, curve) → Mode assignment → Advanced (collapsed). Status first — "is it even on" is the #1 glance question.
- **D-28:** Slider ranges/steps are derived from the daemon's `BOUNDS` table in `src/ggglide/glide.py` (e.g. flick_threshold 500–10000 step 100, friction 0.5–10 step 0.1, speed_scale 0.1–3 step 0.05, curve 0–1 step 0.05) — the UI must never produce a value the daemon refuses. Planner aligns exact numbers with `BOUNDS`.
- **D-29:** Status display: `ToggleField` labeled "Inertia" + a status row showing service state and version; `service.error` renders as a distinct error row (reuse the Phase 2 WR-05 pattern).
- **D-30:** UI language: English labels (Decky/Steam ecosystem convention).

### Live-apply behavior (FRT-02)
- **D-31:** Drag updates local state instantly; ~300ms after the last change → ONE `save_config` with the full v2 doc. A single settle produces a single write (success criterion 2). Debounce is per-document, not per-slider — rapid multi-slider edits within the window coalesce into one save.
- **D-32:** Silent on success — no toast spam while tuning. Errors toast. Panel re-reads `get_state` after each save so controls always reflect daemon truth.
- **D-33:** When the `default` preset is active, physics sliders (and advanced preset fields) are **disabled** with the hint "Select a custom preset to tune" — `default` is immutable and the backend refuses such writes. No copy-on-write magic. (Post-migration the active preset is `custom1`, so this is a rare edge.)
- **D-34:** A refused/failed save toasts the error AND re-reads state, snapping controls back to actual values — the UI never drifts from what the daemon runs.

### Presets & mode assignment (FRT-03/04)
- **D-35:** Preset selector is a `DropdownItem` listing `default` + custom slots by stored label; selecting writes `active_preset` immediately (discrete change, no debounce) and re-reads state.
- **D-36:** Save-to-slot is a `DropdownItem` "Copy current values to…" → Custom 1/2/3; fires one `save_config` copying the active preset's physics into the chosen slot; toast confirms. `default` is never a target.
- **D-37:** Preset labels are NOT editable from the QAM in this milestone (overlay text input is painful); dropdowns display stored labels; labels change only by hand-editing config.json.
- **D-38:** Mode assignment: two `DropdownItem`s — "Desktop" and "Game Mode" — each listing all presets + "None"; "None" maps to `null` (D-06 opt-out); selection writes immediately.

### Advanced section & errors (FRT-05/06)
- **D-39:** Advanced reveal: a "Show advanced" `ToggleField` with local component state (collapsed on every panel open), revealing stop_speed slider, max_speed slider, and the tap-click toggle. No accordion exists in @decky/ui — this is the idiomatic pattern.
- **D-40:** Advanced fields apply exactly like main sliders — part of the active preset, same 300ms settle → full-doc save (FRT-05 "apply the same way").
- **D-41:** Refresh policy: fetch on mount + re-read after every mutation. No interval polling (QAM remounts on open; avoids battery/RPC churn).
- **D-42:** When the service is stopped, config controls stay enabled (edits are valid — the daemon reads config.json on next start); the status row shows the stopped state plainly. Toggle remains the way to start it.

### Claude's Discretion
- Exact SliderField step values and notch labels within D-28's BOUNDS constraint.
- Component-level state management shape (single state object vs per-field), as long as debounce is per-document (D-31).
- Icon choice for the plugin list entry (react-icons).
- Copy/wording of hints, error row, and toast titles (English, concise).
- Whether curve slider shows a hint like "0 = steady, 1 = front-loaded".

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

- `plugin/src/index.tsx` — the Phase 2 smoke panel this phase replaces (existing callable wiring, toast patterns, ServiceState with error field).
- `plugin/main.py` — the backend contract: `get_state` response shape `{ok, version, service:{active,enabled,pid,error?}, config}`, `save_config(config)` full-doc semantics, `{ok:false,error}` envelope. NOT modified this phase.
- `src/ggglide/glide.py` — `BOUNDS`, `PRESET_IDS`, `DEFAULT_PRESET` (source of truth for slider ranges and preset ids; v2 config shape).
- `.claude/CLAUDE.md` — locked stack: @decky/ui components (`PanelSection`, `PanelSectionRow`, `ToggleField`, `SliderField`, `DropdownItem`, `ButtonItem`), `callable<>` pattern, `toaster.toast`, no events plumbing, no routerHook.
- `.planning/phases/02-plugin-backend-and-deploy-loop/02-CONTEXT.md` — D-11..D-26 (RPC contract the panel consumes).
- `deploy-plugin.sh` + `device/VERIFY-phase-02.md` — the deploy/verify loop this phase's on-device checks extend.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- Phase 2's `plugin/src/index.tsx` already has: typed `callable` bindings for all 3 verbs, `ServiceState`/`AppState` types with the `error` field, mount-fetch via `useEffect`, try/catch + toaster around RPC calls, and re-read-after-mutation. The real panel grows out of these patterns rather than starting over.
- `pnpm run build` + `stamp-version.mjs` pipeline and `deploy-plugin.sh` are done — no build-system work in this phase.
- Backend pure helpers (`validate_structural`, `default_preset_violation`) define exactly what a valid save looks like — frontend state transforms must produce documents that pass them.

### Established Patterns
- Full-document save: UI edits a local copy of `config` from `get_state`, sends the whole doc back (D-17) — never patches.
- Never-optimistic state: after any mutation, re-read `get_state` and render what the daemon actually has (D-32/D-34 continue Phase 2's BCK-02 discipline).
- Steam injects React 19 — hooks OK, no react/react-dom deps, @types/react pinned exact (dev-only).

### Integration Points
- `plugin/src/index.tsx` is the single file where the panel lives (definePlugin export); tests for frontend logic are limited — pure TS helpers (debounce document builder, bounds clamping, dropdown option builders) should be extracted into a testable module if test coverage is wanted, else verified by build + on-device checklist.
- On-device verification extends the existing `device/VERIFY-phase-*.md` pattern → this phase produces `device/VERIFY-phase-03.md` covering FRT success criteria.

</code_context>

<specifics>
## Specific Ideas

- "No Save button" is the defining UX: flick → feel → nudge slider → flick again. Anything that interrupts that loop (confirmation dialogs, save buttons, toast spam) is wrong.
- "A single settle produces a single write rather than a storm" — success criterion 2 wording; the debounce is the load-bearing piece protecting the daemon from write storms.
- Refusal must be loud (toast), never silent — success criterion 3/FRT-06.

</specifics>

<deferred>
## Deferred Ideas

- Preset label editing from the QAM (D-37) — deferred out of this milestone; config.json hand-edit remains the path.

</deferred>

---

*Phase: 3-QAM control panel*
*Context gathered: 2026-07-30*
