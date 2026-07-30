# Phase 3: QAM control panel - Research

**Researched:** 2026-07-30
**Domain:** Decky Loader frontend (`@decky/ui`/`@decky/api` React panel) — live-tuning UI over an existing, unmodified RPC backend
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Panel layout & hierarchy**
- **D-27:** Section order: Status+toggle → Preset selector → Physics sliders (threshold, friction, speed, curve) → Mode assignment → Advanced (collapsed). Status first — "is it even on" is the #1 glance question.
- **D-28:** Slider ranges/steps are derived from the daemon's `BOUNDS` table in `src/ggglide/glide.py` (e.g. flick_threshold 500–10000 step 100, friction 0.5–10 step 0.1, speed_scale 0.1–3 step 0.05, curve 0–1 step 0.05) — the UI must never produce a value the daemon refuses. Planner aligns exact numbers with `BOUNDS`.
- **D-29:** Status display: `ToggleField` labeled "Inertia" + a status row showing service state and version; `service.error` renders as a distinct error row (reuse the Phase 2 WR-05 pattern).
- **D-30:** UI language: English labels (Decky/Steam ecosystem convention).

**Live-apply behavior (FRT-02)**
- **D-31:** Drag updates local state instantly; ~300ms after the last change → ONE `save_config` with the full v2 doc. A single settle produces a single write (success criterion 2). Debounce is per-document, not per-slider — rapid multi-slider edits within the window coalesce into one save.
- **D-32:** Silent on success — no toast spam while tuning. Errors toast. Panel re-reads `get_state` after each save so controls always reflect daemon truth.
- **D-33:** When the `default` preset is active, physics sliders (and advanced preset fields) are **disabled** with the hint "Select a custom preset to tune" — `default` is immutable and the backend refuses such writes. No copy-on-write magic. (Post-migration the active preset is `custom1`, so this is a rare edge.)
- **D-34:** A refused/failed save toasts the error AND re-reads state, snapping controls back to actual values — the UI never drifts from what the daemon runs.

**Presets & mode assignment (FRT-03/04)**
- **D-35:** Preset selector is a `DropdownItem` listing `default` + custom slots by stored label; selecting writes `active_preset` immediately (discrete change, no debounce) and re-reads state.
- **D-36:** Save-to-slot is a `DropdownItem` "Copy current values to…" → Custom 1/2/3; fires one `save_config` copying the active preset's physics into the chosen slot; toast confirms. `default` is never a target.
- **D-37:** Preset labels are NOT editable from the QAM in this milestone (overlay text input is painful); dropdowns display stored labels; labels change only by hand-editing config.json.
- **D-38:** Mode assignment: two `DropdownItem`s — "Desktop" and "Game Mode" — each listing all presets + "None"; "None" maps to `null` (D-06 opt-out); selection writes immediately.

**Advanced section & errors (FRT-05/06)**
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

### Deferred Ideas (OUT OF SCOPE)
- Preset label editing from the QAM (D-37) — deferred out of this milestone; config.json hand-edit remains the path.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-------------------|
| FRT-01 | User can toggle the daemon on/off from QAM and see its real status | `ToggleField`/status-row prop shapes verified (Code Examples); panel lifecycle (Pattern 1) confirms mount-time `get_state()` fetch is the correct resync point. |
| FRT-02 | User can adjust physics live via sliders (threshold, friction, speed, curve) with ~300ms debounced apply — no Save button | `SliderField` full prop surface verified (Code Examples); shared per-document debounce pattern + flush-on-unmount fix for the QAM-close-mid-drag edge case (Pattern 2, Pitfall 1). |
| FRT-03 | User can select a preset and save current values to a custom slot; `default` preset is immutable | `DropdownItem` prop surface + the `onChange` "whole option object" gotcha verified (Code Examples, Pitfall 3); `disabled` prop on sliders ties directly to `active_preset === "default"`. |
| FRT-04 | User can assign presets to desktop and gamescope modes (auto-mode dropdowns) | Same `DropdownItem` pattern as FRT-03, applied to `mode_presets.desktop`/`mode_presets.gamescope`, `null` for "None". |
| FRT-05 | Advanced section (collapsed): stop_speed, max_speed, tap-click toggle | `ToggleField`-gated conditional render confirmed as the correct idiom given verified remount-per-open lifecycle (Pattern 1, Pitfall 4); advanced fields share the same debounce group as main sliders (Pattern 2). |
| FRT-06 | Backend errors surface as toasts (only feedback channel on-device) | Existing Phase 2 toast pattern in `index.tsx` is unchanged and reused; `DropdownItem`/`SliderField`/`ToggleField` `onChange` handlers all route failures through the same `try/catch` + `toaster.toast` + `refresh()` path documented in Architecture Patterns. |
</phase_requirements>

## Summary

This phase is almost entirely a frontend-implementation problem: the RPC contract (`get_state`/`toggle_service`/`save_config`), the config schema (`BOUNDS`, `PRESET_IDS`, `DEFAULT_PRESET`), and the UI component/copy contract (`03-UI-SPEC.md`) are all already locked. What the planner still needs — and what this research resolves — is the exact `@decky/ui` component API surface (read directly from the installed package's `.d.ts` files, not docs, since the package is already `pnpm install`ed in `plugin/node_modules`) and the two behavioral unknowns the UI-SPEC explicitly deferred: (1) whether the panel's React tree unmounts when the QAM closes, and (2) what happens to an in-flight 300ms debounce timer if it does.

Both were resolved by reading Decky Loader's own frontend source directly (`frontend/src/components/PluginView.tsx`, fetched from `SteamDeckHomebrew/decky-loader` on GitHub): a plugin's `content` element is rendered under `{(visible || activePlugin.alwaysRender) && activePlugin.content}`. Since this project's `plugin.json`/`index.tsx` never sets `alwaysRender`, `Content()` is **conditionally rendered** — it fully unmounts when the QAM closes and fully remounts (all hooks re-run from scratch) when it reopens. This confirms D-41's stated assumption ("QAM remounts on open") as fact rather than assumption, but it also surfaces an edge case the CONTEXT/UI-SPEC did not address: closing the QAM within the 300ms debounce window can drop a pending slider write if the debounce hook's cleanup clears the timer on unmount (the standard React idiom). See Common Pitfalls and Open Questions.

**Primary recommendation:** Build the panel as a single `useRef`-based debounce (no new dependency — do not add `lodash` or a debounce library) that (a) mirrors `state.config` into local pending-edit state, (b) resets one shared `setTimeout(…, 300)` on every debounced field's `onChange`, and (c) **flushes the pending save synchronously in the debounce's unmount-cleanup** rather than clearing it silently, so a QAM-close-mid-drag still produces the write success criterion 2 promises. All `@decky/ui` component props used below (`SliderField`, `DropdownItem`, `ToggleField`, `PanelSection`, `PanelSectionRow`, `ItemProps.description`) are copied verbatim from the installed `@decky/ui@4.12.0` type declarations, not reconstructed from memory or docs.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Toggle daemon on/off, show real status | API/Backend (Phase 2 `Plugin.toggle_service`/`get_state`, unmodified) | Browser/Client (renders `ToggleField` + status row) | Backend already owns the systemd truth (BCK-02/03); frontend is a pure display + intent-sender. |
| Debounced physics slider apply (FRT-02) | Browser/Client (debounce timer, pending-edit state, full-doc build) | API/Backend (`save_config` validation + atomic write + SIGHUP) | The 300ms coalescing is a UI concern with no backend awareness — the backend sees one `save_config` call and does not know or care how many drag ticks produced it. |
| Preset select / copy-to-slot / mode assignment (FRT-03/04) | Browser/Client (dropdown state, discrete `onChange`→`save_config`) | API/Backend (structural validation, `default`-immutability refusal) | Same full-doc-save path as sliders, just undebounced. |
| Advanced reveal (FRT-05) | Browser/Client only | — | Pure `useState(false)` gating a conditional render — never touches `config` or the backend. |
| Error surfacing (FRT-06) | Browser/Client (toast rendering, error row) | API/Backend (produces the `{ok:false, error}` string / `service.error`) | Frontend has no error-classification logic — it displays whatever string the backend or transport gives it, verbatim. |
| Slider bounds enforcement | Backend + Daemon (existing, D-16/BOUNDS) | Browser/Client (SliderField `min`/`max`/`step` mirrors BOUNDS as a UX guardrail only) | The daemon is the sole range authority; the frontend's bounds can never be stricter or looser than BOUNDS without becoming a second source of truth — D-28 already pins this. |

## Standard Stack

### Core
No new packages this phase. The frontend dependency set was fixed and audited in Phase 2 / `.claude/CLAUDE.md`:

| Library | Version (installed) | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `@decky/api` | `1.1.3` [VERIFIED: installed package, `plugin/node_modules/.pnpm/@decky+api@1.1.3`] | `callable`, `toaster`, `definePlugin`, `useQuickAccessVisible` | Locked stack (CLAUDE.md); already wired in Phase 2's `index.tsx`. |
| `@decky/ui` | `4.12.0` (satisfies package.json's `^4.11.0`) [VERIFIED: installed package, `plugin/node_modules/@decky/ui/package.json`] | `PanelSection`, `PanelSectionRow`, `ToggleField`, `SliderField`, `DropdownItem` | Locked stack; the actual component prop shapes for this phase were read directly from this installed version's `.d.ts` files (see Code Examples) rather than assumed from docs — HIGH confidence, no docs/version drift risk. |
| `react-icons` | `5.3.0` | `FaWind` sidebar icon (already in use, D per CLAUDE.md discretion note "keep FaWind") | Unchanged from Phase 2. |

### Supporting
No new supporting libraries needed. Specifically **do not add `lodash` or `use-debounce`** — the debounce this phase needs is a single shared `setTimeout`/`useRef` (≈15 lines, see Code Examples), and CLAUDE.md's Supporting Libraries table is deliberately minimal (`react-icons`, `tslib` only). Adding a dependency for a 15-line pattern contradicts that precedent.

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Hand-rolled `useRef` + `setTimeout` debounce | `lodash.debounce` (confirmed real-world precedent: `aarron-lee/SimpleDeckyTDP`'s `settingsMiddleware.ts` uses `debounce(persistTdp, 1000)` from `lodash`) [VERIFIED: GitHub source, `aarron-lee/SimpleDeckyTDP`] | lodash's `debounce` handles trailing/leading edge and `.cancel()`/`.flush()` out of the box, which would directly solve the unmount-flush pitfall below. Worth reconsidering only if the hand-rolled flush-on-unmount logic proves fiddly during implementation — otherwise the extra dependency isn't justified for one call site. |
| `SliderField`'s built-in `min`/`max`/`step` only | `editableValue: true` (a real prop on the installed `SliderFieldProps`, see Code Examples) | `speed_scale` has 199 discrete steps (0.01 increments over 0.01–2.0) and `stop_speed`/`max_speed` have ~195–199 steps each — D-pad/analog-stick traversal of that many steps is slow. `editableValue` opens Steam's on-screen keyboard for direct numeric entry as a fallback, without changing the locked step size (D-28). Recommended, not mandated — flag as Claude's Discretion territory the CONTEXT already grants ("exact SliderField step values and notch labels"). |

**Installation:** None — no `pnpm install` needed this phase; every package used is already present in `plugin/package.json` from Phase 2.

**Version verification:** Confirmed directly against the installed tree (not registry lookup, since nothing new is installed):
```bash
cat plugin/node_modules/@decky/ui/package.json | grep '"version"'   # 4.12.0
cat plugin/node_modules/.pnpm/@decky+api@1.1.3/node_modules/@decky/api/package.json | grep '"version"'  # 1.1.3
```

## Package Legitimacy Audit

**No new packages are introduced by this phase.** All dependencies (`@decky/api@1.1.3`, `@decky/ui@4.12.0`, `react-icons@5.3.0`, `tslib`) were installed and audited in Phase 2 / `.claude/CLAUDE.md`'s Technology Stack section, which already contains a full legitimacy audit (age, publish cadence, official-repo cross-check) for each. Re-running the Package Legitimacy Gate is not applicable — there is nothing new to check.

| Package | Registry | Disposition |
|---------|----------|-------------|
| `@decky/api` 1.1.3 | npm | Approved (Phase 2 audit, CLAUDE.md) |
| `@decky/ui` 4.12.0 | npm | Approved (Phase 2 audit, CLAUDE.md) |
| `react-icons` 5.3.0 | npm | Approved (Phase 2 audit, CLAUDE.md) |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
QAM opens (Steam overlay)
    │
    ▼
Decky Loader's PluginView renders {visible && activePlugin.content}
    │  (full mount — see "Panel lifecycle" pitfall below)
    ▼
Content() mounts
    │
    ├─ useEffect(mount) ──► getState() ──► setState(result)
    │                                          │
    │                                          ▼
    │                              render: status row, toggle,
    │                              preset/mode dropdowns, sliders
    │                              (disabled if active_preset==="default"),
    │                              collapsed Advanced section
    │
    ├─ owner drags a slider ──► onChange(value) ──► update local
    │       pending-edit copy of config ──► reset shared debounce timer
    │       (300ms since last change across ANY of the 7 debounced fields)
    │              │
    │              ▼ (timer fires OR component unmounts — see pitfall)
    │        saveConfig(pendingFullDoc) ──► backend validates ─┬─► ok:true
    │                                                          └─► ok:false
    │              │                                                │
    │              ▼                                                ▼
    │        refresh() (get_state)                          toast(error) +
    │              │                                          refresh()
    │              ▼
    │        render reflects daemon truth (never the
    │        locally-typed value if save failed)
    │
    ├─ owner picks a preset/mode dropdown ──► onChange(option) ──►
    │       saveConfig(fullDocWithChange) immediately (no debounce) ──►
    │       refresh()
    │
    └─ QAM closes ──► Content() unmounts (state discarded, effects
           cleaned up) ──► next QAM open is a fresh mount + fresh fetch
           (this IS the app's only resync mechanism, D-41)
```

### Recommended Project Structure
No new files — this phase edits `plugin/src/index.tsx` in place (per CONTEXT's Integration Points: "single file where the panel lives"). If the debounce/bounds-clamping/dropdown-option-builder helpers are extracted for testability (CONTEXT explicitly allows this), a minimal addition would be:
```
plugin/src/
├── index.tsx        # Content() component, definePlugin — unchanged file, new JSX
└── panel-helpers.ts # OPTIONAL: pure functions (buildOptions, clampToBounds,
                      # buildDebouncedDoc) extracted only if test coverage is wanted
```

### Pattern 1: Panel lifecycle — mount/unmount is real, not a display toggle
**What:** Decky Loader's `PluginView` conditionally renders a plugin's `content` element: `{(visible || activePlugin.alwaysRender) && activePlugin.content}` — `visible` comes from `useQuickAccessVisible()` inside decky-loader itself, and `alwaysRender` is an opt-in field on the `Plugin` object this project's `definePlugin(() => ({...}))` returns.
**When to use:** This project's `index.tsx` does not set `alwaysRender` (matching the existing Phase 2 code), so the default (`undefined`/falsy) applies: `Content()` is unmounted whenever the QAM is closed and remounted fresh whenever it reopens. Every `useState`/`useRef` inside `Content()` resets to its initializer on each QAM open; the mount-time `useEffect(() => { refresh() }, [])` therefore genuinely fires on every open, matching D-41's no-polling design.
**Example:**
```tsx
// Source: SteamDeckHomebrew/decky-loader, frontend/src/components/PluginView.tsx (GitHub, fetched directly)
<ErrorBoundary>{(visible || activePlugin.alwaysRender) && activePlugin.content}</ErrorBoundary>
```
```ts
// Source: @decky/api installed source, plugin/node_modules/.pnpm/@decky+api@1.1.3/.../src/types.ts
export interface Plugin {
  name: string;
  version?: string;
  icon: JSX.Element;
  content?: JSX.Element;   // a single element instance, created once in definePlugin's factory
  onDismount?(): void;     // fires on PLUGIN unload (uninstall/decky-loader restart), NOT on QAM close
  alwaysRender?: boolean;  // true = content stays mounted across QAM close/open (opt-in, unused here)
  titleView?: JSX.Element;
}
```

### Pattern 2: Shared per-document debounce (D-31)
**What:** One `useRef<ReturnType<typeof setTimeout> | null>` holding the pending timer, reset on every debounced field's `onChange`, firing exactly one `saveConfig` with the whole pending document.
**When to use:** All 7 fields named in D-31/D-40 (flick_threshold, friction, speed_scale, curve, stop_speed, max_speed, tap_click_in_gamescope) share the *same* timer — never one timer per field.
**Example:**
```tsx
// Pattern synthesized from React's own documented useRef+setTimeout idiom
// (cross-referenced across multiple independent community sources via
// WebSearch — this is the standard idiom, not a single-source claim)
// [CITED: general React community idiom — useRef-based debounced callback with cleanup]
const debounceTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
const pendingConfig = useRef<Record<string, unknown> | null>(null);

function scheduleSave(nextConfig: Record<string, unknown>) {
  pendingConfig.current = nextConfig;
  setState((s) => (s ? { ...s, config: nextConfig } : s)); // instant local reflect
  if (debounceTimer.current) clearTimeout(debounceTimer.current);
  debounceTimer.current = setTimeout(() => {
    debounceTimer.current = null;
    const toSave = pendingConfig.current;
    pendingConfig.current = null;
    if (toSave) void doSave(toSave); // saveConfig + refresh(), silent on success (D-32)
  }, 300);
}

// Flush-on-unmount (see Common Pitfalls — QAM close mid-drag):
useEffect(() => {
  return () => {
    if (debounceTimer.current && pendingConfig.current) {
      clearTimeout(debounceTimer.current);
      // fire-and-forget: component is unmounting, do not setState from the
      // result — just get the write to the daemon before the timer would
      // otherwise have fired.
      void saveConfig(pendingConfig.current).catch(() => {});
    }
  };
}, []);
```

### Anti-Patterns to Avoid
- **One debounce timer per slider:** Produces up to 7 separate `save_config` calls if the owner touches multiple sliders within the same 300ms window — directly violates success criterion 2 ("a single settle produces a single write rather than a storm"). D-31 is explicit that the debounce is per-document.
- **Debouncing the dropdowns:** Preset select, copy-to-slot, and both mode-assignment dropdowns must fire immediately (D-35/D-36/D-38) — a discrete tap is a completed intent, not a drag-in-progress.
- **Optimistic UI on save:** Never render the locally-typed slider value as truth after a save resolves — always re-read `get_state()` and render exactly that, success or failure (D-32/D-34, continuing Phase 2's BCK-02 discipline already in `index.tsx`).
- **Setting `alwaysRender: true` to "fix" the debounce-flush problem:** Tempting, but changes the mount/fetch model D-41 already locked in (no-polling, fetch-on-mount-only) — a component that never unmounts would need its own visibility-driven refresh via `useQuickAccessVisible()` to avoid showing stale state across a whole play session between QAM opens. Solve the flush problem in the debounce cleanup instead (Pattern 2), not by changing the lifecycle model.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Collapsible "Advanced" section | A custom accordion/disclosure component | `ToggleField` + local `useState(false)` gating a conditional render | `@decky/ui` has no accordion primitive — D-39 already settled on this as the idiomatic substitute; confirmed no `Accordion`/`Collapsible` export exists in the installed package's `index.d.ts`. |
| Numeric input for wide-range sliders | A custom "tap to open keyboard" button next to the slider | `SliderField`'s own `editableValue?: boolean` prop | The prop already exists on the installed `SliderFieldProps` — Steam's client handles the on-screen-keyboard flow internally when set. |
| Debounce | A debounce library (lodash, use-debounce) | `useRef` + `setTimeout`, ~15 lines (Pattern 2) | One call site, no cancel/flush API surface needed beyond what's shown; adding a dependency for this is disproportionate (see Alternatives Considered). |

**Key insight:** Every "hard part" of this phase (bounds validation, default-preset immutability, atomic config writes, SIGHUP reload) is already solved in the Phase 1/2 backend and daemon. The only genuinely new logic this phase writes is UI state shaping (pending-edit doc, shared debounce, dropdown option lists) — all of which are plain React/TS, not framework gaps.

## Common Pitfalls

### Pitfall 1: QAM-close-mid-drag can silently drop a pending debounced write
**What goes wrong:** Owner drags a slider, then immediately closes the QAM (e.g. taps a shoulder button to resume gameplay) before the 300ms debounce fires. If the debounce is implemented with the "textbook" `useEffect` cleanup pattern (`return () => clearTimeout(timerRef.current)`), that cleanup runs on unmount and **cancels** the pending save — the last drag's value never reaches `save_config`.
**Why it happens:** `Content()` genuinely unmounts on QAM close (Pattern 1, verified against decky-loader source) — this isn't a hypothetical, it's this project's actual runtime behavior with `alwaysRender` unset.
**How to avoid:** The unmount cleanup must **flush** (fire the pending `saveConfig` immediately, fire-and-forget, no `setState` afterward since the component is gone) rather than simply `clearTimeout`. See Pattern 2's flush-on-unmount example.
**Warning signs:** On-device testing where a fast flick-slider-adjust-then-close-QAM sequence doesn't persist — the daemon keeps running the old value even though the slider visually showed the new one for a moment.

### Pitfall 2: Wide-range sliders are slow to traverse with a D-pad/stick
**What goes wrong:** `speed_scale` (0.01–2.0 step 0.01 = 199 steps), `stop_speed` (1–200 step 1 = 199 steps), and `max_speed` (500–20000 step 100 = 195 steps) are each nearly 200 discrete positions. `@decky/ui`'s `SliderField` is a thin wrapper around Steam's own webpack-injected component (confirmed: the installed `SliderField.js` does a runtime module lookup into `CommonUIModule`, not a locally-defined implementation) — its default gamepad/D-pad step behavior is one `step` per press unless tuned.
**Why it happens:** D-28 derives the step size directly from `BOUNDS`' own numeric precision (by design, so the UI can never offer an out-of-range value) — that precision was chosen for the *daemon's* validation granularity, not for gamepad ergonomics.
**How to avoid:** Set `minimumDpadGranularity` (a real prop on the installed `SliderFieldProps`) to a coarser per-press increment than `step`, and/or set `editableValue: true` so the owner can jump straight to a value via the on-screen keyboard instead of stepping through ~200 positions. This is squarely inside the CONTEXT's "Claude's Discretion" grant for exact slider tuning — not a re-litigation of D-28's step values themselves.
**Warning signs:** On-device testing where reaching one end of `speed_scale` or `stop_speed` via the gamepad takes an uncomfortably long time.

### Pitfall 3: `DropdownItem.onChange` hands back the whole option object, not the raw value
**What goes wrong:** Code that does `onChange={(value) => writePreset(value)}` and treats `value` as the preset id string will store an object where a string was expected, corrupting `active_preset`/`mode_presets`.
**Why it happens:** The installed `DropdownItemProps`' `onChange?(data: SingleDropdownOption): void` signature passes the full `{ data, label }` option, not `data` alone — confirmed directly from `plugin/node_modules/@decky/ui/dist/components/Dropdown.d.ts`.
**How to avoid:** Always destructure: `onChange={(option) => writePreset(option.data)}`. Each `rgOptions` entry's `data` field should be set to the raw preset id (`"default"`/`"custom1"`/…/`null` for "None"), and `selectedOption` should be set to that same raw value (not the wrapper object) for the dropdown to correctly reflect current state.
**Warning signs:** TypeScript will actually catch this at compile time if `writePreset` is typed to accept a `string | null` and the handler passes the raw callback argument without destructuring — treat any `any`-typed `onChange` handler here as a signal to double check.

### Pitfall 4: Advanced section's local `useState(false)` resets are a feature, not a bug — but only because of Pitfall 1's lifecycle
**What goes wrong (if misunderstood):** A developer might try to persist "Show advanced" across QAM opens (e.g. by storing it in `config` or `localStorage`), assuming the collapse state should be sticky like a normal settings panel.
**Why it happens:** D-39 explicitly wants "collapsed on every panel open" — and because `Content()` genuinely remounts each open (Pattern 1), a plain `useState(false)` already delivers exactly that with zero extra code. Trying to make it sticky would require deliberately working against the natural remount behavior.
**How to avoid:** Leave it as local `useState(false)` with no persistence — this is the simplest correct implementation, not a shortcut.
**Warning signs:** None expected if D-39 is read literally; flagged here only because Pitfall 1 made the remount behavior explicit for the first time and it's worth confirming the "collapsed every time" requirement is a natural consequence, not something requiring separate persistence-prevention logic.

## Code Examples

### SliderField — full prop surface (verified from installed package)
```ts
// Source: plugin/node_modules/@decky/ui/dist/components/SliderField.d.ts (@decky/ui 4.12.0, installed)
export interface SliderFieldProps extends ItemProps {   // ItemProps: label, description, disabled via layout, etc.
    value: number;
    min?: number;
    max?: number;
    step?: number;
    notchCount?: number;
    notchLabels?: NotchLabel[];       // { notchIndex, label, value? }
    notchTicksVisible?: boolean;
    showValue?: boolean;
    resetValue?: number;
    disabled?: boolean;
    editableValue?: boolean;          // opens on-screen keyboard for direct entry
    validValues?: 'steps' | 'range' | ((value: number) => boolean);
    valueSuffix?: string;
    minimumDpadGranularity?: number;  // coarser per-press step for gamepad nav
    onChange?(value: number): void;
    className?: string;
}
```
```tsx
// Usage matching D-28/UI-SPEC's flick_threshold row, using ItemProps.description
// for the hint text instead of a manual extra PanelSectionRow (ItemProps has a
// dedicated `description` slot — confirmed in Item.d.ts — so the UI-SPEC's
// "hint text row below the slider" can be the SliderField's own `description`
// prop rather than a sibling PanelSectionRow; either satisfies the UI-SPEC's
// intent, description is the more idiomatic @decky/ui mechanism).
<PanelSectionRow>
  <SliderField
    label="Flick threshold"
    description="Minimum swipe speed that counts as a flick"
    value={pending.flick_threshold}
    min={100} max={5000} step={100}
    showValue
    disabled={activePreset === "default"}
    onChange={(v) => scheduleSave(withField("flick_threshold", v))}
  />
</PanelSectionRow>
```

### ItemProps — the shared base every Item-family component extends
```ts
// Source: plugin/node_modules/@decky/ui/dist/components/Item.d.ts (@decky/ui 4.12.0, installed)
export interface ItemProps {
    label?: ReactNode;
    description?: ReactNode;   // <- use this for hint text (SliderField/ToggleField/DropdownItem all get it free)
    children?: ReactNode;
    layout?: 'below' | 'inline';
    icon?: ReactNode;
    bottomSeparator?: 'standard' | 'thick' | 'none';
    childrenContainerWidth?: 'min' | 'max' | 'fixed';
    indentLevel?: number;
    tooltip?: string;
    highlightOnFocus?: boolean;
}
```

### DropdownItem — full prop surface (verified from installed package)
```ts
// Source: plugin/node_modules/@decky/ui/dist/components/Dropdown.d.ts (@decky/ui 4.12.0, installed)
export interface SingleDropdownOption { data: any; label: ReactNode; options?: never; }
export interface DropdownProps {
    rgOptions: DropdownOption[];
    selectedOption: any;              // must equal an option's `data`, not the option object
    disabled?: boolean;
    onChange?(data: SingleDropdownOption): void;   // <- receives the WHOLE option, see Pitfall 3
    strDefaultLabel?: string;
    focusable?: boolean;
    // ...menu positioning/render-value props omitted, unused this phase
}
export type DropdownItemProps = DropdownProps & ItemProps;
```
```tsx
// Preset dropdown (D-35)
<PanelSectionRow>
  <DropdownItem
    label="Preset"
    rgOptions={presetOptions} // [{data:"default",label:"Default"},{data:"custom1",label:presets.custom1.label},...]
    selectedOption={config.active_preset}
    onChange={(option) => writeActivePreset(option.data)}
  />
</PanelSectionRow>
```

### ToggleField — full prop surface (verified from installed package)
```ts
// Source: plugin/node_modules/@decky/ui/dist/components/ToggleField.d.ts (@decky/ui 4.12.0, installed)
export interface ToggleFieldProps extends ItemProps {
    highlightOnFocus?: boolean;
    checked: boolean;
    disabled?: boolean;
    onChange?(checked: boolean): void;
}
```

### PanelSection / PanelSectionRow (verified from installed package)
```ts
// Source: plugin/node_modules/@decky/ui/dist/components/Panel.d.ts (@decky/ui 4.12.0, installed)
export interface PanelSectionProps { title?: string; spinner?: boolean; children?: ReactNode; }
export interface PanelSectionRowProps { children?: ReactNode; }
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|---------------|--------|
| `decky-frontend-lib` `ServerAPI` wrapper (`{success, result}` shape) | `@decky/api` `callable<Args, Return>` (throws/resolves directly) | Sept 2024+ per official migration guide (already documented in CLAUDE.md) | Already fully adopted in Phase 2's `index.tsx` — no action needed this phase, noted here only for completeness since it affects how errors are caught (`try/catch`, already the existing pattern). |

**Deprecated/outdated:** None specific to this phase — the component APIs used (`SliderField`, `DropdownItem`, `ToggleField`) are stable across `@decky/ui` 4.x; no breaking changes between the `^4.11.0` package.json constraint and the installed `4.12.0`.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The `useRef`+`setTimeout` debounce idiom shown in Pattern 2 is "the standard" approach (cross-referenced across several independent WebSearch results, not one single authoritative doc) | Architecture Patterns, Pattern 2 | Low — this is a well-established, uncontroversial JS/React idiom; even if a different debounce shape is chosen during planning, the flush-on-unmount requirement (Pitfall 1) still applies regardless of implementation. |
| A2 | `minimumDpadGranularity`'s exact runtime effect (how many raw steps one D-pad press skips) is inferred from its name and type position alongside `step`/`notchCount` — the actual Steam-client-side behavior was not observable from source (the shipped `SliderField.js` is a runtime lookup into Steam's own webpack bundle, not inspectable statically) | Common Pitfalls, Pitfall 2 | Medium — if the prop behaves differently than its name implies, the recommended fix for slow D-pad traversal may need on-device tuning rather than a fixed value; `editableValue` is a lower-risk fallback since its behavior (opens keyboard) is unambiguous from the type name and matches known Steam OSK patterns. |

## Open Questions

1. **Should the debounce's unmount-flush call `saveConfig` fire-and-forget, or should the plan require an on-device check confirming it actually reaches the daemon before the QAM's WebSocket/RPC channel itself is torn down?**
   - What we know: `Content()` unmounts synchronously with the QAM closing (Pattern 1); a `saveConfig(...)` call started in the unmount cleanup is a promise that continues running after unmount, and `@decky/api`'s `callable` transport is a WS RPC call to a backend process wholly independent of the QAM's visibility (Phase 2's `Plugin.save_config` doesn't care whether the QAM is open).
   - What's unclear: Whether Decky Loader's own transport ever tears down or throttles in-flight calls specifically because the QAM UI closed (as opposed to the whole plugin unloading) — this wasn't found documented and isn't inspectable without the real device.
   - Recommendation: Treat this as a `device/VERIFY-phase-03.md` on-device checklist item (drag a slider, immediately close the QAM within 300ms, reopen and confirm the value persisted) rather than something resolvable from source alone — matches this project's existing pattern of deferring device-only truths to the VERIFY checklist (see Phase 1/2 precedent in STATE.md).

2. **Does `useQuickAccessVisible()` need to be used anywhere in this phase's panel, or is it exclusively decky-loader's own internal concern?**
   - What we know: It's exported from `@decky/api` and is what decky-loader's own `PluginView` uses to decide `visible`; a plugin's own content component could theoretically also call it (e.g. to detect "about to unmount" one render earlier).
   - What's unclear: Whether calling it inside `Content()` would provide any earlier signal than the unmount cleanup already does, given `visible` and the unmount both change on the same QAM-close event.
   - Recommendation: Not needed for this phase — the unmount-cleanup flush (Pattern 2) is sufficient and doesn't require importing `useQuickAccessVisible`. Documented only so the planner doesn't independently rediscover this hook mid-plan and wonder if it's required.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| pnpm | Frontend build (`pnpm run build`) | ✓ | 9.15.0 | — |
| node | Build toolchain | ✓ | v22.22.2 | — |
| `@decky/ui`/`@decky/api` (already installed) | Panel components/RPC | ✓ | 4.12.0 / 1.1.3 | — |
| Real Legion Go 2 device + Decky Loader v3.2.8-pre1 | On-device verification (`device/VERIFY-phase-03.md`), the two Open Questions above | ✗ (not available to this research session) | — | Deferred to `device/VERIFY-phase-03.md`, same pattern as Phase 1/2's deferred verification already tracked in STATE.md. |

**Missing dependencies with no fallback:** none blocking planning or implementation — only on-device *verification* is deferred, matching the existing project pattern.

**Missing dependencies with fallback:** Real-device checks (Open Questions 1) — fallback is the deferred-verification checklist pattern already established for Phases 1 and 2.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-------------------|
| V2 Authentication | No | Single-owner local device, no auth concept anywhere in this stack (unchanged from Phase 2's threat model). |
| V3 Session Management | No | No sessions — Decky's WS RPC to a root-flagged local plugin process is the entire transport, already covered by Phase 2. |
| V4 Access Control | No | No multi-user/role distinction; the device has exactly one owner-operator by design (PROJECT.md). |
| V5 Input Validation | Yes | Frontend mirrors `BOUNDS` in `SliderField` `min`/`max`/`step` as a UX guardrail (D-28); the backend's `validate_structural`/`default_preset_violation` (Phase 2, unmodified) remain the sole authority — frontend validation is advisory only and must never be treated as sufficient on its own. |
| V6 Cryptography | No | No crypto operations in this phase (or anywhere in this project — config.json is plaintext by design, local-device-only). |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|----------------------|
| Malformed/out-of-range `save_config` payload sent from a compromised or buggy frontend | Tampering | Backend's `validate_structural` + `default_preset_violation` (Phase 2, unchanged) reject the write before it touches disk — this phase's frontend must not bypass or duplicate that logic, only stay within `BOUNDS` as a courtesy. |
| Operator-editable preset `label` strings rendered in dropdowns/toasts (D-37: hand-edited via `config.json`, not this UI) | Information Disclosure (low-severity, self-inflicted) | React's default JSX text-node escaping neutralizes any HTML/script-like content in a `label` string automatically — no `dangerouslySetInnerHTML` is used anywhere in this panel, so this is a non-issue by construction, not something requiring new code. |

## Sources

### Primary (HIGH confidence)
- `plugin/node_modules/@decky/ui/dist/components/{SliderField,Dropdown,ToggleField,Panel,Item}.d.ts` — installed package v4.12.0, read directly — every component prop table in this document is copied verbatim from here.
- `plugin/node_modules/.pnpm/@decky+api@1.1.3/node_modules/@decky/api/src/{types.ts,index.ts}` — installed package v1.1.3, read directly — `Plugin` interface (`content`, `alwaysRender`, `onDismount`), `useQuickAccessVisible`, `definePlugin`.
- `SteamDeckHomebrew/decky-loader` — `frontend/src/components/PluginView.tsx`, fetched directly via `gh api` — the `{(visible || activePlugin.alwaysRender) && activePlugin.content}` conditional render that resolves the panel-lifecycle question.
- `src/ggglide/glide.py` (this repo) — `Preset`, `PRESET_IDS`, `DEFAULT_PRESET`, `BOUNDS` — exact slider ranges/steps, cross-checked against `03-UI-SPEC.md`'s table (identical).
- `plugin/main.py`, `plugin/src/index.tsx`, `plugin/package.json` (this repo) — existing Phase 2 wiring this phase extends.

### Secondary (MEDIUM confidence)
- `aarron-lee/SimpleDeckyTDP` — `src/redux-modules/settingsMiddleware.ts`, `src/components/molecules/TdpSlider.tsx`, fetched via `gh api` — confirms `lodash.debounce` as a real-world precedent for slider-write debouncing in a shipped Decky plugin (used as a documented Alternative Considered, not the recommended path).

### Tertiary (LOW confidence)
- WebSearch results on "React useRef setTimeout debounce cleanup" — general community idiom, cross-referenced across ~8 independent results, no single authoritative source; used only to confirm the debounce pattern shown is conventional, not to source any project-specific fact.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new packages; existing versions confirmed by reading the installed package.json files directly.
- Architecture (component APIs, panel lifecycle): HIGH — sourced from the actual installed `@decky/ui`/`@decky/api` type declarations and Decky Loader's own GitHub source, not documentation paraphrase or training-data recall.
- Pitfalls: HIGH for Pitfalls 1, 3, 4 (directly derived from verified source); MEDIUM for Pitfall 2 (`minimumDpadGranularity`'s exact runtime magnitude is inferred, not observed — see Assumption A2).

**Research date:** 2026-07-30
**Valid until:** 30 days (frontend/component-API research; the installed package versions are pinned in `plugin/package.json`'s lockfile and won't drift without an explicit `pnpm update`, but Decky Loader itself is on a `-pre1` release cadence — re-verify `alwaysRender`/`PluginView` behavior if the device's Decky Loader version changes materially before implementation).
