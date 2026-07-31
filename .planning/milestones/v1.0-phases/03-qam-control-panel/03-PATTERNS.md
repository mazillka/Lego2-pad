# Phase 3: QAM control panel - Pattern Map

**Mapped:** 2026-07-30
**Files analyzed:** 2 (1 rewritten in place, 1 new doc)
**Analogs found:** 2 / 2

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|-----------------|----------------|
| `plugin/src/index.tsx` (rewritten in place — the whole panel) | component (frontend RPC consumer) | request-response (RPC) + debounced event-driven (slider drag) | `plugin/src/index.tsx` itself (Phase 2 version, pre-rewrite) | exact — this file grows out of its own prior version, not a foreign analog |
| `plugin/src/panel-helpers.ts` (OPTIONAL, only if extracted per CONTEXT Integration Points) | utility (pure functions: bounds clamp, doc builder, dropdown option builder) | transform | none in codebase (no prior extraction of pure helpers from `index.tsx`) | no analog — new pattern, follow RESEARCH.md Code Examples inline style instead |
| `device/VERIFY-phase-03.md` (new) | test (manual on-device checklist, markdown) | request-response (manual verification steps) | `device/VERIFY-phase-02.md` | exact — same author, same project, same checklist format |
| `tests/test_plugin_backend.py` (NOT modified this phase — backend untouched) | test | — | n/a | out of scope — CONTEXT.md explicitly states "backend's three verbs and the daemon are NOT modified" this phase |

## Pattern Assignments

### `plugin/src/index.tsx` (component, request-response + debounced event-driven)

**Analog:** itself, Phase 2 version (full file read above, 142 lines) — the rewrite keeps these load-bearing pieces and adds new component tree/state on top.

**Imports pattern** (Phase 2, lines 1-6 — extend, don't replace):
```typescript
import { useEffect, useState } from "react";
import { callable, toaster, definePlugin } from "@decky/api";
import { PanelSection, PanelSectionRow, ButtonItem, ToggleField, staticClasses } from "@decky/ui";
import { FaWind } from "react-icons/fa";

import { VERSION } from "./version";
```
Phase 3 adds `SliderField`, `DropdownItem` to the `@decky/ui` import line; `ButtonItem` and the "Refresh state"/"Save config (smoke test)" buttons are dropped (no CTA per UI-SPEC — "No Save button" is the defining UX, D-31/D-32). `useRef` must be added to the React import for the shared debounce timer (RESEARCH.md Pattern 2).

**Type/callable pattern** (lines 12-31 — keep verbatim, this is the RPC contract, unchanged this phase):
```typescript
type ServiceState = { active: boolean; enabled: boolean; pid: number; error?: string };
type State = {
  ok: boolean;
  version?: string;
  service?: ServiceState;
  config?: Record<string, unknown>;
  error?: string;
};
type Result = { ok: boolean; error?: string };

const getState = callable<[], State>("get_state");
const toggleService = callable<[on: boolean], Result>("toggle_service");
const saveConfig = callable<[config: Record<string, unknown>], Result>("save_config");
```
Note `config` is typed as `Record<string, unknown>` in Phase 2 — Phase 3's slider/dropdown code will need a more specific `ConfigDoc`/`Preset` shape (deriving field names/types from `src/ggglide/glide.py`'s `Preset` dataclass and `plugin/main.py`'s `DEFAULT_PRESET`/`PRESET_IDS` constants) layered on top without breaking the `callable<>` binding's existing signature.

**Mount-fetch + refresh pattern** (lines 36-60 — reuse verbatim, this is D-41's "fetch on mount + re-read after every mutation" mechanism):
```typescript
useEffect(() => {
  refresh();
  // eslint-disable-next-line react-hooks/exhaustive-deps
}, []);

async function refresh() {
  try {
    const result = await getState();
    if (!result.ok) {
      toaster.toast({ title: "ggglide", body: result.error ?? "get_state failed" });
      return;
    }
    if (result.service?.error) {
      toaster.toast({ title: "ggglide", body: `service query failed: ${result.service.error}` });
    }
    setState(result);
  } catch (e) {
    toaster.toast({ title: "ggglide", body: `get_state RPC failed: ${String(e)}` });
  }
}
```
Phase 3 changes the `service.error` handling: UI-SPEC's D-29/WR-05 wants an inline status row ("Status unavailable: {service.error}"), not necessarily a toast on every refresh — check UI-SPEC's String Inventory before deciding whether to keep the toast here or move solely to the status row render. The `refresh()` function body (try/catch/toast-on-failure/setState-on-success) itself is the reusable skeleton for every mutation handler.

**Mutation-handler pattern** (lines 62-93 — this is the template for every dropdown/slider/toggle handler in Phase 3):
```typescript
async function onToggleService(next: boolean) {
  try {
    const result = await toggleService(next);
    if (!result.ok) {
      toaster.toast({ title: "ggglide", body: result.error ?? "toggle failed" });
    }
  } catch (e) {
    toaster.toast({ title: "ggglide", body: `toggle_service RPC failed: ${String(e)}` });
  }
  // Never set the displayed value from the requested value -- always
  // re-read real state, so a failed toggle visibly snaps back instead
  // of lying (BCK-02).
  await refresh();
}
```
Every new mutation this phase adds — `writeActivePreset(id)`, `writeCopyToSlot(slot)`, `writeModePreset(mode, id|null)`, and the debounced `doSave(fullDoc)` — follows this exact shape: `try { await verbCall(...); if (!result.ok) toast(result.error) } catch (e) { toast(transport error string) } finally-equivalent: await refresh()`. The fallback strings `"toggle failed"` / `"save failed"` and the transport-exception template `` `${verb} RPC failed: ${String(e)}` `` are pinned verbatim by UI-SPEC's Copywriting Contract — reuse the exact tokens, do not reword.

**definePlugin export** (lines 134-141 — unchanged structurally):
```tsx
export default definePlugin(() => {
  return {
    name: "ggglide",
    titleView: <div className={staticClasses.Title}>ggglide</div>,
    content: <Content />,
    icon: <FaWind />,
  };
});
```
No changes needed here — `alwaysRender` stays unset per RESEARCH.md's explicit recommendation (Anti-Patterns: "Setting `alwaysRender: true`... changes the mount/fetch model D-41 already locked in").

**New pattern this phase introduces (no in-repo analog — copy from RESEARCH.md Pattern 2 verbatim):**
```tsx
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

useEffect(() => {
  return () => {
    if (debounceTimer.current && pendingConfig.current) {
      clearTimeout(debounceTimer.current);
      void saveConfig(pendingConfig.current).catch(() => {});
    }
  };
}, []);
```
`doSave` itself must follow the mutation-handler pattern above but WITHOUT a success toast (D-32 "silent on success — no toast spam"): only the error branch toasts.

---

### `device/VERIFY-phase-03.md` (test, manual checklist)

**Analog:** `device/VERIFY-phase-02.md` (read in full — 60+ lines shown, structure below)

**Header/preamble pattern** (lines 1-34):
```markdown
# Phase N on-device verification checklist

Everything in this phase that pytest on the Mac structurally cannot reach: ...
Nine checks below; work through them in order on the real device after deploying
this phase's plugin code.

**Why these exist as a device checklist, not more pytest:** [reasoning]

**Device:** `deck@192.168.50.76` (matches `deploy-plugin.sh`'s default `GLIDE_HOST`; ...)

**Deploy first, every time before starting check 1:**

    GLIDE_HOST=deck@192.168.50.76 ./deploy-plugin.sh

**Follow the daemon's log throughout** (run in a second terminal for the whole
session):

    ssh -t deck@192.168.50.76 'journalctl -u ggglide -f'
```

**Per-check pattern** (Check 1 example, lines 37-58):
```markdown
## Check N — <short title>

<setup/action prose or numbered steps>

**Expected:** <exact observable outcome, concrete strings/exit codes>

**What a failure means:** <diagnostic branches — what each specific failure mode indicates and where to look next>
```

For Phase 3, checks should map 1:1 to FRT-01..06 plus RESEARCH.md's two Open Questions (debounce-flush-on-QAM-close-mid-drag; the `useQuickAccessVisible` non-requirement is a documentation note, not a check). Suggested check list: (1) toggle + status row reflects real systemd state, (2) slider drag → single settle → single `save_config`/SIGHUP observed in daemon log, (3) rapid multi-slider drag within 300ms → still exactly one write, (4) QAM close mid-drag → value persists (RESEARCH Open Question 1), (5) preset dropdown switch is immediate/undebounced, (6) `default` preset selected → sliders visibly disabled with hint, (7) copy-to-slot writes + toast confirms, (8) mode assignment dropdowns write `mode_presets.desktop`/`.gamescope` including "None"→null, (9) Advanced reveal is collapsed on every fresh QAM open, (10) a forced save failure (e.g. hand-corrupt config then attempt a write) toasts and snaps UI back to daemon truth.

---

## Shared Patterns

### RPC error handling (toast on failure, silent on success for mutations, always re-read after)
**Source:** `plugin/src/index.tsx` lines 41-93 (Phase 2, all three existing async functions)
**Apply to:** every new handler in the Phase 3 rewrite — `onToggleService` unchanged, plus new `writeActivePreset`, `writeCopyToSlot(slot)`, `writeModePreset(mode, value)`, `doSave(fullDoc)` (debounced), `flushOnUnmount`.
```typescript
try {
  const result = await someCallable(args);
  if (!result.ok) {
    toaster.toast({ title: "ggglide", body: result.error ?? "<verb> failed" });
  }
} catch (e) {
  toaster.toast({ title: "ggglide", body: `<verb> RPC failed: ${String(e)}` });
}
await refresh();
```
Per UI-SPEC's Interaction & Timing Contract point 3, the debounced slider path (`doSave`) is the ONE exception: it must NOT toast on the success branch (`result.ok === true`), only on failure — everything else in the app toasts on failure only anyway since Phase 2 never had a success-toast case.

### Toast title / fallback string tokens (pin verbatim, do not reword)
**Source:** `plugin/src/index.tsx` lines 50, 58, 66, 69, 87, 90; confirmed reused verbatim by `03-UI-SPEC.md`'s String Inventory rows "Generic mutating-RPC failure toast" and "Transport-level RPC exception toast".
**Apply to:** all new mutation handlers.
```typescript
toaster.toast({ title: "ggglide", body: result.error ?? "save failed" }); // or "toggle failed"
toaster.toast({ title: "ggglide", body: `${verb}_RPC_verb_name RPC failed: ${String(e)}` });
```

### Full-document save, never patch
**Source:** `plugin/src/index.tsx`'s `onSaveConfig` (lines 77-93, Phase 2) — sends `state.config` back unmodified as the smoke-test proof of D-17's round trip.
**Apply to:** `doSave`/`scheduleSave`, `writeActivePreset`, `writeCopyToSlot`, `writeModePreset` — every mutation builds a full copy of `state.config` with one field changed, never a partial/patch object.

### Never-optimistic re-read (BCK-02 discipline)
**Source:** `plugin/src/index.tsx`'s `onToggleService` comment (lines 71-74, Phase 2): "Never set the displayed value from the requested value -- always re-read real state, so a failed toggle visibly snaps back instead of lying."
**Apply to:** every mutation handler — `await refresh()` unconditionally after the try/catch, regardless of success/failure. Continued verbatim into Phase 3 per D-32/D-34.

### Backend contract (unchanged this phase — read-only reference, do not edit)
**Source:** `plugin/main.py` — `get_state` returns `{ok, version, service:{active,enabled,pid,error?}, config}`; `save_config(config)` validates via `validate_structural` (structural/id checks only, never numeric ranges) then `default_preset_violation` (D-18: any `presets.default` that differs from the `DEFAULT_PRESET` constant refuses the whole save) before an atomic write + `systemctl kill -s HUP`. `toggle_service(on)` pairs start+enable / stop+disable. All three verbs resolve `{ok:false, error}` rather than throwing (transport-level exceptions are the only thing that reach the frontend's `catch`).
**Apply to:** frontend must mirror `BOUNDS` (from `src/ggglide/glide.py`, duplicated as `PRESET_IDS`/`DEFAULT_PRESET` constants in `plugin/main.py`) in `SliderField` min/max/step as a UX guardrail only — the backend remains sole numeric authority. Frontend must never attempt to write into `presets.default` (D-33 disables those controls instead of letting the write be attempted and refused every time).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `plugin/src/panel-helpers.ts` (optional extraction) | utility | transform | No prior extraction of pure helpers exists anywhere in `plugin/src/`; if built, follow RESEARCH.md's Code Examples section (SliderField/DropdownItem prop shapes) and CONTEXT's Integration Points note directly rather than a codebase analog — CONTEXT.md explicitly marks this optional and low-priority ("verified by build + on-device checklist" is an acceptable alternative to extraction). |
| Shared debounce hook (`useRef`+`setTimeout`, flush-on-unmount) | utility (event-driven, debounce) | event-driven | Nothing in the codebase currently debounces anything — this is a wholly new interaction pattern for this project. Copy directly from `03-RESEARCH.md`'s Pattern 2 code block (already verbatim-ready, cross-referenced against React community idiom, not invented here). |

## Metadata

**Analog search scope:** `plugin/src/` (only file: `index.tsx`), `plugin/main.py`, `src/ggglide/glide.py` (BOUNDS/PRESET_IDS/DEFAULT_PRESET source of truth, read-only reference), `device/` (VERIFY-phase-01.md, VERIFY-phase-02.md).
**Files scanned:** 5 (`plugin/src/index.tsx`, `plugin/main.py`, `src/ggglide/glide.py` excerpt, `device/VERIFY-phase-02.md`, `03-UI-SPEC.md`/`03-RESEARCH.md` as design/API-surface sources rather than codebase analogs).
**Pattern extraction date:** 2026-07-30
</content>
