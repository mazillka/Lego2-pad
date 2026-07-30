# Phase 03 — Consumed-Surface Coverage Declaration

The API-coverage gate's detector reports `detected: false` for this phase. That
verdict is correct: this phase integrates no external or third-party API. Its only
consumed surface is the project's own plugin RPC contract (built and unit-tested in
Phase 2) plus the locked `@decky/ui` component set (audited in Phase 2 / `.claude/CLAUDE.md`).
This document exists so that consumed surface, and the capabilities deliberately left
unused, are on record rather than looking like oversights to a later auditor.

## 1. The plugin's own three-verb RPC surface

All three verbs shipped and unmodified in Phase 2 (`plugin/main.py` is byte-identical
across the whole of Phase 3 — see the "Backend and daemon untouched" section below)
are consumed by this phase's finished panel:

| Verb | Consumed by | Call site(s) in `plugin/src/index.tsx` |
|------|-------------|------------------------------------------|
| `get_state` | `refresh()` | Called on mount and after every mutating RPC (toggle, save) to re-read real state — never optimistic (BCK-02). |
| `toggle_service` | `onToggleService(next)` | Wired to the `Inertia` `ToggleField`. |
| `save_config` | `doSave(doc)` (debounced path) and `saveImmediate(buildNext)` (undebounced path) | Every physics slider, the Advanced sliders, the tap-click toggle, the preset/copy-to-slot dropdowns, and the two mode-assignment dropdowns all route through one of these two functions — no other write path exists. |

No fourth verb was added, and none of the three had its call signature changed from
Phase 2's `callable<[...], ...>("...")` declarations.

## 2. `@decky/ui` components used

| Component | Used for |
|-----------|----------|
| `PanelSection` | The panel's single titled section (`title="ggglide"`). |
| `PanelSectionRow` | Every row in the panel — status, toggle, error row, all dropdowns, all sliders, the Advanced reveal and its contents, the stale-bundle row. |
| `ToggleField` | `Inertia`, `Show advanced`, and (inside Advanced) `Tap to click (Game Mode)`. |
| `SliderField` | All six physics fields: `Flick threshold`, `Friction`, `Speed` (with `editableValue`), `Curve`, and (inside Advanced) `Stop speed`, `Max speed`. |
| `DropdownItem` | `Preset`, `Copy current values to…`, `Desktop`, `Game Mode`. |
| `staticClasses` | `Title` class on the plugin's `titleView`. |

## 3. Capabilities deliberately not used

| Capability | Deliberately not used | Reason | Source of the decision |
|------------|------------------------|--------|--------------------------|
| `addEventListener` / `decky.emit()` push events | Not used anywhere in this phase | The design has no live backend→frontend push requirement — state is read via polling-on-mount and re-read-after-mutation (`refresh()`), never via a subscribed event stream. Adding the events plumbing would be speculative. | `.claude/CLAUDE.md` Stack Patterns by Variant: "Skip `addEventListener`/`decky.emit()` push-events entirely." |
| `routerHook.addRoute(...)` / `Navigation.Navigate(...)` | Not used anywhere in this phase | This is a single-panel plugin — there is nothing to route to. The decky-plugin-template ships these commented out for exactly this case. | `.claude/CLAUDE.md` Stack Patterns by Variant: "leave commented/unused for a single-panel plugin like this one." |
| `useQuickAccessVisible()` | Not imported or called | RESEARCH.md's Open Question 2 concluded the unmount-cleanup flush (`flushNow()` in `Content()`'s cleanup effect) is sufficient on its own — `visible` and the component's unmount both change on the same QAM-close event, so this hook would provide no earlier signal than the cleanup already gets for free. | `03-RESEARCH.md` Open Questions #2. |
| `ButtonItem`'s destructive/warning button variant | Not used anywhere — no `ButtonItem` is used at all in this panel | No destructive action exists in this panel's design (see `03-UI-SPEC.md`'s Copywriting Contract: "N/A — no destructive action exists"). The `default`-preset-immutable case is a refusal surfaced as the standard error toast, never a confirm-to-destroy dialog. | `03-UI-SPEC.md` Copywriting Contract, "Destructive confirmation" row. |

## 4. Reasoned declaration

No third-party or external API is integrated by this phase. The only two surfaces
this phase consumes are (a) this project's own three-verb plugin RPC, unmodified
since Phase 2, and (b) the locked, already-audited `@decky/ui` component set — both
already covered by this project's existing dependency and threat-model records. The
API-coverage detector's `detected: false` verdict is a reasoned declaration, not a
gap, and this document is what makes that auditable.

## 5. Backend and daemon untouched across the whole phase

Verified via `git diff --name-only 1c5084f -- plugin/main.py src/ tests/` (ref
`1c5084f` is the last commit of Phase 2, i.e. the phase-03 baseline) returning `0`
lines, and `git diff --name-only 1c5084f -- plugin/pnpm-lock.yaml` also returning
`0` lines. `plugin/package.json`'s `dependencies` and `devDependencies` blocks are
byte-identical to their Phase 2 state — the only diff in the whole file across the
phase is two added `scripts` entries (`typecheck`, `test`), no dependency or
devDependency change (matching T-03-SC's mitigation, RESEARCH.md's Package
Legitimacy Audit, and every prior plan SUMMARY's own "no new dependency" claim).

## 6. Toolchain gates run for this sweep

All four gates green, run fresh as of this plan (not re-trusted from per-plan spot
checks):

| Gate | Command | Result |
|------|---------|--------|
| Typecheck | `./plugin/node_modules/.bin/tsc --noEmit --project plugin/tsconfig.json` | exit 0 |
| Node test suite | `node --test "plugin/tests/**/*.test.ts"` | 34/34 pass, `# fail 0` |
| Frontend build | `pnpm -C plugin run build` | exit 0 |
| Python suite | `python3 -m pytest tests/ -q` | 180 passed |

## 7. String Inventory verbatim sweep

Every literal in `03-UI-SPEC.md`'s String Inventory table (30 entries: labels,
hints, status text, toast bodies) was checked with a fixed-string (`grep -F`) sweep.
All 30 matched verbatim across the panel's source. One clarification: the `None`
mode-dropdown option label is defined in `plugin/src/panel-helpers.ts`'s
`modeOptions()` (not textually present in `plugin/src/index.tsx` itself, which
imports and renders it via `rgOptions={modeOptions(displayDoc)}`) — the string is
genuinely rendered in the finished panel, just sourced from the shared builder
module rather than duplicated inline in the component file. The sweep was run
against both files for this reason; no source string needed correction.

## 8. Mac-proven vs. device-pending claims

This phase's mechanism (debounce coalescing to one scheduled call, full-document
preservation, the null-vs-`"none"` wire mapping, the flush-and-merge concurrency
guard, the disabled predicate, the String Inventory's exact copy) is proven on the
Mac by 34 `node:test` cases plus `tsc`/`build`/`pytest`. The owner-facing experience
this phase's ROADMAP success criteria actually promise — a flick feeling different,
a mode switch picking up its assigned preset with the overlay closed, a refused save
toasting and snapping back, gamepad traversal of the wide-range sliders — remains
unproven until `device/VERIFY-phase-03.md` is run on the real Legion Go 2, per this
project's established Phase 1/2 deferred-verification pattern (STATE.md's Deferred
Verification table).
