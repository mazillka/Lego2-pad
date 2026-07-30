# Feature Research

**Domain:** Decky Loader control-panel plugin (Quick Access Menu "remote" for a background daemon)
**Researched:** 2026-07-30
**Confidence:** MEDIUM (cross-checked across 3 independent published Decky plugins — PowerTools, SimpleDeckyTDP, vibrantDeck — plus official decky-loader/`@decky/ui` docs; web-search sourced, not verified against live source diffs)

## Feature Landscape

Reference plugins used for this survey, all daemon/system-control style plugins in the same family as ggglide (thin QAM front-end over a privileged backend that keeps working when the overlay is closed):

- **PowerTools** — CPU/GPU/power daemon + plugin, per-game profiles, live sliders, basic/advanced tabs.
- **SimpleDeckyTDP** — TDP/governor daemon + plugin, settings persisted across reboots, sidebar quick controls + advanced config.
- **vibrantDeck** — saturation/vibrancy daemon + plugin, per-game profile auto-apply, single live slider as the core interaction.

ggglide's approved design (`docs/superpowers/specs/2026-07-30-decky-plugin-design.md`) already matches this family's shape closely: root-flag thin backend, systemd daemon that survives without Decky, live debounced sliders, preset slots, auto-switching, advanced collapsible section, toast-based errors. The analysis below validates that shape against the ecosystem and flags where ggglide's design over/under-shoots convention.

### Table Stakes (Users Expect These)

Features users assume exist in any Decky daemon-control plugin. Missing these = plugin feels broken or unfinished.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Service toggle (on/off) with immediate visual state | Every reference plugin leads with a top-of-panel toggle reflecting live daemon/feature state; it's the first thing users touch in the QAM | LOW | ggglide design has this as panel item #1 (`get_state`/`toggle_service`). Matches convention exactly. |
| Status reflects reality, not optimistic UI | Users distrust a toggle that lies (e.g., shows "on" while the daemon crashed) — PowerTools/SimpleDeckyTDP both poll or re-fetch state rather than assume the last write succeeded | LOW-MEDIUM | ggglide's `get_state` returns `service_active` *and* `service_enabled` separately — this is more rigorous than typical, good. Front-end must re-poll after toggle/errors, not just trust local state. |
| Live sliders apply without an explicit "Save"/"Apply" button | All three reference plugins apply slider changes on the fly (PowerTools applies CPU/GPU limits as you drag; vibrantDeck applies saturation instantly) — a submit-button workflow feels dated in QAM UX | MEDIUM | ggglide's ~300ms debounce → `save_config`+SIGHUP matches this exactly. Debounce window is the right call — undebounced writes-per-tick would thrash disk I/O and the daemon reload path. |
| Settings persist across reboot/restart | SimpleDeckyTDP explicitly markets "automatically persisted and restored across reboots" — this is assumed infrastructure, not a feature to sell | LOW | Already satisfied by ggglide's config.json + presets architecture (daemon reads config, not plugin memory). |
| Daemon keeps working with Decky closed or the plugin broken | The "thin remote" pattern (plugin optional, daemon self-sufficient via systemd) is the dominant architecture in this reference set — PowerTools and SimpleDeckyTDP both run standalone daemons the plugin merely talks to | MEDIUM | Explicitly a design decision in ggglide's PROJECT.md ("демон самодостаточен... инерция не должна умирать вместе с оверлеем"). Correctly prioritized — this is table stakes for the daemon-control genre, not just a nice-to-have. |
| Compact, scannable QAM layout (PanelSection grouping, collapsed advanced options) | QAM real estate is small (a narrow sidebar panel); every reference plugin groups controls into sections and hides rarely-touched settings behind a collapsed "Advanced" | LOW | ggglide design's Advanced section (stop_speed, max_speed, tap-click) matches this convention directly. |
| Error feedback via toast, not silent failure or console-only errors | Decky's `@decky/api` toaster is the standard channel; PowerTools/SimpleDeckyTDP surface backend exceptions this way since users have no console access on the Deck | LOW-MEDIUM | ggglide design routes backend errors back as strings for toast display — matches convention. Complexity note: needs to cover JSON validation errors, systemctl failures, and SIGHUP-reload failures distinctly enough to be actionable. |
| Sane out-of-box default (works with zero configuration) | None of the reference plugins require setup before doing something useful — TDP/vibrancy/inertia all ship a usable default | LOW | Already satisfied — ggglide's `default` preset is baked in and non-editable, matching the "safe factory preset" pattern PowerTools also uses. |

### Differentiators (Competitive Advantage)

Features that set ggglide apart within this plugin family. Not required by genre convention, but align with the touchpad-inertia core value.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| Per-*mode* auto-switching (desktop vs. Game Mode), not per-game | The genre convention (PowerTools, vibrantDeck) is per-*game* profiles keyed on SteamAppId. ggglide instead keys on input context (desktop compositor vs. gamescope), which is the axis that actually matters for touchpad/cursor behavior — a game-based split would be the wrong abstraction here | MEDIUM | This is a deliberate, informed departure from genre convention, not an oversight — worth stating explicitly in requirements so it isn't "fixed" to match PowerTools later. Detector already exists (gamescope poll every ~2s). |
| Preset slots decoupled from "currently active values" (save-to-slot workflow) | Reference plugins mostly edit one live profile in place; ggglide's default-is-immutable + explicit "save to custom slot" flow prevents users from accidentally clobbering their known-good baseline while experimenting with sliders | MEDIUM | Slightly more UI friction than direct-edit (extra confirm step when editing `default`) but buys safety; matches ggglide's "no hidden state" principle in the design doc. |
| Physics `curve` parameter (linear ↔ exponential deceleration blend) | No reference plugin in this survey exposes a shape-of-decay control — this is domain-specific to inertia physics and is the most legible way to expose "abrupt stop" vs "long glide" as a single intuitive slider instead of several coupled physics constants | MEDIUM-HIGH | Real differentiator because it's not competing with anything — it's solving a problem unique to cursor-inertia daemons. Correctly scoped as a slider with named endpoints ("чёткий стоп" / "длинный хвост") rather than raw exponent. |
| Debounced *feel-as-you-tune* sliders with distance-preserving curve math | Reference plugins' sliders adjust discrete/linear parameters (frequency caps, saturation %) where naive interpolation is fine; ggglide's sliders drive live physics that must preserve glide distance across the curve blend, which is materially harder to get feeling right | HIGH | This is where "live sliders" stops being genre-standard boilerplate and becomes an actual engineering differentiator — the debounce+reload path has to feel instant while the daemon math stays correct mid-glide. |

### Anti-Features (Commonly Requested, Often Problematic)

Features that other plugins in this genre have, that would look "expected" by analogy, but are wrong for ggglide's scope.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|------------------|-------------|
| Per-game profiles (SteamAppId-keyed, like PowerTools/vibrantDeck) | "Every serious Decky control plugin has per-game profiles" — pattern-matching to the genre | Touchpad inertia isn't a per-game concern the way TDP or color vibrancy are; adds SteamAppId hook complexity, a whole profile-matching subsystem, and directly contradicts PROJECT.md's explicit out-of-scope call ("устройство одно, YAGNI") | Desktop/Game-Mode auto-switching (already in design) covers the actual variable that matters — input context, not which game is running |
| Live telemetry / graphs (CPU-GPU style live charts, as in PowerTools) | Visually impressive, "professional" feel | Touchpad inertia has no meaningful time-series signal to chart (no continuous load metric analogous to clock speed or wattage); would add render cost and screen real estate for no decision-making value | Simple status line (toggle state + active preset name) is sufficient feedback |
| Explicit "Apply" button per slider (traditional form workflow) | Feels "safer," avoids partial-state confusion, common in older-style config UIs | Contradicts the "live-feel" tuning value prop that's the whole point of exposing physics sliders in the overlay — you want to feel the glide change as you drag, not commit-then-test | Debounced live-apply (already the chosen design) — the debounce interval itself is the safety margin, not a submit step |
| In-plugin update/store integration | "Every mature plugin eventually gets store listing + auto-update" | Explicitly out of scope for this milestone (PROJECT.md: "сначала пожить с плагином самим"); building update machinery before the plugin has proven itself is premature investment | rsync/ssh deploy loop (already in design) is correct for single-owner-device iteration speed |
| Cloud sync / cross-device profile sharing | Seen in some broader Decky ecosystem plugins with community profile sharing (e.g., some TDP plugins) | Single user, single device (Legion Go 2) — there is no second device to sync to, and no sharing use case | None needed; config.json on-device is authoritative |
| Onboarding wizard / first-run tutorial overlay | Common polish feature once a plugin gets store traffic from strangers | Single-owner device — the owner wrote the daemon and already knows the config schema; a wizard adds surface area for zero audience | None — advanced section + presets already self-documenting via labels |
| Right-click/two-finger tap-click, scroll gestures surfaced in the plugin UI | Users configuring one gesture parameter often expect toggles for "related" gestures nearby | Explicitly out of scope at the daemon level already (PROJECT.md) — exposing UI for gestures the daemon doesn't implement would be misleading dead controls | Keep the plugin's gesture surface limited to what the daemon actually does: tap-to-click toggle only (already in Advanced section) |

## Feature Dependencies

```
[SIGHUP reload in daemon]
    └──requires──> [save_config backend endpoint]
                       └──requires──> [config schema validation (shared rules, daemon + plugin)]

[Live slider debounced apply]
    └──requires──> [save_config + SIGHUP reload]
    └──requires──> [curve-preserving physics math in daemon] (for the curve slider specifically)

[Preset slot save ("Сохранить в слот…")]
    └──requires──> [preset selector UI showing empty/full slot state]
    └──requires──> [config v2 schema (presets dict)]
                       └──requires──> [v1→v2 migration on first daemon start]

[Auto-mode assignment dropdowns (desktop/gamescope → preset)]
    └──requires──> [preset slots existing as assignable targets]
    └──requires──> [gamescope mode detector already present in daemon]

[Status display / toggle]
    └──requires──> [get_state backend endpoint]

[Error toasts]
    └──requires──> [backend returning error strings on failure]
    └──requires──> [decky toaster API from @decky/api]

[Editing "default" preset]
    ──conflicts──> [default preset immutability rule]
        resolved by: UI intercepts slider drag on default → prompts "save as custom N" → copies then edits the copy
```

### Dependency Notes

- **Live slider apply requires save_config+SIGHUP:** this is the single backend round-trip every other interactive feature routes through — it must handle partial/invalid input gracefully (daemon-side "log and keep old config" behavior already specified) since debounced typing can transiently produce out-of-range values mid-drag.
- **Preset slot save requires config v2 schema:** the v1→v2 migration is a one-time gate the daemon must clear before any preset UI is meaningful; if migration fails or is skipped, the plugin's preset selector has nothing valid to show. This should be treated as an implicit precondition, not a parallel task.
- **Auto-mode assignment requires preset slots to exist:** assignment dropdowns are useless with no non-default presets to assign, but they should not be *blocked* on slots being full — the documented fallback (assignment to an emptied slot reverts to `default`) is the right invariant to keep the UI simple.
- **Editing "default" conflicts with default immutability:** this is a genre-informed choice (Table Stakes: no accidental clobber of the known-good baseline) rather than a bug — flag it in requirements as intentional friction, not a UX gap to "fix" toward direct-edit.
- **Error toasts require the same string-return convention across every backend call:** `toggle_service`, `save_config`, and (implicitly) any future `get_state` failure should all funnel through one error-formatting convention on the frontend so toast copy stays consistent rather than ad hoc per call site.

## MVP Definition

The approved design spec already defines v1 scope tightly; this section maps that scope onto genre-standard MVP judgment rather than re-deriving it from zero.

### Launch With (v1) — matches approved design spec

- [ ] Service toggle + status display — table stakes, first thing users touch
- [ ] Live physics sliders (threshold, friction, speed, curve) with ~300ms debounce apply — table stakes + the primary differentiator (curve)
- [ ] Preset selector (default + custom1-3) with empty-slot labeling — differentiator, required for auto-mode to be useful at all
- [ ] "Save to slot" flow with default-immutability guard — required to make live-slider editing safe
- [ ] Auto-mode section (toggle + desktop/gamescope preset dropdowns) — the core differentiator vs. per-game-profile genre convention
- [ ] Advanced collapsed section (stop_speed, max_speed, tap-click toggle) — table stakes layout convention, keeps top-level panel scannable
- [ ] Error toasts on backend failures — table stakes, only feedback channel on-device

### Add After Validation (v1.x)

- [ ] At-a-glance "active preset / active mode" badge near the toggle, so users don't need to open the preset dropdown to know what's currently applied — trigger: if daily use reveals users repeatedly opening the panel just to check current state
- [ ] Slider value labels beyond raw numbers (e.g. contextual hints already partially present for `curve`) extended to friction/speed if raw units prove non-intuitive in practice

### Future Consideration (v2+)

- [ ] Decky store publication — explicitly deferred per PROJECT.md until the plugin has been lived-with
- [ ] Any per-game logic — defer indefinitely; only reconsider if desktop/gamescope switching proves insufficient in actual use (currently no evidence it will)

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Service toggle + status | HIGH | LOW | P1 |
| Live debounced sliders (threshold/friction/speed) | HIGH | MEDIUM | P1 |
| `curve` slider (distance-preserving blend) | HIGH | HIGH | P1 |
| Preset selector + save-to-slot | HIGH | MEDIUM | P1 |
| Auto-mode (desktop/gamescope assignment) | HIGH | MEDIUM | P1 |
| Advanced section (stop_speed/max_speed/tap-click) | MEDIUM | LOW | P1 |
| Error toasts | MEDIUM | LOW | P1 |
| Active-mode/preset badge | MEDIUM | LOW | P2 |
| Per-game profiles | LOW (wrong axis for this daemon) | HIGH | P3 (reject) |
| Live telemetry/graphs | LOW | MEDIUM | P3 (reject) |
| Store publication tooling | LOW (deferred) | MEDIUM | P3 |

**Priority key:**
- P1: Must have for launch (already reflected in the approved design spec)
- P2: Should have, add when possible
- P3: Nice to have / explicitly rejected for this milestone (noted where rejection is deliberate)

## Competitor Feature Analysis

| Feature | PowerTools | SimpleDeckyTDP | vibrantDeck | ggglide's Approach |
|---------|------------|-----------------|-------------|---------------------|
| Toggle + status | Yes, top of panel | Yes, sidebar quick control | Implicit (slider itself is the control) | Explicit toggle + status, matches PowerTools/SimpleDeckyTDP |
| Live-apply sliders | Yes (CPU/GPU limits) | Yes (TDP/governor) | Yes (saturation) | Yes, debounced ~300ms — same pattern, adds distance-preserving math for `curve` |
| Profile/preset system | Per-game profiles | Persisted settings, profile-like presets | Per-game profile auto-apply | Named preset slots (default + 3 custom) keyed on **input mode**, not game — deliberate divergence |
| Auto-switching trigger | Game launch (SteamAppId) | Manual / game-triggered | Game launch (SteamAppId) | Desktop ↔ Game Mode transition (gamescope detector) — divergence is intentional per Differentiators section |
| Advanced/basic split | Yes (basic/advanced tabs) | Yes (quick controls + advanced config) | No (single control) | Yes, collapsed Advanced section — matches PowerTools/SimpleDeckyTDP convention |
| Daemon survives without plugin | Yes | Yes | Not confirmed in sources reviewed | Yes — explicit architectural requirement in PROJECT.md |
| Error surfacing | Toast-based (inferred from @decky/api convention) | Toast-based (inferred) | Not confirmed in sources reviewed | Backend returns error strings for toast — matches convention |

## Sources

- [PowerTools guide — deckyloader.org](https://deckyloader.org/guide/decky-loader-powertools-guide) — WEB, MEDIUM confidence (official Decky Loader documentation site)
- [SimpleDeckyTDP — GitHub (aarron-lee)](https://github.com/aarron-lee/SimpleDeckyTDP) — WEB, MEDIUM confidence (primary source repo, not deep-read line by line)
- [SimpleDeckyTDP main.py — GitHub](https://github.com/aarron-lee/SimpleDeckyTDP/blob/main/main.py) — WEB, LOW confidence (located, not deep-read in this pass — recommend reading directly if backend error-handling conventions need exact confirmation)
- [vibrantDeck — GitHub (libvibrant)](https://github.com/libvibrant/vibrantDeck) — WEB, MEDIUM confidence
- [VibrantDeck per-game profile — SteamDeckHQ](https://steamdeckhq.com/tips-and-guides/spice-up-games-on-steam-deck-with-vibrancy/) — WEB, LOW-MEDIUM confidence (secondary/tertiary write-up, cross-checked against GitHub README)
- [Decky Loader official site — deckyloader.org](https://deckyloader.org/) — WEB, MEDIUM confidence
- [`@decky/ui` — npm](https://www.npmjs.com/package/@decky/ui) — WEB, MEDIUM confidence (component library used by ggglide's design per the approved spec)
- [decky-loader toaster.tsx — GitHub (SteamDeckHomebrew)](https://github.com/SteamDeckHomebrew/decky-loader/blob/main/frontend/src/toaster.tsx) — WEB, MEDIUM confidence (primary source, located not deep-read)
- Project context: `.planning/PROJECT.md` and `docs/superpowers/specs/2026-07-30-decky-plugin-design.md` — CURATED, HIGH confidence (project's own approved design)

**Note on confidence:** No single web search result was verified against live repository source in full (e.g., SimpleDeckyTDP's `main.py` was located but not read line-by-line). Findings on architecture and UI conventions are corroborated across ≥2 independent plugins each, which is why the overall tier is MEDIUM rather than LOW. If exact error-handling or debounce-interval conventions become load-bearing for an implementation decision, pull the actual source files (SimpleDeckyTDP `main.py`, vibrantDeck frontend) before relying on them further.

---
*Feature research for: Decky Loader control-panel plugins (daemon-control genre)*
*Researched: 2026-07-30*
