# Phase 1: Daemon config foundation - Context

**Gathered:** 2026-07-30
**Status:** Ready for planning

<domain>
## Phase Boundary

The daemon accepts configuration changes from an outside writer while running (SIGHUP hot-reload), understands presets (immutable `default` + `custom1..3`) with per-mode (desktop/gamescope) auto-assignment, gains the `curve` physics parameter, and migrates flat v1 configs to the v2 preset schema. Requirements: DMN-01..05. No plugin/Decky work in this phase — the daemon must do all of this on its own.

</domain>

<decisions>
## Implementation Decisions

### Preset schema (config v2)
- **D-01:** A preset contains physics (`flick_threshold`, `friction`, `speed_scale`, `curve`, `stop_speed`, `max_speed`) **plus** the behavior toggle `tap_click_in_gamescope`. Global (not per-preset): `tick`, `device_filter`, `grab_in_gamescope`. — **Reversibility:** costly — the schema is the contract Phase 2's `save_config` and Phase 3's UI are built against; moving a key between preset/global later means schema v3 + another migration.
- **D-02:** Slot keys are fixed IDs `custom1`, `custom2`, `custom3` (stable for RPC/dropdowns); each slot carries an editable display `label` field (defaults "Custom 1"…). `default` preset is immutable — the daemon refuses writes to it.

### Migration (v1 → v2)
- **D-03:** Migration copies the tuned v1 values into `custom1` (label e.g. "Migrated") and points the active preset at `custom1`. The user's current feel is preserved with zero action. — **Reversibility:** one-way — migration rewrites the on-device config file; the pre-migration state only survives if the executor writes a backup (recommended: keep `config.json.v1.bak`).
- **D-04:** The immutable `default` preset holds the shipped `config.example.json` values with `curve = 1.0` — a stable documented baseline, not the device tuning.

### Auto-mode switching
- **D-05:** Stateless "mode wins": every desktop↔gamescope transition applies that mode's assigned preset. Manual preset selection lasts only until the next mode transition — no pinning state.
- **D-06:** A mode assignment may be `null` ("none"): transitions into that mode leave the current preset untouched. This is the auto-switching opt-out; both assignments `null` = auto-switching effectively off.

### Curve parameter
- **D-07:** Dial direction: `curve = 0.0` → fully linear decay, `curve = 1.0` → today's exponential decay. `curve = 1.0` must reproduce the current `exp(-friction·tick)` behavior EXACTLY (bit-compatible feel), and is the value in `default` and in migrated configs — nothing changes until the user moves the slider.

### SIGHUP reload semantics
- **D-08:** Reload is all-or-nothing: if the new config is invalid (corrupt JSON, unknown preset id, out-of-range value), the daemon keeps the current in-memory config untouched and logs the error to the journal. The daemon never dies or degrades from a bad write.
- **D-09:** Missing keys in valid JSON are filled from defaults; unknown extra keys are ignored with a log line (hand-edit friendly, matches current v1 dataclass-defaults loader behavior).
- **D-10:** New physics take effect on the next flick: config swaps in atomically, an in-flight glide finishes under old parameters, the touchpad grab is never dropped (per roadmap success criterion 1).

### Claude's Discretion
- Distance-preservation math for `curve`: planner/executor picks the cleanest formulation, as long as total glide distance stays approximately constant across the curve range for a given flick velocity + friction (roadmap success criterion 2). Research flags this as genuinely novel — no reference-plugin precedent.
- Invalid-value bounds (what counts as "out of range" per parameter) — pick sensible bounds consistent with slider ranges the plugin will need.
- Whether/where to write a v1 backup during migration (recommended, see D-03).
- Exact config v2 JSON layout (key names/nesting) within the constraints of D-01/D-02/D-06 — e.g. `{"version": 2, "active_preset": ..., "mode_presets": {"desktop": ..., "gamescope": ...}, "presets": {...}, globals...}`.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Research (this milestone)
- `.planning/research/SUMMARY.md` — build order, risks, phase rationale; Phase 1 flagged as standard patterns (skip deep research)
- `.planning/research/ARCHITECTURE.md` — daemon-is-authority principle: daemon validates config, plugin's copy is UX convenience only
- `.planning/research/PITFALLS.md` — reload/deploy pitfalls that shape Phase 2 verification of this phase's SIGHUP contract

### Existing daemon source (the code being extended)
- `src/ggglide/glide.py` — `Config` dataclass + `Config.load` (v1 loader to replace), `Glider` thread, `GrabWatcher` (existing gamescope polling loop — natural home for mode-transition detection), `run_daemon`/`main`
- `src/ggglide/physics.py` — `glide_steps` (pure-math decay; `curve` lands here), `flick_velocity`
- `src/ggglide/gamescope.py` — `gamescope_running()` mode detection primitive
- `config.example.json` — shipped v1 values that become the `default` preset (D-04)
- `device/config.legion-go-2.json` — the real tuned device config that migration must preserve
- `tests/test_config.py`, `tests/test_physics.py` — existing test patterns to extend

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `GrabWatcher` thread already polls `gamescope_running()` on an interval — mode-transition detection for auto-preset can hook into or mirror this loop instead of adding a new polling mechanism.
- `physics.py` is pure math with no I/O and has a test file — `curve` is a contained change to `glide_steps` with straightforward unit-test coverage.
- `Config.load` classmethod is the single config entry point — v2 loader + migration slots in behind the same call site.

### Established Patterns
- Pure-stdlib Python, no pip/venv (SteamOS immutable filesystem constraint) — migration/validation code must not add dependencies.
- Per-module test files under `tests/` with fixtures dir — new config v2/migration tests follow this layout.
- Threading model: main read-loop + `Glider` thread + `GrabWatcher` thread; config swap must be atomic w.r.t. these (D-10).

### Integration Points
- SIGHUP handler registers in `run_daemon`/`main` (`glide.py`); reload path reuses `Config.load` → validate → atomic swap.
- Phase 2's `save_config` RPC will write config.json + SIGHUP — this phase's reload contract (D-08/D-09/D-10) is the API Phase 2 builds against.

</code_context>

<specifics>
## Specific Ideas

- "Nothing changes until you touch the slider" — the overriding UX constraint for both migration and curve default: after this phase deploys, the device must feel identical to today.
- Immutability of `default` is intentional friction (genre-informed, from FEATURES research) — do not "fix" it toward direct-edit.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 1-Daemon config foundation*
*Context gathered: 2026-07-30*
