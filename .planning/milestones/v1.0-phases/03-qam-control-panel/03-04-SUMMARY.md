---
phase: 03-qam-control-panel
plan: 04
subsystem: ui
tags: [decky, react, typescript, verification, coverage, checklist]

# Dependency graph
requires:
  - phase: 03-qam-control-panel (plan 01)
    provides: "Tracer status/toggle/Friction slider through the shared debounce; String Inventory strings for the status row and error toasts"
  - phase: 03-qam-control-panel (plan 02)
    provides: "All four physics sliders, preset selector, copy-to-slot, immutable-preset disabling"
  - phase: 03-qam-control-panel (plan 03)
    provides: "Mode assignment dropdowns with the null opt-out, and the collapsed Advanced block"
provides:
  - "device/VERIFY-phase-03.md: 14-check on-device verification checklist covering FRT-01..06, all five ROADMAP Phase 3 success criteria, both RESEARCH Open Questions, and all twelve unresolved edge assumptions carried from plans 03-01 through 03-03"
  - ".planning/phases/03-qam-control-panel/03-COVERAGE.md: consumed-surface declaration for the plugin's own three-verb RPC and the used/unused @decky/ui capabilities, closing the API-coverage gate"
  - "A fresh conformance sweep confirming all 30 String Inventory literals, all four toolchain gates green, and zero drift in plugin/main.py, src/, tests/, and plugin/pnpm-lock.yaml across the whole phase"
affects: []

# Tech tracking
tech-stack:
  added: []
  patterns: []

key-files:
  created:
    - device/VERIFY-phase-03.md
    - .planning/phases/03-qam-control-panel/03-COVERAGE.md
  modified: []

key-decisions:
  - "The String Inventory's 'None' mode-dropdown option label is defined in plugin/src/panel-helpers.ts's modeOptions() rather than textually present in plugin/src/index.tsx -- the sweep was run against both files rather than index.tsx alone, since the literal is genuinely rendered in the finished panel via an imported builder, not missing or incorrect."
  - "Used git ref 1c5084f (the last Phase 2 commit) rather than a literal HEAD~4 for the phase-wide drift checks, since the phase accumulated more than 4 commits (16) -- the plan's own acceptance criteria explicitly allows adjusting the ref and recording which one was used."

patterns-established: []

requirements-completed: [FRT-01, FRT-02, FRT-03, FRT-04, FRT-05, FRT-06]

coverage:
  - id: D1
    description: "device/VERIFY-phase-03.md exists in the VERIFY-phase-01/02 shape: preamble naming the device and deploy command, log-following instruction, then 14 numbered checks each with an Expected line and a What-a-failure-means line, closing with an edge-assumption map"
    verification:
      - kind: other
        ref: "test -f device/VERIFY-phase-03.md && grep -c '^## Check ' == 14 && grep -c '^**Expected:**' == 14 && grep -c 'What a failure means' == 14 (all confirmed, see acceptance criteria run)"
        status: pass
    human_judgment: false
  - id: D2
    description: "All six FRT ids, all five ROADMAP success criteria, both RESEARCH Open Questions, and all twelve unresolved edge assumptions from plans 03-01/02/03 have a named check in the checklist, mapped explicitly in a closing table"
    verification:
      - kind: other
        ref: "grep -Fq FRT-01..FRT-06 all present; grep -Fq 'Open Question' present; closing 'Edge assumptions settled by each check' table maps all 12 rows to specific check numbers"
        status: pass
    human_judgment: false
  - id: D3
    description: "Every String Inventory literal (30 entries) appears verbatim across the finished panel's source"
    verification:
      - kind: other
        ref: "fixed-string grep -F for all 30 literals against plugin/src/index.tsx + plugin/src/panel-helpers.ts -- all 30 matched, zero source changes needed"
        status: pass
    human_judgment: false
  - id: D4
    description: "All four Mac toolchain gates are green: tsc --noEmit, node --test, pnpm run build, python3 -m pytest"
    verification:
      - kind: other
        ref: "tsc --noEmit --project plugin/tsconfig.json exit 0; node --test 'plugin/tests/**/*.test.ts' -> 34/34 pass, # fail 0; pnpm -C plugin run build exit 0; python3 -m pytest tests/ -q -> 180 passed"
        status: pass
    human_judgment: false
  - id: D5
    description: "The daemon and backend are provably untouched across the whole phase, and no dependency was added anywhere -- plugin/main.py, src/, tests/, and plugin/pnpm-lock.yaml are byte-identical to their Phase 2 state, and plugin/package.json's dependency/devDependency blocks are unchanged"
    verification:
      - kind: other
        ref: "git diff --name-only 1c5084f -- plugin/main.py src/ tests/ | wc -l -> 0; git diff --name-only 1c5084f -- plugin/pnpm-lock.yaml | wc -l -> 0; git diff 1c5084f -- plugin/package.json shows only two added `scripts` entries, no dependency change"
        status: pass
    human_judgment: false
  - id: D6
    description: ".planning/phases/03-qam-control-panel/03-COVERAGE.md records the consumed three-verb RPC surface, the used @decky/ui components, and the deliberate opt-outs (push events, router hook, useQuickAccessVisible, destructive button variant) with their sources"
    verification:
      - kind: other
        ref: "test -f 03-COVERAGE.md; grep -Fq get_state/toggle_service/save_config all present; grep -Eq 'routerHook|router hook' present"
        status: pass
    human_judgment: false
  - id: D7
    description: "The phase's owner-facing claims (flick feels different, mode switch picks up assigned preset with overlay closed, refused save toasts and snaps back, gamepad traversal ergonomics) remain unproven until device/VERIFY-phase-03.md is actually run -- recorded honestly, not merged into a single green"
    verification: []
    human_judgment: true
    rationale: "This is the plan's own prohibition: MUST NOT mark this phase verified on the strength of the Mac toolchain alone. The device deck@192.168.50.76 was unreachable this session; running the checklist and recording pass/fail per check requires the owner's hands on the real Legion Go 2. Deferred to STATE.md's Deferred Verification table, matching the Phase 1/2 precedent already recorded there."

duration: 8min
completed: 2026-07-30
status: complete
---

# Phase 03 Plan 04: On-Device Checklist and Conformance Sweep Summary

**A 14-check `device/VERIFY-phase-03.md` covering every FRT criterion, both RESEARCH Open Questions, and all twelve unresolved edge assumptions, plus a fresh sweep confirming all 30 String Inventory literals, all four toolchain gates green, and zero drift in the daemon/backend/lockfile across the whole phase.**

## Performance

- **Duration:** 8 min (approx.)
- **Started:** 2026-07-30T15:50:00Z (approx.)
- **Completed:** 2026-07-30T15:55:47Z
- **Tasks:** 2
- **Files modified:** 2 (both created)

## Accomplishments
- `device/VERIFY-phase-03.md`: 410-line, 14-check on-device checklist mirroring VERIFY-phase-01/02's exact preamble/check shape (device address, deploy-first command, journalctl-follow instruction, then numbered checks with Expected/What-a-failure-means pairs). Covers status/toggle idempotency and rapid-toggle concurrency (FRT-01), single-settle/boundary/precision/idempotency (FRT-02), the QAM-close-mid-drag Open Question and gamepad ergonomics observation, preset selection/copy-to-slot/immutable-preset (FRT-03), mode assignment with the real JSON-null opt-out (FRT-04), the Advanced block's collapse/idempotency/coalescing (FRT-05), refused-save toast surfacing (FRT-06), and deploy staleness (DPL-02). Closes with an explicit table mapping all twelve carried edge assumptions to the check that settles each one.
- `.planning/phases/03-qam-control-panel/03-COVERAGE.md`: records the plugin's own three-verb RPC surface (all three consumed, none modified), the six `@decky/ui` components actually used, and four deliberately-unused capabilities (push events/`decky.emit`, `routerHook`/`Navigation`, `useQuickAccessVisible`, the destructive `ButtonItem` variant) each with its source decision. Closes the API-coverage gate's `detected: false` verdict with a reasoned declaration.
- Ran a fresh conformance sweep rather than trusting per-plan spot checks: all 30 String Inventory literals confirmed verbatim (one clarification recorded — `None` lives in `panel-helpers.ts`'s `modeOptions()`, not `index.tsx` itself, but is genuinely rendered); `tsc --noEmit` exit 0; `node --test` 34/34 pass; `pnpm run build` exit 0; `python3 -m pytest tests/ -q` 180 passed; confirmed zero diff in `plugin/main.py`/`src/`/`tests/`/`plugin/pnpm-lock.yaml` since the last Phase 2 commit (`1c5084f`), and confirmed `plugin/package.json`'s dependency/devDependency blocks are unchanged (only two `scripts` entries were added across the whole phase).

## Task Commits

Each task was committed atomically:

1. **Task 1: Write device/VERIFY-phase-03.md** - `c2d6e4e` (docs)
2. **Task 2: Phase conformance sweep and coverage declaration** - `6e27386` (docs)

## Files Created/Modified
- `device/VERIFY-phase-03.md` - 14-check on-device verification checklist for everything this phase's Mac toolchain cannot reach.
- `.planning/phases/03-qam-control-panel/03-COVERAGE.md` - Consumed-surface declaration and recorded deliberate opt-outs.

## Decisions Made
- Ran the String Inventory sweep against both `plugin/src/index.tsx` and `plugin/src/panel-helpers.ts` rather than `index.tsx` alone, since the `None` mode-dropdown label is genuinely rendered but sourced from the shared builder module — not a defect, just a broader-than-literal sweep target.
- Used git ref `1c5084f` (last Phase 2 commit) instead of a literal `HEAD~4` for the phase-wide drift checks, since Phase 3 accumulated 16 commits, not 4 — the plan's own acceptance criteria explicitly permits adjusting the ref and recording which one was used.

## Deviations from Plan

None - plan executed exactly as written. The one clarification above (String Inventory sweep target) is not a deviation from the plan's intent — every literal the plan asked to confirm was confirmed present and correct in the shipped panel; no source string needed correction, and no acceptance criterion was relaxed.

## Issues Encountered
None.

## User Setup Required

None - no external service configuration required. `device/VERIFY-phase-03.md` itself requires the owner's hands on the real Legion Go 2 to execute, but that is the checklist's entire purpose, not a setup gap in this plan.

## Known Stubs

None - both artifacts are complete, real documents; no placeholder content, no TODO markers, no deferred writing.

## Next Phase Readiness
- Phase 03 (QAM control panel) is now feature-complete against FRT-01 through FRT-06 and closed on the Mac side: all four toolchain gates green, zero drift in the daemon/backend/lockfile, all String Inventory copy verbatim, and the consumed-surface declaration on record.
- **The phase's owner-facing claims remain unproven until `device/VERIFY-phase-03.md` is run** on the real device (`deck@192.168.50.76`, unreachable this session) — per the plan's own prohibition, this SUMMARY does not mark the phase verified on the Mac toolchain alone. This is the third such deferred checklist (Phases 1 and 2 remain open in STATE.md's Deferred Verification table); Phase 3 joins them there.
- No further frontend feature work is expected for this milestone's Phase 3 — remaining work is entirely on-device execution of the checklist just written.

---
*Phase: 03-qam-control-panel*
*Completed: 2026-07-30*

## Self-Check: PASSED

All created files (device/VERIFY-phase-03.md, .planning/phases/03-qam-control-panel/03-COVERAGE.md) and both task commits (c2d6e4e, 6e27386) verified present on disk / in git history.
