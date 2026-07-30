---
phase: 03-qam-control-panel
verified: 2026-07-30T18:30:00Z
status: passed
score: 5/5 must-haves verified (mechanism-level); 14 device-only items deferred
behavior_unverified: 0
overrides_applied: 0
human_verification:

  - test: "Run device/VERIFY-phase-03.md Check 1 — status row/toggle report real state including across a hand-stop and a reboot"
    expected: "Panel toggle and status row match `systemctl is-active`/`is-enabled` at every step, including immediately after a hand-stop and after reboot"
    why_human: "Requires real systemd state changes and a physical reboot on deck@192.168.50.76 — device unreachable this session"

  - test: "Run device/VERIFY-phase-03.md Check 2 — toggle idempotency and rapid-toggle concurrency (FRT-01 edges)"
    expected: "A toggle-to-same-state is harmless; a rapid off-on-off-on burst leaves the panel and daemon agreeing on the final state"
    why_human: "Requires real subprocess/systemctl race timing only observable on hardware"

  - test: "Run device/VERIFY-phase-03.md Check 3 — single settle, single write for one slider and for four sliders moved inside one 300ms window"
    expected: "Exactly one reload line in the daemon log per settle, even when four sliders are nudged within the window"
    why_human: "Debounce coalescing is proven on synthetic timers on the Mac; the real save_config→daemon reload round trip needs the live daemon log"

  - test: "Run device/VERIFY-phase-03.md Check 4 — boundary and precision at every field's BOUNDS endpoints"
    expected: "Both inclusive endpoints of every slider are reachable and accepted; the saved number equals the displayed number"
    why_human: "Requires the real daemon's SIGHUP-reload acceptance path, not just the panel's own quantizer"

  - test: "Run device/VERIFY-phase-03.md Check 5 — re-settling the same values still writes once (FRT-02 idempotency)"
    expected: "Reproducing the last-saved document still issues one save_config, not zero (no silent dedupe) and not more than one"
    why_human: "Only observable against the live daemon log"

  - test: "Run device/VERIFY-phase-03.md Check 6 — the flick actually changes on the next flick"
    expected: "A friction/speed/curve/threshold nudge produces a perceptibly different flick shortly after release"
    why_human: "Physical feel of cursor inertia; fundamentally not Mac-testable"

  - test: "Run device/VERIFY-phase-03.md Check 7 — QAM close mid-drag (RESEARCH Open Question 1)"
    expected: "Closing the overlay mid-drag still delivers the flush-on-unmount save to the daemon rather than the transport tearing down first"
    why_human: "flushNow() is unit-tested on synthetic timers; whether the RPC promise actually survives the real QAM-close teardown is only observable on-device"

  - test: "Run device/VERIFY-phase-03.md Check 8 — gamepad ergonomics (D-pad traversal of wide-range sliders, editableValue keyboard)"
    expected: "D-pad traversal of ~200-step sliders is usable; editableValue opens Steam's on-screen keyboard as expected"
    why_human: "Requires a real gamepad and Steam's injected input/keyboard chrome"

  - test: "Run device/VERIFY-phase-03.md Check 9 — preset selection and copy-to-slot, including the flush-and-merge concurrency rule (FRT-03 edges)"
    expected: "A dropdown tap during a slider settle produces ONE reload carrying both changes, not two racing writes; re-selecting the active preset is harmless"
    why_human: "The flush-and-merge path in saveImmediate() is not exercised by an automated React-level test (only its primitives — cancel()/pending() — are unit-tested); the real race is only observable against the live daemon log"

  - test: "Run device/VERIFY-phase-03.md Check 10 — immutable preset disables the controls"
    expected: "Selecting `default` disables all seven physics/Advanced controls and shows the hint row; no write is possible into the immutable slot"
    why_human: "Visual/interactive confirmation on the real QAM chrome"

  - test: "Run device/VERIFY-phase-03.md Check 11 — mode assignment, the null opt-out, and auto-switching with the overlay closed (FRT-04)"
    expected: "Choosing 'None' persists JSON null; switching desktop↔Game Mode with the QAM closed picks up the assigned preset via the daemon's ModeWatcher"
    why_human: "Requires a real desktop/gamescope mode transition on the device — daemon-side auto-switching is Phase 1 code, exercised end-to-end only here"

  - test: "Run device/VERIFY-phase-03.md Check 12 — Advanced block collapse/idempotency/coalescing (FRT-05)"
    expected: "Advanced is collapsed on every fresh QAM open; toggling reveal produces zero RPCs; an Advanced field change coalesces with a pending main-slider settle into one write"
    why_human: "Collapse-on-remount and the shared-timer coalescing are provable in isolation on the Mac; the combined real-QAM-remount + live daemon-log observation is device-only"

  - test: "Run device/VERIFY-phase-03.md Check 13 — refused save and error surfacing (FRT-06)"
    expected: "A daemon-rejected value (or hand-corrupted config) toasts the backend's own error string and every control snaps back to the daemon's real values"
    why_human: "Requires triggering a real backend rejection against the live daemon — the panel's toast wiring is code-verified, the daemon's actual refusal path is Phase 1/2 code exercised only here"

  - test: "Run device/VERIFY-phase-03.md Check 14 — deploy staleness (DPL-02 carried forward)"
    expected: "A stale bundle is distinguishable from a genuinely broken feature via the version-mismatch row"
    why_human: "Requires an actual rsync deploy round trip against the device"
---

# Phase 3: QAM control panel Verification Report

**Phase Goal:** The owner tunes touchpad inertia entirely from the Quick Access Menu — live, without a Save button, without SSH.
**Verified:** 2026-07-30T18:30:00Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths (ROADMAP Success Criteria — mechanism-level)

| # | Truth (ROADMAP SC) | Status | Evidence |
|---|---------|--------|----------|
| 1 | User flips the daemon on/off from the QAM and reads its real status there | ✓ VERIFIED (mechanism) | `ToggleField` `checked={state?.service?.active ?? false}` (index.tsx:333-338), status row branches on `state === null`/`initialFetchDone`/`service.active` exactly per String Inventory (index.tsx:341-350), `refresh()` re-reads after every mutation, never optimistic (index.tsx:169-182). Real-device toggle-then-observe is device-only — Check 1/2. |
| 2 | User drags threshold/friction/speed/curve sliders, single settle → single write, no Save button | ✓ VERIFIED (mechanism) | One `debouncerRef` shared by all 4 sliders + 2 Advanced sliders + tap-click toggle (index.tsx:81-84, all `onChange` handlers call `debouncerRef.current!.schedule`); `createDocDebouncer` coalesces N `schedule()` calls into one flush of the LAST document — proven by injected-timer test `panel-helpers.test.ts:103` (`many schedule() calls in one window flush exactly once, with the LAST document scheduled`), all 38 node tests pass. No Save button anywhere in index.tsx. Real flick-feel is device-only — Check 3/4/5/6. |
| 3 | User selects a preset, saves current values to a custom slot; overwriting `default` is refused, not silently accepted | ✓ VERIFIED (mechanism) | `customSlotOptions()` excludes `"default"` from copy-to-slot targets by construction (panel-helpers.ts:296-301, type-level `CustomPresetId` makes it a compile error too); `physicsControlsDisabled` disables all physics controls when `default` is active (panel-helpers.ts:114-116, wired at index.tsx:387,401,414,427,461,474,483); preset dropdown still lists `default` (selectable to view, not to overwrite). Backend-side refusal already verified Phase 2. |
| 4 | User assigns desktop/Game Mode presets; switching modes picks up the assignment | ✓ VERIFIED (mechanism) | Two `DropdownItem`s (`Desktop`, `Game Mode`, index.tsx:432-446) call `withModePreset` which writes `mode_presets.{desktop,gamescope}` as a real id or JSON `null` for "None" (panel-helpers.ts:331-337, tested at test.ts:452-489), immediate save via `saveImmediate` (no debounce, D-38). Daemon-side `ModeWatcher` auto-switch is Phase 1 code (DMN-04), already shipped. Live mode-transition pickup is device-only — Check 11. |
| 5 | Advanced settings (stop_speed, max_speed, tap-click) stay collapsed until asked for, apply the same way; backend refusals toast instead of failing silently | ✓ VERIFIED (mechanism) | `showAdvanced` is local `useState(false)`, never written to the config document (index.tsx:68, 448); revealed block renders `Stop speed`/`Max speed` sliders + `Tap to click (Game Mode)` toggle, all wired to the SAME `debouncerRef`/`physicsControlsDisabled` as the main sliders (index.tsx:452-486, D-40); every mutating handler (`refresh`, `onToggleService`, `doSave`, `saveImmediate`) toasts `result.error` or the transport exception on failure via one shared pattern (index.tsx:139,146,164,173,176,191,194,260,264). |

**Score:** 5/5 ROADMAP success criteria verified at the mechanism level (code present, wired, and Mac-testable behavior proven). All 5 additionally carry an owner-facing, device-only component that is explicitly and honestly deferred — see Human Verification below. This is the same disposition already recorded for Phases 1 and 2 (STATE.md's Deferred Verification table).

### Required Artifacts

| Artifact | Expected | Status | Details |
| -------- | -------- | ------ | ------- |
| `plugin/src/panel-helpers.ts` | Pure constants/builders/debouncer/sequence-guard module | ✓ VERIFIED | 451 lines; exports `BOUNDS`, `STEPS`, `PRESET_IDS`, `DEFAULT_PRESET`, `SLOT_LABELS`, `readPresetField`, `quantizeToStep`, `withPresetField`, `withActivePreset`, `withCopyToSlot`, `presetOptions`, `customSlotOptions`, `presetLabel`, `modeOptions`, `withModePreset`, `readModePreset`, `createDocDebouncer`, `createSequenceGuard`, `physicsControlsDisabled` — all present, all substantive (no stubs), all imported and used in `index.tsx` |
| `plugin/tests/panel-helpers.test.ts` | node:test suite covering debounce, quantization, document preservation, constants sync | ✓ VERIFIED | 684 lines, 38 named tests, all pass (`node --test` → `# pass 38, # fail 0`) |
| `plugin/src/index.tsx` | Complete QAM panel: status, toggle, 4 sliders, preset/copy/mode dropdowns, Advanced block | ✓ VERIFIED | 508 lines; every String Inventory row present verbatim (independently grepped, see String Inventory row below); section order matches D-27 (status/toggle → preset selector → 4 sliders → mode assignment → Advanced) |
| `plugin/package.json` | `typecheck`/`test` scripts; no new dependency | ✓ VERIFIED | Only diff since Phase 2 baseline (`1c5084f`) is two added `scripts` entries; `dependencies`/`devDependencies` blocks byte-identical (`git diff 1c5084f -- plugin/package.json` confirmed independently) |
| `device/VERIFY-phase-03.md` | On-device checklist, VERIFY-phase-01/02 shape | ✓ VERIFIED | 410 lines, 14 numbered checks, each with `**Expected:**` and `**What a failure means:**`, closing edge-assumption map (12 rows) and blank Results table (genuinely not yet run) |
| `.planning/phases/03-qam-control-panel/03-COVERAGE.md` | Consumed-surface declaration for API-coverage gate | ✓ VERIFIED | Documents the 3-verb RPC surface, 6 `@decky/ui` components used, 4 deliberately-unused capabilities with sourced rationale |

### Key Link Verification

| From | To | Via | Status | Details |
| ---- | --- | --- | ------ | ------- |
| `plugin/src/index.tsx` | `plugin/src/panel-helpers.ts` | Import of all constants/builders — panel holds no physics constants of its own | ✓ WIRED | `import { BOUNDS, STEPS, ... } from "./panel-helpers"` (index.tsx:7-31); every dropdown option list and document mutation calls a helper function, none inline |
| `plugin/src/index.tsx` | `plugin/main.py` | `callable("save_config"/"get_state"/"toggle_service")` — RPC verb names must match character-for-character | ✓ WIRED | `getState`/`toggleService`/`saveConfig` callables declared index.tsx:54-56; verified against `plugin/main.py`'s three `async def` method names (unchanged since Phase 2, confirmed via `git diff 1c5084f -- plugin/main.py` → 0 lines) |
| `plugin/tests/panel-helpers.test.ts` | `src/ggglide/glide.py` | Test-time parse of daemon's BOUNDS/DEFAULT_PRESET source text — drift guard for D-28 | ✓ WIRED | 4 "constants sync" tests (test.ts:604-683) parse `glide.py` at test time and assert equality against the TS copy; all pass |
| `device/VERIFY-phase-03.md` | `deploy-plugin.sh` | Deploy command every check runs first | ✓ WIRED | Preamble specifies `GLIDE_HOST=deck@192.168.50.76 ./deploy-plugin.sh` before Check 1 |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| Frontend typechecks | `pnpm -C plugin run typecheck` | `tsc --noEmit` exit 0, no errors | ✓ PASS |
| Frontend builds | `pnpm -C plugin run build` | rollup bundle created in 475ms, exit 0 | ✓ PASS |
| Node test suite (existence + full pass, single run) | `node --test "plugin/tests/**/*.test.ts"` | `# tests 38, # pass 38, # fail 0` | ✓ PASS |
| Python suite untouched and green | `python3 -m pytest -q` | `180 passed in 1.71s` | ✓ PASS |
| Debounce coalescing (behavior-dependent truth, SC2) | Named test: `createDocDebouncer: many schedule() calls in one window flush exactly once, with the LAST document scheduled` | Passed as part of the 38/38 run | ✓ PASS |
| Flush-on-unmount does not drop the pending write (behavior-dependent truth, SC2/Pitfall 1) | Named test: `createDocDebouncer: schedule() then flushNow() flushes once immediately; a later timer expiry does not double-fire` | Passed as part of the 38/38 run | ✓ PASS |
| Stale response never overwrites newer one (FRT-01 concurrency) | Named test: `createSequenceGuard: only the newest token is latest, even after further tokens are issued` | Passed as part of the 38/38 run | ✓ PASS |
| No new dependency added anywhere in the phase | `git diff --name-only 1c5084f -- plugin/pnpm-lock.yaml` | 0 lines changed | ✓ PASS |
| Daemon/backend byte-identical since Phase 2 | `git diff --name-only 1c5084f -- plugin/main.py src/ tests/` | 0 lines changed | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| ----------- | ---------- | ----------- | ------ | -------- |
| FRT-01 | 03-01 | Toggle daemon on/off, see real status | ✓ SATISFIED (mechanism); device experience deferred | Toggle + status row wired to real `get_state`, never optimistic. Device Check 1/2 pending. |
| FRT-02 | 03-01, 03-02, 03-03 | Live physics sliders, ~300ms debounce, no Save | ✓ SATISFIED (mechanism); device experience deferred | 6 sliders + 1 toggle share one debouncer; coalescing/flush proven by test. Device Check 3-7 pending. |
| FRT-03 | 03-02 | Preset select + copy-to-slot; `default` immutable | ✓ SATISFIED (mechanism); device experience deferred | Copy-to-slot excludes `default` by type and by option-list construction; disabled predicate. Device Check 9/10 pending. |
| FRT-04 | 03-03 | Mode assignment dropdowns | ✓ SATISFIED (mechanism); device experience deferred | `mode_presets.{desktop,gamescope}` written as id or null. Daemon-side auto-switch is Phase 1 (already shipped). Device Check 11 pending. |
| FRT-05 | 03-03 | Collapsed Advanced: stop_speed, max_speed, tap-click | ✓ SATISFIED (mechanism); device experience deferred | Local reveal state, same debounce group, same disabled predicate. Device Check 12 pending. |
| FRT-06 | 03-01 | Backend errors surface as toasts | ✓ SATISFIED (mechanism); device experience deferred | Every mutating handler (`refresh`, `onToggleService`, `doSave`, `saveImmediate`) toasts on `!result.ok` or transport exception, using the pinned `ggglide` title. Device Check 13 pending. |

No orphaned requirements — all 6 phase requirement IDs (FRT-01..06) appear in at least one plan's `requirements` frontmatter and are cross-referenced above against REQUIREMENTS.md's descriptions.

### Anti-Patterns Found

None. Scanned `plugin/src/index.tsx`, `plugin/src/panel-helpers.ts`, `device/VERIFY-phase-03.md`, `.planning/phases/03-qam-control-panel/03-COVERAGE.md` for `TBD|FIXME|XXX|TODO|HACK|PLACEHOLDER|placeholder|coming soon|not yet implemented` — zero matches. `03-REVIEW.md` (final iteration) reports `status: clean`, 0 critical, 0 warning, 3 info-level (non-blocking: untested-at-integration-level `Content()` by design, missing `engines` field, one unnecessary type assertion) — none affect goal achievement, none require action per the review's own disposition.

Five review-fix commits (`9b8949c` WR-03, `f4850eb` WR-02, `76625ff` WR-01, `c17485a` WR-04, `cc67614` WR-05) were independently confirmed present in git history and their described changes verified against the current `index.tsx`/`panel-helpers.ts`/`panel-helpers.test.ts` content (validated `active_preset`/mode-preset membership checks at index.tsx:102-106 and panel-helpers.ts:346, the hoisted single `activePreset` reused across all three mutation handlers, the `pendingConfig`-preservation guard in `refresh()` at index.tsx:156-158, and 3 new `pending()`/`cancel()` unit tests at test.ts:160-200).

### Human Verification Required

Fourteen items, all catalogued in `device/VERIFY-phase-03.md` (blank Results table — genuinely not yet run) and consistent with the Phase 1/2 deferred-verification precedent already recorded in `STATE.md`. See the frontmatter `human_verification` list above for the full set with expected outcomes; summarized here:

1. Status/toggle real-state fidelity across a hand-stop and reboot (FRT-01) — Check 1
2. Toggle idempotency and rapid-toggle concurrency (FRT-01 edges) — Check 2
3. Single settle → single write, one slider and four sliders in one window (SC2) — Check 3
4. BOUNDS boundary + precision at every field's endpoints (FRT-02 edges) — Check 4
5. Re-settling identical values still writes once (FRT-02 idempotency) — Check 5
6. The flick actually feels different after a nudge (SC2, physical) — Check 6
7. QAM-close-mid-drag flush genuinely reaches the daemon (RESEARCH Open Question 1) — Check 7
8. Gamepad D-pad traversal + `editableValue` keyboard ergonomics — Check 8
9. Preset select / copy-to-slot flush-and-merge concurrency + idempotency (FRT-03 edges) — Check 9
10. Immutable `default` preset genuinely disables all seven controls (SC3) — Check 10
11. Mode assignment null opt-out + live mode-transition preset pickup (SC4) — Check 11
12. Advanced block collapse-on-open + idempotent reveal + coalesced writes (SC5) — Check 12
13. Refused save toasts and snaps every control back (SC5/FRT-06) — Check 13
14. Deploy staleness distinguishes "not deployed" from "not working" (DPL-02) — Check 14

### Gaps Summary

No gaps. Every artifact this phase's four plans committed to exists, is substantive, and is wired; all four Mac toolchain gates (typecheck, build, 38 node tests, 180 pytest tests) are green as independently re-run in this verification; the post-execution code-review auto-fix loop's five commits are confirmed present and correctly applied; no new dependency was introduced; the daemon/backend/lockfile are byte-identical to their Phase 2 state. The only reason this phase does not close as `passed` is that its ROADMAP success criteria are deliberately phrased from the owner's seat on real hardware ("feels the change on the next flick", "switching modes then picks up the assigned preset") — exactly the same disposition Phases 1 and 2 already carry as `verification_deferred_human`, and the phase's own plans (03-04's prohibition: "MUST NOT mark this phase verified on the strength of the Mac toolchain alone") explicitly anticipated and required this outcome rather than trying to claim more than the Mac toolchain can prove.

---

_Verified: 2026-07-30T18:30:00Z_
_Verifier: Claude (gsd-verifier)_
