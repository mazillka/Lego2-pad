# Retrospective — FrickPad

## Milestone: v1.0 — MVP

**Shipped:** 2026-07-31
**Phases:** 4 | **Plans:** 18

### What Was Built
Touchpad-inertia system for Legion Go 2 on SteamOS: stdlib-Python daemon (SIGHUP hot-reload, curve physics, presets with per-mode auto-switch, v1→v2 migration), root-flagged Decky plugin (6 RPC verbs, live debounced QAM panel), and full distribution (sideload ZIP, one-press daemon install/uninstall, InputPlumber repair flow, tag-push release CI, INSTALL.md).

### What Worked
- Tracer-first plans: every phase led with one end-to-end slice verified before expansion.
- Daemon-first architecture (thin plugin remote) proved itself literally — daemon survived plugin removal on device.
- Device-checklist discipline: deferring device-only facts to VERIFY-phase-N.md kept Mac-side automation honest; the phase-4 UAT session then closed 12/13 checks in one sitting.
- Review→fix auto-loop caught 6 warnings (incl. a root-child process leak and a lying repair toast) before verification.

### What Was Inefficient
- CI release pipeline failed on first tag (generated version.ts missing before typecheck) — the one thing Mac-side verification structurally couldn't catch; cost one re-tag.
- UAT Check 3 was written in an unexecutable order (sentinel dir hides the Install button) — checklist authored against assumed rather than actual `installed` semantics.
- Worktree parallelism degraded to sequential (origin/HEAD unresolved) — waves serialized; acceptable at this repo size.

### Patterns Established
- `config.json` + SIGHUP as the only daemon↔plugin contract; constants mirrored across trees with drift-guard tests.
- rc contracts as 3-value signals (0/1/2 with "ambiguous") for patch/detect scripts; callers fail toward showing the repair UI.
- Payload lives at the same relative path (`defaults/daemon/`) in dev rsync and release ZIP — one backend constant serves both channels.

### Key Lessons
- Filesystem-presence `installed` semantics leak into UX flows — checklists must be written against the real gate, not intent.
- A release pipeline is unverified until a real tag runs it; budget for one broken first tag.
- Decky's own UI (remove plugin / install from ZIP) is a legitimate no-sudo escape hatch when SSH sudo isn't available.

### Cost Observations
- Model mix: opus (planning), sonnet (research/execution/review/verify), haiku (plan-check, integration-check)
- Sessions: 1 autonomous run for phase 4 + lifecycle (phases 1-3 shipped the previous day)
- Notable: on-device UAT interleaved with the autonomous run — human-in-the-loop validation without leaving the workflow.

## Cross-Milestone Trends

| Milestone | Phases | Plans | Duration | Notable |
|-----------|--------|-------|----------|---------|
| v1.0 MVP | 4 | 18 | 2 days | Idea→shipped release, device-verified |
