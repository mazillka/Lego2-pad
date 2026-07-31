---
phase: 04-distribution
plan: 05
subsystem: docs
tags: [install-guide, device-verification, documentation]

# Dependency graph
requires:
  - phase: 04-distribution
    provides: "04-01 install/uninstall verbs and button labels; 04-02 Fix touchpad banner and icon; 04-03 package-release.sh and frickpad.zip/.sha256 filenames; 04-04 touchpad_preference heuristic and Custom 1 label fix"
provides:
  - "INSTALL.md: end-user install guide from GitHub Releases to a gliding cursor, no SSH/build tools/password"
  - "device/VERIFY-phase-04.md: thirteen-check on-device verification checklist, fourth in the VERIFY-phase-NN.md series"
  - "setup.md: one-line pointer to INSTALL.md for Russian-language operator readers"
affects: []

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Documentation-only plan: every quoted button label and filename verified by grep against the source that defines it (plugin/src/index.tsx, package-release.sh) rather than trusted from the plan's prose"

key-files:
  created:
    - INSTALL.md
    - device/VERIFY-phase-04.md
  modified:
    - setup.md

key-decisions:
  - "device_filter has no panel control (no device picker was built this milestone) -- INSTALL.md documents it as a manual config.json edit plus a service toggle/reload, not a panel workflow"
  - "device/VERIFY-phase-04.md's preamble explicitly distinguishes the real sideload's capitalized ~/homebrew/plugins/FrickPad/ directory from deploy-plugin.sh's lowercase ~/homebrew/plugins/frickpad/ dev-deploy directory, since only Check 1 exercises the former"
  - "Check 13's checksum-verification sub-step is called out as a possible on-device documentation gap rather than folded silently into the check's pass/fail bar, since verifying a SHA-256 with zero terminal access on the device itself may not be achievable at all"

patterns-established:
  - "Both tasks executed as type=auto with no checkpoint: task 1's automated <verify> (grep-based structural checks against INSTALL.md and setup.md) and task 2's automated <verify> (check-count and failure-diagnosis-count parity) both passed without a human-facing artifact to inspect mid-plan -- the actual human verification pass is device/VERIFY-phase-04.md itself, deferred to end-of-phase per human_verify_mode: end-of-phase"

requirements-completed: []

coverage:
  - id: D1
    description: "INSTALL.md takes a stranger from the Releases page to a gliding cursor with no SSH, no build tools and no password, and states the D-54 hardware position exactly (both halves: verified on Legion Go 2, other hardware unsupported-but-welcome via device_filter)"
    verification:
      - kind: other
        ref: "grep checks: device_filter, sha256/shasum, 'Fix touchpad', 'Install daemon', 'Uninstall daemon', 'Legion Go 2', 'ggglide'/'IOrot' all present in INSTALL.md; every quoted button label (Install daemon, Uninstall daemon, Fix touchpad, Inertia) confirmed present in plugin/src/index.tsx"
        status: pass
    human_judgment: true
    rationale: "Whether a stranger who has never seen this repo can actually follow INSTALL.md end-to-end on the real device -- including whether Decky's ZIP-install UI surfaces a checksum field at all -- is Check 1 and Check 13 of device/VERIFY-phase-04.md, deferred to the end-of-phase human verification pass per this plan's own <verification> section."
  - id: D2
    description: "device/VERIFY-phase-04.md enumerates every Phase 4 claim the Mac toolchain structurally cannot reach, each with a concrete command, an expected result, and what a failure would mean"
    verification:
      - kind: other
        ref: "13 '## Check' headings (>=10 required), 13 matching 'What a failure means' passages (equal counts), deploy-plugin.sh + DEPLOYED + sha256/shasum all referenced in the preamble"
        status: pass
    human_judgment: true
    rationale: "The checklist's own content is structurally verified (grep counts); whether each check's command and expected result are actually correct against the real Legion Go 2 is proven only by executing the checklist itself -- the phase's deferred end-of-phase verification pass, not something this plan's own automated <verify> can confirm."

duration: 12min
completed: 2026-07-30
status: complete
---

# Phase 4 Plan 5: Distribution docs and device verification checklist Summary

**INSTALL.md (English end-user install guide, download-to-gliding-cursor with no SSH/build tools/password) and device/VERIFY-phase-04.md (thirteen-check on-device verification checklist, fourth in the series), plus a one-line setup.md pointer.**

## Performance

- **Duration:** ~12 min
- **Started:** 2026-07-30T21:38Z (approx, per STATE.md session start)
- **Completed:** 2026-07-30T21:50Z
- **Tasks:** 2 (both `type="auto"`)
- **Files modified:** 3 (2 created, 1 modified)

## Accomplishments

- `INSTALL.md` written at the repository root covering: what it is (with IOrot/`ggglide`
  credit), the D-54 hardware position stated exactly (verified on Legion Go 2; other
  raw-multitouch-touchpad hardware unsupported-but-welcome via `device_filter`),
  requirements (Decky Developer Mode, nothing else), a numbered install sequence with a
  runnable `shasum -a 256 -c` checksum-verification command, the five on-device effects
  of Install daemon with the KDE next-login caveat explained, a brief tuning overview,
  the SteamOS-update recovery story (Fix touchpad banner + manual fallback), the
  `device_filter` mechanism for other hardware, the sharp uninstall-plugin-vs-uninstall-
  daemon distinction, the no-auto-update update path, and a troubleshooting section.
- `device/VERIFY-phase-04.md` written following `device/VERIFY-phase-03.md`'s exact
  Expected/What-a-failure-means structure: 13 numbered checks covering the real ZIP
  sideload (Decky's actual "Install from ZIP/URL"), the pre-install view, sentinel-config
  preservation across install, the one-press install's five effects with an explicit
  no-password confirmation step, fresh-default physics with a no-migration-line check,
  device selection with an empty `device_filter`, blocked-touchpad detection and one-tap
  repair (restoring the InputPlumber `.orig` backup to deliberately re-break it first),
  the live D-59 preset-label correction with two alternative fix commands, the full-wipe
  uninstall, the plugin-removal-is-harmless check protecting the project's central
  architectural promise, version reporting (dev scheme vs. clean-semver release
  override), the KDE flat profile taking effect at next login, and a cold end-to-end run
  using only the device.
- `setup.md` gained a single cross-reference line pointing Russian-language operator
  readers to `INSTALL.md`; nothing else in it was touched.

## Task Commits

Each task was committed atomically:

1. **Task 1: INSTALL.md — the end-user install guide** - `a977555` (feat)
2. **Task 2: device/VERIFY-phase-04.md — the on-device checklist** - `5e55353` (docs)

**Plan metadata:** committed separately after this SUMMARY (docs: complete plan).

## Files Created/Modified

- `INSTALL.md` - new repository-root end-user install guide (English)
- `device/VERIFY-phase-04.md` - new on-device verification checklist, 13 checks
- `setup.md` - one-line pointer to `INSTALL.md` added near the top; nothing else changed
  (`git diff --stat setup.md` shows `2 insertions(+)`)

## Decisions Made

- `device_filter` has no dedicated panel control in this milestone (a device picker was
  explicitly declined per 04-CONTEXT.md's Deferred Ideas) — `INSTALL.md` documents it
  honestly as a manual `config.json` edit plus a service toggle/reload, not a panel
  workflow, rather than implying a UI affordance that doesn't exist.
- `device/VERIFY-phase-04.md`'s preamble calls out, before check 1, that the real
  sideload path creates `~/homebrew/plugins/FrickPad/` (capitalized, from the release
  ZIP's internal folder name) while `deploy-plugin.sh`'s dev rsync path always targets
  the lowercase `~/homebrew/plugins/frickpad/` — every check after check 1 assumes the
  dev-deploy path and lowercase directory, since re-sideloading the ZIP for every check
  would be far slower than the existing rsync loop.
- Check 13's on-device checksum-verification sub-step is flagged as a possible
  documentation gap (rather than folded silently into a pass/fail bar) since verifying a
  SHA-256 with genuinely zero terminal access on the device itself may not be achievable
  at all — recording this distinctly from a real defect in the install mechanism matters
  for whoever triages the results.

## Deviations from Plan

None - plan executed exactly as written. One self-correction during Task 2's own
acceptance-criteria verification is documented below.

### Auto-fixed Issues

**1. [Rule 1 - Bug] `device/VERIFY-phase-04.md`'s closing section accidentally
duplicated the literal phrase "What a failure means", breaking the plan's own
equal-count acceptance check**

- **Found during:** Task 2 acceptance-criteria verification (`grep -c '^## Check'` vs
  `grep -c 'What a failure means'` — 13 vs 14, not equal)
- **Issue:** The closing "What to record where" section referenced each check's "What a
  failure means" paragraph by name, which is exactly the literal string the acceptance
  criterion counts — an incidental 14th occurrence with no corresponding check heading.
- **Fix:** Reworded the closing section to say "that check's own failure-diagnosis
  paragraph above" instead of repeating the literal heading phrase.
- **Files modified:** device/VERIFY-phase-04.md
- **Verification:** re-ran the grep counts — 13 `## Check` headings, 13 `What a failure
  means` occurrences, equal.
- **Committed in:** 5e55353 (Task 2 commit — caught before the commit, not a follow-up
  fix)

---

**Total deviations:** 1 auto-fixed (Rule 1, caught and corrected before committing —
never landed in a broken state).
**Impact on plan:** None beyond the wording correction itself; no scope or behavior
change.

## Issues Encountered

None beyond the one auto-fixed item above.

## User Setup Required

None - no external service configuration required. This plan is documentation only.

## Next Phase Readiness

- Both distribution documents required for Phase 4's goal ("a stranger can install
  FrickPad") now exist and pass their structural checks.
- `device/VERIFY-phase-04.md` is ready to execute end-to-end on the real Legion Go 2
  (`deck@192.168.50.76`) as this phase's deferred human verification pass — its results
  belong in `STATE.md`'s Deferred Verification / Blockers table alongside the still-open
  Phase 1–3 checklists, per `human_verify_mode: end-of-phase`.
- This is the last plan in Phase 4 (04-05 of 5) — all five plans in the phase are now
  complete.
- No blockers identified for subsequent phases or the milestone close.

---
*Phase: 04-distribution*
*Completed: 2026-07-30*

## Self-Check: PASSED

All claimed files found on disk (INSTALL.md, device/VERIFY-phase-04.md). All claimed
commit hashes found in git history (a977555, 5e55353).
