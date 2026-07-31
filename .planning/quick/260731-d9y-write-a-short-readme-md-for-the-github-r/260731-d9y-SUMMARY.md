---
phase: quick-260731-d9y
plan: 01
subsystem: docs
tags: [readme, distribution, onboarding]
dependency-graph:
  requires: []
  provides: ["README.md"]
  affects: ["repo landing page"]
tech-stack:
  added: []
  patterns: ["control-label ground-truth verification against plugin/src/index.tsx before publishing docs"]
key-files:
  created:
    - README.md
  modified: []
decisions:
  - "README bold formatting reserved for exact panel control labels plus the four Decky-owned UI terms (Decky Loader, Developer Mode, Install from ZIP/URL, Releases); all other emphasis uses plain text"
  - "INSTALL.md remains the single source of the checksum-verification command and SSH fallback; README links to it rather than duplicating"
metrics:
  duration: 6min
  completed: 2026-07-31
status: complete
---

# Quick Task 260731-d9y: Write a short README.md for the GitHub repo Summary

Added `/Users/inkie/Desktop/LEGO2/README.md`, the repo's GitHub landing page: what FrickPad
is, why it beats the stock SteamOS touchpad, what v1.0 ships, and how to install / tune /
repair / update / uninstall it, with INSTALL.md linked for the detailed walkthrough.

## What Was Built

- `README.md` (121 lines) at the repo root with ten sections: title/tagline, "Why not just
  use the stock touchpad?", "What's in v1.0", "Install" (4 numbered steps), "Tuning" (two
  control-and-meaning tables), "After a SteamOS update", "Updating", "Uninstall" (both
  semantics), "Other hardware", and "Credit".
- Every FrickPad control name printed in the README (`Inertia`, `Preset`,
  `Flick threshold`, `Friction`, `Speed`, `Curve`, `Copy current values to…`, `Desktop`,
  `Game Mode`, `Show advanced`, `Stop speed`, `Max speed`,
  `Tap to click (Game Mode)`, `Install daemon`, `Uninstall daemon`, `Fix touchpad`,
  `Touchpad blocked by InputPlumber`) matches `plugin/src/index.tsx` verbatim.
- Links to the releases/latest URL, INSTALL.md, and the IOrot/ggglide credit are all
  present.

## Tasks Completed

1. **Task 1: Write README.md — the repo landing page** — commit `eaa9723`. Wrote the
   full README against the plan's `<verified_ui_inventory>` and the ten-section outline in
   one pass.
2. **Task 2: Gate the README against the real UI source and fix any drift** — no separate
   commit; the reverse-audit gate (every `**bold**` term in README.md outside the
   Decky-owned allowlist must resolve verbatim in `plugin/src/index.tsx` or
   `plugin/src/panel-helpers.ts`) passed clean on the first run, so no edits were needed.
   The eye-read pass (opening paragraph before jargon, followable install path, no
   INSTALL.md duplication) confirmed the draft needed no trimming.

## Verification

- Task 1 automated gate: `RC=0` — all seventeen verified control labels present, plus the
  releases/latest URL, IOrot/ggglide URL, `INSTALL.md`, `device_filter`, `config.json`; 121
  lines (within the 90-220 range).
- Task 2 reverse gate: `RC=0` — no bold term outside the four-item Decky allowlist is
  absent from `plugin/src/index.tsx` / `plugin/src/panel-helpers.ts`.
- `git status --short` shows `README.md` as the only file this plan touched (unrelated
  pre-existing working-tree changes from a prior session were left untouched, out of
  scope).

## Deviations from Plan

None - plan executed exactly as written. Both automated gates passed on the first run with
no drift-fix edits required.

## Self-Check: PASSED

- FOUND: `/Users/inkie/Desktop/LEGO2/README.md`
- FOUND: commit `eaa9723`
