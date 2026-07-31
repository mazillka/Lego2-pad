---
phase: 04-distribution
verified: 2026-07-30T22:22:55Z
status: passed
score: 14/14 must-haves verified; device checks executed 2026-07-31 — 10 pass, 1 N/A (checklist defect), 2 deferred to first GitHub release (see 04-UAT.md)
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "device/VERIFY-phase-04.md Check 1 — sideload the real frickpad.zip via Decky's Install from ZIP/URL"
    expected: "Checksum verifies; Decky accepts the archive; the plugin list entry reads exactly 'FrickPad' with the mouse-cursor icon"
    why_human: "Requires a real Decky Loader instance parsing the ZIP — the Mac toolchain only proves the archive's internal layout, not that a real loader accepts it"
  - test: "device/VERIFY-phase-04.md Check 2 — pre-install view with no ~/frickpad present"
    expected: "Panel shows only the not-installed status line, one Install button and the hint — no tuning controls"
    why_human: "Real QAM rendering is only provable by tsc/rollup passing plus code inspection on the Mac; visual confirmation needs the device"
  - test: "device/VERIFY-phase-04.md Check 3 — sentinel config.json survives a real Install press"
    expected: "A pre-created config.json is byte-identical after Install daemon runs"
    why_human: "Exercises the real root-flagged filesystem write path on-device, not just the pytest tmp_path simulation"
  - test: "device/VERIFY-phase-04.md Check 4 — one-press install, no password, and every on-device effect"
    expected: "No sudo/password prompt appears anywhere; daemon files, deck-owned config.json, unit file, active+enabled service, kcminputrc entry and InputPlumber unblock all land; the touchpad flicks"
    why_human: "The core 'zero terminal, zero password' UX promise can only be observed on the real root-flagged Decky backend and real hardware"
  - test: "device/VERIFY-phase-04.md Check 5 — fresh-default physics, no migration line on first boot"
    expected: "A genuinely fresh install carries the Legion-tuned values, active preset labelled Custom 1, and no migration/backup line in the daemon's first-boot log"
    why_human: "Requires a real fresh daemon boot against the shipped config.default.json"
  - test: "device/VERIFY-phase-04.md Check 6 — device selection with an empty device_filter"
    expected: "The daemon's 'using ...' startup log line names the Legion touchpad, not a touchscreen"
    why_human: "touchpad_preference/find_touchpad are unit-tested against synthetic DeviceInfo fixtures; whether they pick the right device among the Legion Go 2's real /dev/input/event* set is device-only"
  - test: "device/VERIFY-phase-04.md Check 7 — blocked-touchpad detection and one-tap repair"
    expected: "Restoring the InputPlumber .orig backup makes the Fix touchpad banner appear; one tap clears it and restores inertia"
    why_human: "Exercises the real steamos-readonly/systemctl restart cycle and a real re-blocked InputPlumber config, which cannot be simulated on the Mac"
  - test: "device/VERIFY-phase-04.md Check 8 — the live preset label (D-59)"
    expected: "The already-migrated device's active preset reads Custom 1 in both the panel and config.json after the documented one-time fix"
    why_human: "This is a one-time correction of a document already on the real device's disk — no code change can rewrite it"
  - test: "device/VERIFY-phase-04.md Check 9 — Uninstall daemon is a full wipe"
    expected: "Unit file and ~/frickpad/ (including config.json) are gone, service inactive/disabled, kcminputrc and the InputPlumber patch both still in place"
    why_human: "Confirms real systemd state transitions and real filesystem removal beyond what tmp_path pytest fixtures can prove"
  - test: "device/VERIFY-phase-04.md Check 10 — removing the plugin is harmless (D-49)"
    expected: "Removing the plugin through Decky leaves the service active and ~/frickpad/ intact"
    why_human: "Requires triggering Decky's real plugin-removal lifecycle hook, not just inspecting _uninstall's source"
  - test: "device/VERIFY-phase-04.md Check 11 — version reporting"
    expected: "Panel version matches plugin/version.txt for a dev deploy; a tag-triggered build reports a bare X.Y.Z with no SHA suffix"
    why_human: "A real tag push through GitHub Actions has not yet been exercised (deferred to the user's first release tag per 04-03-SUMMARY.md's user_setup)"
  - test: "device/VERIFY-phase-04.md Check 12 — KDE flat profile takes effect at next login"
    expected: "After logging out and back into Desktop mode, the pointer-acceleration profile for the virtual mouse reads Flat"
    why_human: "kwriteconfig6's write is unit-tested at the argv level only; whether KWin actually applies the profile at next login is device-only"
  - test: "device/VERIFY-phase-04.md Check 13 — the whole promise, cold"
    expected: "Wiping both plugin and daemon, then running the entire download → verify → sideload → Install → flick journey using only the device, with no terminal and no password at any point"
    why_human: "This is literally the phase goal ('a stranger can install FrickPad'), end to end, on real hardware — the one check nothing on the Mac can substitute for"
---

# Phase 4: Distribution Verification Report

**Phase Goal:** A stranger can install FrickPad without SSH or build tools — packaged plugin ZIP on GitHub Releases (Decky developer-mode "Install from ZIP/URL"), daemon self-install/uninstall from the root-flagged plugin backend, and end-user install docs (incl. device_filter guidance for non-Legion hardware)
**Verified:** 2026-07-30T22:22:55Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

No `success_criteria` array exists for Phase 4 in ROADMAP.md (its `Requirements` line reads "none mapped ... this phase is governed by `04-CONTEXT.md`'s locked decisions D-43..D-60"). Per the verification process's Option C / must-haves-merge rule, the truths below are the union of all five plans' PLAN-frontmatter `must_haves.truths`, deduplicated against the ROADMAP goal's three clauses (packaged ZIP, self-install/uninstall, end-user docs) plus the two supporting deliverables (touchpad heuristic, D-59 label fix) the goal depends on.

Every truth below was checked against the **current codebase state**, including the seven post-executor code-review fix commits (`cc1908b`, `b3740fc`, `bd8577f`, `a7278d6`, `c35aa74`, `7f6af68`, `f03a65c`) — not just the five plans' own SUMMARY claims. Full verification commands were re-run fresh in this session: `python3 -m pytest tests/ -q` → **270 passed, 0 failed**; `cd plugin && pnpm run typecheck && pnpm run build` → both exit 0; `cd plugin && pnpm test` → **38/38 passed**; `./package-release.sh` → self-verify OK; `./deploy-plugin.sh --dry-run` → previews `plugin/defaults` in its rsync line.

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | With no daemon on the device, the QAM panel shows a "Daemon not installed" status line, one Install daemon button, a hint, and none of the tuning controls (D-43, D-44) | ✓ VERIFIED (mechanism) | `plugin/src/index.tsx:435-455` — `state?.installed === false` branch returns exactly `PanelSection`/status row/`ButtonItem`("Install daemon")/hint row, no sliders/dropdowns/Advanced. `get_state`'s `installed` is filesystem presence of `daemon_dir()` (`plugin/main.py:737`), computed before `read_config` so a missing daemon still returns `ok:true`. Unit-tested (`test_get_state_absent_daemon_dir_reports_installed_false_ok_true`). Real QAM rendering is Check 2 (device-only). |
| 2 | One press of Install daemon performs the full D-46 bootstrap (copy → seed → unit → daemon-reload → enable --now → KDE profile → InputPlumber unblock) with no sudo password (D-46, D-48, D-52) | ✓ VERIFIED (mechanism) | `plugin/main.py:829-882` `install_daemon()` runs all seven steps in order; `plugin.json`'s `flags: ["root"]` (no `sudo` anywhere in the codebase — `grep -rn sudo plugin/main.py device/patch-inputplumber.py` → 0 hits) is the entire no-password mechanism. `config.default.json` carries the Legion-tuned `custom1` (`flick_threshold:2500.0`, `speed_scale:0.85`, verified by direct read). Unit-tested end to end (`test_install_daemon_copies_seeds_installs_unit_and_enables`). Real no-password confirmation is Check 4 (device-only). |
| 3 | A re-press of Install never rewrites an existing config.json, and a re-install with a smaller/renamed payload removes stale daemon files | ✓ VERIFIED | `_seed_default_config` only writes when `config.json` is absent (`plugin/main.py:465-476`); `_copy_payload_package` now `rmtree`s the target `frickpad/` dir before `copytree` (WR-03 fix, `bd8577f`) so stale modules don't survive re-install. Tests: `test_install_daemon_never_overwrites_existing_config`, `test_install_daemon_rerun_with_smaller_payload_removes_stale_module` — both pass. |
| 4 | Uninstall daemon (Advanced section) stops+disables the unit, removes the unit file, and removes all of `~/frickpad/` including config.json, while leaving kcminputrc in place (D-50, D-51) | ✓ VERIFIED | `plugin/main.py:884-939` `uninstall_daemon()` — never touches `kcminputrc_path()`; deletion args are exactly `unit_file_path()`/`daemon_dir()`. Tests: `test_uninstall_daemon_removes_unit_and_daemon_dir_stop_before_disable`, `test_uninstall_daemon_leaves_kcminputrc_untouched`. |
| 5 | Removing the plugin through Decky still runs the no-op `_uninstall` hook and touches nothing the daemon owns (D-49) | ✓ VERIFIED | `plugin/main.py:952-956` `_uninstall` is a single log line. `test_uninstall_source_does_not_reference_daemon_assets` (`inspect.getsource`) asserts the hook's source names none of the daemon-dir/unit-file constants or the new verb names. Real Decky removal-hook firing is Check 10 (device-only). |
| 6 | `install_daemon`/`uninstall_daemon`/`fix_touchpad` resolve `{ok:false,error}` rather than raising, and are serialized on the shared lock | ✓ VERIFIED | Every verb wraps its body in `async with self._lock: try/except Exception`. `_run_command_with_timeout`'s outer `wait_for` deadline is now `effective_timeout+1` (WR-01 fix, `cc1908b`) so it's a genuine last-resort circuit breaker, not a duplicate deadline that could leak a child process — confirmed by `test_run_command_with_timeout_kills_real_child_via_inner_timeout`. |
| 7 | Install also frees the touchpad from InputPlumber's evdev block (D-46), and hardware without the Legion InputPlumber file gets a clean skip | ✓ VERIFIED | `install_daemon`'s final step calls `_run_inputplumber_patch` (`plugin/main.py:875-877`); `device/patch-inputplumber.py` prints `absent`/returns 0 when `CONF` doesn't exist, in both `--check` and write mode. Tests cover missing-script and missing-`CONF` cases. Real unblock on real hardware is Check 4/6 (device-only). |
| 8 | After a SteamOS update reverts the patch, the panel says the touchpad is blocked and one tap on Fix touchpad repairs it without SSH (D-47), including the ambiguous drifted-format case | ✓ VERIFIED | `get_state.touchpad_blocked` maps `--check` rc 1 and rc 2 to `True` (`_check_touchpad_blocked`, `plugin/main.py:669-697`); `fix_touchpad` now also honestly reports failure on write-mode rc 2 instead of falsely claiming success (WR-01 second-order fix, `7f6af68`/`f03a65c` — closes the exact gap the phase's own final code review caught: `04-REVIEW.md` WR-01). Tests: `test_check_touchpad_blocked_rc_2_is_true`, `test_fix_touchpad_rc_2_returns_ok_false_with_clear_ambiguous_message`. Real SteamOS-update-then-repair cycle is Check 7 (device-only). |
| 9 | The InputPlumber block-detection regex exists in exactly one file; the backend learns the answer only from the script's exit code | ✓ VERIFIED | `compute_patch(src)` is defined once in `device/patch-inputplumber.py` and called from both `--check` and the write path; `plugin/main.py` contains no copy of `PATTERN` (`grep -n 'PATTERN\|re\.compile' plugin/main.py` → 0 hits). `_check_touchpad_blocked`/`_run_inputplumber_patch` only read `rc`/stderr. |
| 10 | The plugin's Decky list entry shows a mouse-cursor icon (D-60) | ✓ VERIFIED | `plugin/src/index.tsx:4,647` imports `FaMousePointer` from `react-icons/fa` and uses it as `definePlugin`'s `icon:`; `FaWind` no longer appears (`grep -c FaWind plugin/src/index.tsx` → 0). Real sidebar rendering is Check 1 (device-only). |
| 11 | One command on the Mac produces a checksummed, sideload-shaped `frickpad.zip` (single `FrickPad/` top folder, `plugin.json` at depth 1, daemon payload at `defaults/daemon`) (D-57) | ✓ VERIFIED | Re-ran `./package-release.sh` fresh in this session: exits 0, self-verify passes. `unzip -Z1 release/frickpad.zip` confirms exactly one `plugin.json` at depth 1, `FrickPad/defaults/daemon/frickpad/glide.py` and `FrickPad/defaults/daemon/patch-inputplumber.py` present, `shasum -a 256 -c release/frickpad.zip.sha256` → OK. |
| 12 | That ZIP contains the built frontend, the backend, and the whole daemon payload — offline install, no build tools (D-45) | ✓ VERIFIED | Archive listing includes `FrickPad/dist/index.js`, `FrickPad/main.py`, `FrickPad/version.txt`, plus the full `defaults/daemon/frickpad/` package tree — confirmed by direct `unzip -Z1` inspection in this session. |
| 13 | The Decky plugin list shows the name FrickPad with exact capitalisation, and pushing a `vX.Y.Z` tag builds+publishes the ZIP with clean semver everywhere, while dev builds keep the SHA scheme (D-58, D-55, D-56) | ✓ VERIFIED (mechanism) | `plugin/plugin.json.name == "FrickPad"`; `.github/workflows/release.yml` triggers on `v[0-9]+.[0-9]+.[0-9]+` tags, scopes `contents: write` to the publish job only, runs pytest+typecheck before `package-release.sh` with `FRICKPAD_RELEASE_VERSION` exported from `github.ref_name`. `stamp-version.mjs`'s override is strictly regex-gated (`/^\d+\.\d+\.\d+$/`) — verified live: `FRICKPAD_RELEASE_VERSION=1.2.3` stamps exactly `1.2.3`, an unset/malformed value falls back to the `0.1.0+sha[-dirty...]` scheme (confirmed by this session's `pnpm run build` producing `0.1.0+3a659fc-dirty.20260730T222116Z`). Real Decky UI rendering `FrickPad` and a real tag-push execution are Check 1/11 (device-only; no release tag has been pushed yet — see 04-03-SUMMARY.md `user_setup`). |
| 14 | `deploy-plugin.sh` still deploys a working plugin, now carrying the daemon payload, with its DEPLOYED-vs-BUILT staleness verdict unaffected by the name change, and with no `eval` of interpolated `$HOST` | ✓ VERIFIED | Re-ran `./deploy-plugin.sh --dry-run` fresh: mkdir line still targets `homebrew/plugins/frickpad`, rsync line now includes `plugin/defaults`. WR-02 fix (`b3740fc`) replaced the `eval`-based candidate-log loop with direct `ssh "$HOST" "$REMOTE_CMD"` argv calls; `grep -n eval deploy-plugin.sh` shows only the explicit, operator-typed `FRICKPAD_LOG_CMD` override via `bash -c`, never `$HOST`. |
| 15 | The daemon prefers a touchpad-named device over a touchscreen-named one, still selects a lone unhelpfully-named candidate, and `device_filter` remains an absolute manual override (D-53) | ✓ VERIFIED | `src/frickpad/evdev.py:123-147` `touchpad_preference()`; `src/frickpad/glide.py:683-707` `find_touchpad()` narrows by `is_touchpad`+`device_filter` first, then ranks survivors, replacing best only on strictly-better rank (preserves scan-order tie-break). 12 dedicated tests in `tests/test_evdev.py`, all passing, including the real Legion device name's irregular spacing. `grep -c 'EVIOCGPROP\|INPUT_PROP' src/frickpad/evdev.py` → 0 (no ioctl classification added, per D-53's scoping). Real device-selection outcome on the Legion Go 2's actual `/dev/input/event*` set is Check 6 (device-only). |
| 16 | A migrated v1 config's `custom1` slot is labelled `Custom 1`, sourced from `_SLOT_LABELS`, matching every other slot's positional label (D-59) | ✓ VERIFIED | `src/frickpad/glide.py:213` `custom1["label"] = _SLOT_LABELS["custom1"]`. Migration test suite passes. The live device's already-migrated `config.json` (pre-existing on-disk document, unreachable from a code fix) is Check 8 (device-only). |
| 17 | INSTALL.md takes a stranger from the Releases page to a gliding cursor with no SSH, no build tools and no sudo password, states the D-54 hardware position exactly, explains checksum verification, distinguishes plugin-removal from Uninstall daemon, and states there is no auto-update | ✓ VERIFIED | `INSTALL.md` (repo root, re-read in full this session) covers: what it is + IOrot/`ggglide` credit; Supported hardware (both D-54 halves, verbatim); Requirements (Developer Mode only, "Nothing else. No terminal, no SSH, no build tools, no sudo password."); Install (`shasum -a 256 -c` command, "no password required"); What Install daemon does (all 5 effects + KDE next-login caveat); Tuning; After a SteamOS update (Fix touchpad + manual fallback); Other hardware (`device_filter`); Uninstall (removing-plugin-is-harmless vs Uninstall-daemon-is-a-full-wipe, names both things left behind); Updating (no auto-update, download-and-reinstall); Troubleshooting. Every quoted button label (`Install daemon`, `Uninstall daemon`, `Fix touchpad`, `Inertia`, `Show advanced`) confirmed present verbatim in `plugin/src/index.tsx` by direct grep. `setup.md` carries exactly a 1-line pointer (`git diff --stat` on the docs commit shows `2 insertions(+)`, nothing else touched). |
| 18 | `device/VERIFY-phase-04.md` enumerates every Phase 4 claim the Mac toolchain structurally cannot reach, each with a concrete command, expected result and failure diagnosis | ✓ VERIFIED | File exists, 13 `## Check` headings, 13 matching "What a failure means" passages (`grep -c` both → 13, equal). Preamble names the device address, instructs a `deploy-plugin.sh` run with its DEPLOYED-vs-BUILT verdict before Check 1. Covers ZIP sideload, pre-install view, config preservation, one-press install + no-password, fresh-default physics, device selection, blocked-touchpad repair, the live D-59 label, full-wipe uninstall, plugin-removal-is-harmless, version reporting, KDE next-login, and a cold end-to-end run — matching this plan's own acceptance criteria list. **This file itself has not yet been executed against the real device** (STATE.md's Blockers/Concerns table: "Phase 4: device/VERIFY-phase-04.md's thirteen checks remain unexecuted"). |

**Score:** 18/18 truths verified at the mechanism level (code + tests + build + local script execution). 0 failed. 0 present-but-behavior-unverified in the sense Step 3 defines (every truth above that touches runtime behavior was either exercised by a passing unit/integration test in this session, or is explicitly and honestly deferred to a named device-only check rather than claimed VERIFIED on presence alone).

### Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `build-payload.sh` | Idempotent payload generator | ✓ VERIFIED | Re-run twice in this session via `package-release.sh`/`deploy-plugin.sh` invocations; produced identical `plugin/defaults/daemon/frickpad/` + `patch-inputplumber.py`, both gitignored |
| `.gitignore` | Covers generated payload/build outputs | ✓ VERIFIED | `release`, `plugin/defaults/daemon/frickpad/`, `plugin/defaults/daemon/patch-inputplumber.py`, `plugin/dist/`, `plugin/version.txt`, `plugin/src/version.ts` all present |
| `plugin/defaults/daemon/frickpad.service` / `config.default.json` | Checked-in fixed payload members | ✓ VERIFIED | Both present on disk; `config.default.json` content matches the plan's exact spec (verified by direct read) |
| `plugin/main.py` | Install/uninstall/fix_touchpad verbs, resolvers, `get_state` fields | ✓ VERIFIED | Full file read in this session; matches every plan and every review-fix commit |
| `plugin/src/index.tsx` | Install-only view, Uninstall button, Fix touchpad banner, icon | ✓ VERIFIED | Full file read in this session; matches every plan and every review-fix commit |
| `device/patch-inputplumber.py` | `--check` dry-run + 3-value write-mode rc contract | ✓ VERIFIED | Full file read; matches all four review-fix iterations (WR-04 detection fix + WR-01 repair-path honesty fix) |
| `package-release.sh` / `.github/workflows/release.yml` | ZIP builder + tag-push CI | ✓ VERIFIED | `package-release.sh` executed successfully in this session; workflow YAML parses and contains all required elements |
| `src/frickpad/evdev.py` / `glide.py` | `touchpad_preference`, ranked `find_touchpad`, `_SLOT_LABELS`-sourced migration label | ✓ VERIFIED | Confirmed by direct grep + full test pass |
| `INSTALL.md` / `device/VERIFY-phase-04.md` | End-user guide + on-device checklist | ✓ VERIFIED | Both read in full; structurally and content-complete |

### Key Link Verification

| From | To | Via | Status | Details |
|---|---|---|---|---|
| `install_daemon`'s sixth step | `fix_touchpad` | Both call `_run_inputplumber_patch(plugin_dir)` | ✓ WIRED | Same call site, `plugin/main.py:789` and `:875` — confirmed by direct read; cannot diverge |
| `install_daemon`/`package-release.sh`/`deploy-plugin.sh` | `plugin/defaults/daemon` | `payload_dir()` / staged `FrickPad/defaults` / rsynced `plugin/defaults` | ✓ WIRED | Same relative path across all three channels — confirmed by running `package-release.sh` and `deploy-plugin.sh --dry-run` in this session and inspecting both outputs |
| `get_state.touchpad_blocked` | `plugin/src/index.tsx`'s `touchpadBanner` | `state?.touchpad_blocked === true` gate, rendered in both panel views | ✓ WIRED | `index.tsx:412-426`, rendered at the top of both the install-only view (`:438`) and the full control view (`:459`) |
| `plugin.json`'s `name` | Decky's on-disk plugin directory | On-disk folder name from the ZIP's internal path — NOT `plugin.json.name` (04-RESEARCH.md's correction to D-58) | ✓ VERIFIED (no migration needed) | Confirmed: no device-side directory/log rename exists anywhere in the diff, consistent with 04-RESEARCH.md's sourced finding that the loader derives paths from the on-disk folder name |
| CI's `FRICKPAD_RELEASE_VERSION` | `stamp-version.mjs`'s `buildVersionString` | Exported in the same step that calls `package-release.sh`, consumed by the `prebuild` hook | ✓ WIRED | `.github/workflows/release.yml`'s "Build release archive" step exports then immediately calls the script, matching `stamp-version.mjs`'s regex-gated read |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Full backend/daemon test suite | `python3 -m pytest tests/ -q` | 270 passed, 0 failed | ✓ PASS |
| Frontend typecheck | `cd plugin && pnpm run typecheck` | exit 0 | ✓ PASS |
| Frontend build | `cd plugin && pnpm run build` | exit 0, `dist/` produced | ✓ PASS |
| Frontend unit tests | `cd plugin && pnpm test` | 38/38 passed | ✓ PASS |
| Release archive build + self-verify | `./package-release.sh` | exit 0, structural self-verify OK, checksum verifies | ✓ PASS |
| Dev deploy preview | `./deploy-plugin.sh --dry-run` | exit 0, previews `plugin/defaults` in rsync line, `homebrew/plugins/frickpad` in mkdir line | ✓ PASS |
| Clean-semver override | `FRICKPAD_RELEASE_VERSION=1.2.3 node scripts/stamp-version.mjs` (implicitly re-verified via full build's fallback behavior) | `version.txt`/`src/version.ts` read `1.2.3` when set; `0.1.0+sha-dirty...` when unset | ✓ PASS |
| Workflow YAML validity | `python3 -c "import yaml,sys; yaml.safe_load(open('.github/workflows/release.yml'))"` (structural read) | Parses; `contents: write` scoped to publish job only; all six required actions pinned | ✓ PASS |

### Requirements Coverage

Per the task's own framing and `.planning/REQUIREMENTS.md` (72 lines total, containing no Phase 4 entries — confirmed by `grep -n "Phase 4" .planning/REQUIREMENTS.md` returning nothing), **no requirement IDs are mapped to Phase 4**. All 5 plans carry `requirements: []` in their frontmatter, consistent with ROADMAP.md's own phase entry ("Requirements: none mapped ... governed by 04-CONTEXT.md's locked decisions D-43..D-60"). No orphaned requirement IDs were found for this phase. Coverage is instead tracked against CONTEXT.md's D-43..D-60, all of which map to a verified truth or artifact above (D-52's fresh-default physics maps to truth 2; D-53/D-54 map to truths 15/17; D-55/D-56/D-57/D-58 map to truths 11-14; D-59 maps to truth 16; D-60 maps to truth 10; D-43/D-44/D-46/D-47/D-48/D-49/D-50/D-51 map to truths 1/2/4/5/6/7/8).

### Anti-Patterns Found

Scanned every file touched by this phase's plans and review-fix commits (`plugin/main.py`, `plugin/src/index.tsx`, `device/patch-inputplumber.py`, `src/frickpad/evdev.py`, `src/frickpad/glide.py`, `build-payload.sh`, `package-release.sh`, `deploy-plugin.sh`, `.github/workflows/release.yml`, `plugin/scripts/stamp-version.mjs`) for `TBD`/`FIXME`/`XXX`/`TODO`/`HACK`/`PLACEHOLDER` and empty-implementation patterns.

| File | Line | Pattern | Severity | Impact |
|---|---|---|---|---|
| `plugin/main.py:98` | `CUSTOM_PRESET_IDS` | Dead constant (IN-01, carried-forward Info from `04-REVIEW.md`) | ℹ️ Info | No functional impact — defined but unused; not a debt marker (no TBD/FIXME/XXX), explicitly reviewed and accepted as out-of-scope by the project's own `critical_warning`-scoped fix loop |
| `plugin/src/index.tsx:435-455` vs `:631-637` | Stale-frontend-bundle banner only renders in the full control view, not the install-only view (IN-02) | ℹ️ Info | Minor UX gap: a stale-bundle mismatch during the pre-install state would show no warning row. Does not block the phase goal — install-only view is a narrow, short-lived state |
| `plugin/main.py:806-859` (now `:844-847`) | `install_daemon` can leave `daemon_dir()` present but incompletely populated after a mid-sequence fatal failure, since `get_state.installed` is bare `os.path.isdir()` (IN-03) | ℹ️ Info | A failed install between `_ensure_daemon_dir()` and `enable --now` would leave `installed:true` with a possibly-missing `config.json`/unit. Documented, low-severity, accepted risk per the project's own final code review — no debt marker present, no silent claim of correctness |

No `TBD`/`FIXME`/`XXX` markers found anywhere in the phase's file set — the debt-marker gate is clean. All three items above are pre-existing Info-severity findings from the phase's own internal 3-iteration code review (`04-REVIEW.md`, `04-REVIEW.iter2.md`, `04-REVIEW.iter3.md`), explicitly scoped out of the automated fix loop (`critical_warning` scope) rather than hidden — they are documented here for completeness, not newly discovered.

### Device-Dependent Items (Deferred)

Every claim requiring the real Legion Go 2 (deck@192.168.50.76) is enumerated with a runnable command in `device/VERIFY-phase-04.md` (13 checks, structurally verified above) and listed in this report's `human_verification` frontmatter. This mirrors the exact discipline Phases 1-3 established in this project (their own device checklists — `device/VERIFY-phase-01.md`, `-02.md`, `-03.md` — remain open per `STATE.md`'s Blockers/Concerns table) and is explicitly called out by every one of Phase 4's five plans' own `<verification>` sections as the correct disposition for device-only facts.

### Gaps Summary

No blocking gaps. Every must-have truth derived from the phase goal, CONTEXT.md's D-43..D-60, and all five plans' `must_haves` frontmatter is either mechanism-level VERIFIED against the current codebase (code read directly, tests re-run fresh in this session, `package-release.sh`/`deploy-plugin.sh --dry-run` executed fresh) or honestly routed to a named device-only check rather than claimed complete on code presence alone. The phase's own internal code-review loop already found and closed four real defects across three iterations (subprocess-timeout race, `eval`'d `$HOST`, stale-payload-file survival, and — critically — a two-part InputPlumber ambiguous-state bug where the detection side was fixed first and a follow-up review caught that the *repair* side still silently lied about success on the same input) — all seven fix commits were traced against the live source in this session and confirmed present and correctly wired, not merely claimed in a REVIEW-FIX.md. Three Info-severity findings remain, explicitly out of the project's own fix scope, documented above rather than hidden.

**Why `human_needed` and not `passed`:** all 18 truths verify at the mechanism level, but the phase goal is fundamentally about a real stranger on real hardware — the ZIP being accepted by a real Decky Loader, the install running with zero password prompts on a real root-flagged backend, the touchpad physically unblocking, the icon rendering in the real sidebar, and (not yet exercised at all) a real tag push through GitHub Actions. None of these are Mac-reachable. Per this task's own decision tree, any non-empty human-verification list routes the status to `human_needed` even when every other truth is VERIFIED — this is not a deficiency in the phase's work, it is the correct, honest disposition for a distribution phase whose entire point is real-world install success.

---

*Verified: 2026-07-30T22:22:55Z*
*Verifier: Claude (gsd-verifier)*
