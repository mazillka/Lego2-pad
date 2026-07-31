---
phase: 04-distribution
plan: 03
subsystem: infra
tags: [release, ci, github-actions, zip, decky, versioning, rsync]

# Dependency graph
requires:
  - phase: 04-distribution
    provides: "build-payload.sh (04-01) regenerating plugin/defaults/daemon/ from the daemon source tree and device/patch-inputplumber.py; deploy-plugin.sh's curated RSYNC_ARGS array convention; .gitignore listing release/"
provides:
  - "package-release.sh: one-command build of release/frickpad.zip (+ .sha256), staged into a FrickPad/ folder so plugin.json sits at zip-path depth 1, self-verifying the archive layout before exiting"
  - "plugin/plugin.json name changed frickpad -> FrickPad (D-58), no device-side path/log migration required"
  - "deploy-plugin.sh now runs build-payload.sh and syncs plugin/defaults, so the rsync dev deploy carries the daemon payload too"
  - "stamp-version.mjs FRICKPAD_RELEASE_VERSION override for clean X.Y.Z release builds, strictly pattern-gated, dev SHA scheme unchanged otherwise"
  - ".github/workflows/release.yml: tag-push build+publish pipeline running pytest + typecheck before packaging, contents:write scoped to the publish job only"
affects: [04-05-docs-and-device-verify]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Release staging mirrors deploy-plugin.sh's curated file list (never zip the plugin/ tree verbatim) — package-release.sh stages the same five files plus plugin/defaults into a folder literally named FrickPad, then zips that folder from its parent"
    - "Self-verifying build script: package-release.sh asserts the produced archive's structural invariants (single plugin.json at depth 1, required payload members present) and exits non-zero rather than reporting a malformed archive as success"
    - "Release-version override gated by a strict anchored regex, falling through unchanged to the existing dev versioning scheme on any non-match — the same env-override-with-hardcoded-default shape used elsewhere in this codebase"
    - "GitHub Actions least-privilege split: workflow-level permissions: contents: read, with contents: write granted only on the job (publish) that actually needs it"

key-files:
  created:
    - package-release.sh
    - .github/workflows/release.yml
  modified:
    - plugin/plugin.json
    - deploy-plugin.sh
    - plugin/scripts/stamp-version.mjs

key-decisions:
  - "package-release.sh stages into a repo-root .release-stage/FrickPad/ directory (removed and recreated each run, cleaned via an EXIT trap) rather than a system tmp dir, and zips the archive with an absolute output path resolved before cd'ing into the staging root -- keeps the zip's internal folder name and the shell's cwd handling independent"
  - "frickpad.zip.sha256 is generated from the repo root with the archive's path relative to the repo root (e.g. release/frickpad.zip), not from inside the output directory -- this is what makes `shasum -a 256 -c release/frickpad.zip.sha256` verify correctly when run from the repo root, matching how the plan's own acceptance check invokes it"
  - "deploy-plugin.sh's build-payload.sh call was inserted immediately after pnpm run build (before the RSYNC_ARGS/MKDIR_ARGS/RESTART_ARGS array construction), and plugin/defaults was added as a sixth entry in the existing RSYNC_ARGS array rather than a second rsync invocation, per WR-06's single-array-reuse discipline"
  - ".github/workflows/release.yml adds an actions/setup-python@v5 step (not explicitly named in the plan's action list) to pin the Python version pytest runs under, in addition to the six actions the plan's acceptance criteria require pinned by tag"

requirements-completed: []

coverage:
  - id: D1
    description: "One command on the Mac (package-release.sh) produces a checksummed frickpad.zip whose internal layout — single top-level FrickPad/ folder, plugin.json at zip-path depth 1, daemon payload at FrickPad/defaults/daemon — matches what Decky's loader requires of a sideloaded archive"
    verification:
      - kind: other
        ref: "./package-release.sh && unzip -Z1 release/frickpad.zip structural assertions (single plugin.json at depth 1, FrickPad/dist/index.js, FrickPad/main.py, FrickPad/version.txt, FrickPad/defaults/daemon/frickpad.service, FrickPad/defaults/daemon/config.default.json, FrickPad/defaults/daemon/frickpad/glide.py all present, 0 .pyc entries)"
        status: pass
      - kind: other
        ref: "shasum -a 256 -c release/frickpad.zip.sha256"
        status: pass
      - kind: other
        ref: "deliberately-broken run (checked-in payload member removed) makes package-release.sh exit non-zero"
        status: pass
    human_judgment: false
  - id: D2
    description: "The Decky plugin list shows the name FrickPad with exact capitalisation, and deploy-plugin.sh still deploys a working plugin including the daemon payload with its staleness verdict unaffected"
    verification:
      - kind: other
        ref: "python3 -c checks against plugin/plugin.json: name == 'FrickPad', flags == ['root'], api_version == 1"
        status: pass
      - kind: other
        ref: "./deploy-plugin.sh --dry-run | grep -q 'plugin/defaults' (mkdir line still contains homebrew/plugins/frickpad)"
        status: pass
    human_judgment: true
    rationale: "Whether the Decky Loader UI actually renders the plugin list entry as 'FrickPad' after a real 'Install from ZIP/URL' is a device-only fact, deferred to device/VERIFY-phase-04.md per this plan's own <verification> section — not observable from the Mac."
  - id: D3
    description: "Pushing a vX.Y.Z tag builds the ZIP in CI and attaches it to the matching GitHub Release with no manual upload; a tagged build reports exactly X.Y.Z everywhere while an untagged dev build keeps the 0.1.0+sha scheme"
    verification:
      - kind: other
        ref: "FRICKPAD_RELEASE_VERSION=1.2.3 node scripts/stamp-version.mjs -> version.txt/src/version.ts exactly '1.2.3'; malformed value falls back to SHA scheme; unset value falls back to SHA scheme"
        status: pass
      - kind: other
        ref: "python3 -c yaml.safe_load('.github/workflows/release.yml') parses; contents:write only in publish job's own permissions block; all six required actions pinned by major-version tag; version: 9 present; pytest + typecheck precede the single package-release.sh invocation"
        status: pass
    human_judgment: true
    rationale: "A real tag push through GitHub Actions (network-dependent, requires the repo's Actions to be enabled per this plan's user_setup) was not executed as part of this local run — the workflow's structural correctness was verified by YAML parsing and content assertions, not a live CI execution."

duration: 22min
completed: 2026-07-30
status: complete
---

# Phase 4 Plan 3: Release Packaging Summary

**One-command sideload ZIP (`package-release.sh`), FrickPad display name, and a tag-push GitHub Actions release pipeline with clean-semver stamping**

## Performance

- **Duration:** 22 min
- **Started:** 2026-07-30T21:36:00Z
- **Completed:** 2026-07-30T21:37:00Z
- **Tasks:** 2 completed
- **Files modified:** 5 (2 created, 3 modified)

## Accomplishments

- `package-release.sh` builds the plugin frontend, regenerates the vendored daemon payload via `build-payload.sh`, stages everything into a `FrickPad/` folder, zips it, writes a `.sha256` checksum next to it, and self-verifies the archive's structural invariants before exiting non-zero on any mismatch.
- `plugin/plugin.json`'s `name` field changed to `FrickPad` — confirmed (via RESEARCH.md's source-verified finding) to need no device-side directory or log migration.
- `deploy-plugin.sh` now regenerates and syncs the daemon payload too, so the existing dev rsync deploy path carries everything the release ZIP does.
- `stamp-version.mjs` accepts a `FRICKPAD_RELEASE_VERSION` override, strictly gated to `X.Y.Z`, leaving the dev `0.1.0+sha[-dirty.timestamp]` scheme untouched for every other case.
- `.github/workflows/release.yml` runs the pytest suite and the plugin typecheck before packaging on every `vX.Y.Z` tag push, then publishes the archive and checksum to a GitHub Release with `contents: write` scoped to the publish job alone.

## Task Commits

1. **Task 1: package-release.sh — the sideload-shaped ZIP, and the FrickPad display name** - `958b5dd` (feat)
2. **Task 2: Clean-semver release builds and the tag-push GitHub Actions pipeline** - `d3c0700` (feat)

_No TDD tasks in this plan — both were `type="auto"`._

## Files Created/Modified

- `package-release.sh` - new repo-root script; builds, stages into `FrickPad/`, zips, checksums, self-verifies
- `.github/workflows/release.yml` - new two-job (`build`, `publish`) tag-triggered release workflow
- `plugin/plugin.json` - `name`: `frickpad` -> `FrickPad`
- `deploy-plugin.sh` - added `./build-payload.sh` call; added `plugin/defaults` to `RSYNC_ARGS`
- `plugin/scripts/stamp-version.mjs` - added the `FRICKPAD_RELEASE_VERSION` release-override branch

## Decisions Made

- Staging directory is a repo-root-relative `.release-stage/` (removed/recreated each run, cleaned via an `EXIT` trap) rather than a `mktemp -d` location, matching the plan's explicit "remove and recreate a staging directory" instruction and keeping the script's behavior deterministic and inspectable if a run is interrupted mid-way.
- The checksum file is written from the repo root with the archive's repo-relative path (`release/frickpad.zip`), not from inside the output directory — this is what makes `shasum -a 256 -c release/frickpad.zip.sha256` verify correctly when invoked from the repo root, exactly as both this plan's acceptance criteria and the eventual end-user instructions (plan 04-05) will invoke it.
- Added `actions/setup-python@v5` to the workflow to pin the Python interpreter version pytest runs under; not one of the six actions the plan's acceptance criteria require pinned by tag, but does not conflict with that requirement (all six are still present and pinned).

## Deviations from Plan

None - plan executed exactly as written. The only self-directed addition (`actions/setup-python@v5`) is a minor tooling addition within the workflow's build job, not a scope or architecture change, and does not touch any of the plan's `must_haves` or acceptance criteria.

## Issues Encountered

None. All automated `<verify>` blocks and every listed `<acceptance_criteria>` line for both tasks passed on the first run after implementation, including the deliberately-broken staging run (checked-in payload member removed) exiting non-zero as required.

## User Setup Required

**External service requires manual configuration.** Per this plan's `user_setup` frontmatter:
- Confirm GitHub Actions are enabled for the repository (`github.com/xinkiex/Lego2-pad` -> Settings -> Actions -> General -> Actions permissions).
- Confirm workflow token permissions allow a job-level `contents: write` grant (only relevant if an org policy overrides the repo default).
- Push the first release tag once the workflow is merged, e.g. `git tag v1.0.0 && git push origin v1.0.0`, to exercise the pipeline end-to-end for the first time.

No environment variables or secrets are required — `GITHUB_TOKEN` is CI-ephemeral and auto-provided.

## Next Phase Readiness

`release/frickpad.zip` and its checksum are producible on demand and structurally verified; the release pipeline is ready to run on the first tag push once the repository's Actions settings are confirmed by the user. Plan 04-05 (docs and device verification) can now write INSTALL.md's checksum-verification instructions against the real `package-release.sh` output and reference this plan's release workflow. Deferred to device-only verification (not achievable from the Mac): whether Decky Loader's "Install from ZIP/URL" actually accepts `frickpad.zip` and whether the installed plugin list entry renders as `FrickPad` — tracked in `device/VERIFY-phase-04.md` per this plan's own `<verification>` section, and a live tag-push through GitHub Actions has not yet been exercised (deferred to the user's first real release tag, per `user_setup`).

## Self-Check: PASSED

All created/modified files found on disk; all task and summary commits found in git log.

---
*Phase: 04-distribution*
*Completed: 2026-07-30*
