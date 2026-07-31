---
phase: 01-daemon-config-foundation
verified: 2026-07-30T14:20:00Z
status: passed
score: 40/46 must-haves verified (automated)
behavior_unverified: 6
overrides_applied: 0
human_verification:

  - test: "Check 1 (device/VERIFY-phase-01.md) — read MainPID via `systemctl show -p MainPID ggglide`, deliver `systemctl kill -s HUP ggglide`, re-read MainPID"
    expected: "PID identical before and after — SIGHUP does not restart the service; the touchpad fd/grab is never released and re-acquired"
    why_human: "Requires the real systemd unit and real signal delivery on the Legion Go 2; no restart code path exists in the source (structurally sound) but process-level PID stability cannot be observed from a pytest process on the Mac"

  - test: "Check 3 (device/VERIFY-phase-01.md) — flick hard, deliver SIGHUP while the cursor is still visibly moving"
    expected: "Cursor continues and coasts to a stop smoothly, no snap/stutter/jump"
    why_human: "The unit test (test_glide_in_flight_survives_reload) proves byte-equality of the step sequence in isolation; visible smoothness on the real uinput/compositor path needs a human eye"

  - test: "Check 4 (device/VERIFY-phase-01.md) — flick at curve=1.0, note landing point, set curve=0.0, reload, flick with comparable force"
    expected: "Landing point roughly the same at both settings; curve=1.0 feels front-loaded (fast-then-trailing), curve=0.0 feels steady — this is the phase's own explicitly-flagged `backstop` truth (Plan 01 must_haves, RESEARCH.md assumption A5)"
    why_human: "Subjective feel judgment — no automated check can settle whether a decay curve 'feels' steady vs. front-loaded; only the shape/distance math is automated (and is verified)"

  - test: "Check 5 (device/VERIFY-phase-01.md) — set two different mode_presets, confirm grab_in_gamescope is false, reload, switch into Game Mode and back"
    expected: "Within ~2s of each transition the feel changes on its own, with a `mode -> gamescope/desktop, applying preset ...` journal line each time, and nothing done from Decky"
    why_human: "Requires a real gamescope process transition on the device; ModeWatcher's transition/opt-out/grab-independence logic is unit-tested (tests/test_modewatcher.py), but the real /proc-based detection against actual Game Mode entry/exit is device-only"

  - test: "Check 6 (device/VERIFY-phase-01.md) — after first daemon start on this phase's code, inspect /home/deck/ggglide/config.json and config.json.v1.bak"
    expected: "config.json reports version 2 with the device's real prior tuning under custom1 (flick_threshold 2500, friction 3.0, speed_scale 0.85); config.json.v1.bak exists with the old flat document; touchpad feels identical to before"
    why_human: "The migration function itself is proven against a committed real-device snapshot fixture (tests/test_migration.py::test_device_snapshot_migration_preserves_every_tuned_value), but confirming the actual live file on the actual device requires hardware access"

  - test: "Two SIGHUP signals delivered in rapid succession (Plan 01's backstop must-have: 'the holder holds exactly one of the two on-disk states, never a field-wise mixture')"
    expected: "ConfigHolder._cfg ends up as either the first or the second fully-built AppConfig, never a mixture of fields from both"
    why_human: "Marked `verification: backstop` in the plan (non-inferable by the deterministic edge probe) and has no dedicated test in tests/test_reload.py. Structurally the property is very likely to hold — Python signal handlers run serialized on the main thread and ConfigHolder.set() assigns a single, already-fully-constructed AppConfig reference — but no automated evidence confirms it, so per the honest-verifier protocol it is flagged for explicit human/maintainer sign-off rather than silently counted as passed."
---

# Phase 1: Daemon config foundation Verification Report

**Phase Goal:** The daemon takes configuration changes from an outside writer while it is running — no restart, no lost tuning — and understands presets and per-mode assignment on its own.
**Verified:** 2026-07-30T14:20:00Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Verification context

This is a re-check of the phase after a code-review fix pass (commits `eef889f`..`de37056`, reported in `.planning/phases/01-daemon-config-foundation/01-REVIEW.md`) that tightened validation (`presets`/preset-slot non-dict rejection, boolean-typed field checks, `version: true` rejection) and made `GrabWatcher` holder-driven/live-reloadable. All 6 findings (WR-01 through WR-06, plus informational IN-01) are recorded as `status: fixed` with commit hashes, and each fix's regression test was independently confirmed present and green in this verification pass. Current suite: **126 tests passing** (matches the note in the task).

## Goal Achievement

### Observable Truths (ROADMAP Success Criteria)

| # | Truth (roadmap success criterion) | Status | Evidence |
|---|---|---|---|
| 1 | Editing `config.json` and sending SIGHUP changes flick behavior on the very next flick — service never restarted, grab never dropped, glide in flight not disturbed | ⚠️ PRESENT_BEHAVIOR_UNVERIFIED (partial) | Physics-change and in-flight-survival are automated and pass (`tests/test_reload.py::test_sighup_reload_changes_next_flick`, `::test_glide_in_flight_survives_reload`, real `os.kill(os.getpid(), signal.SIGHUP)` delivered). "Never restarted / grab never dropped" is a process-level, device-only claim — no restart code path exists in `glide.py` (structurally sound) but PID/grab stability is unconfirmed on real hardware. Routed to `device/VERIFY-phase-01.md` Checks 1 & 3 (results table still blank). |
| 2 | Moving `curve` from 0 toward 1 visibly changes decay (steady vs. front-loaded) while distance stays about the same | ⚠️ PRESENT_BEHAVIOR_UNVERIFIED (partial) | Shape distinction and distance-preservation are fully automated (`tests/test_physics.py`, 10 tests: ramp-duration bound, tail-outlasts-ramp, front-loaded-fraction, direction preservation, `friction=0`/`curve=0` edge). "Visibly"/subjective feel is the plan's own explicit `backstop` truth, routed to `device/VERIFY-phase-01.md` Check 4 (blank). |
| 3 | `config.json` carries an immutable `default` preset plus 3 custom slots, and the daemon runs whichever preset the config points at | ✓ VERIFIED | `AppConfig.preset("default")` returns the `DEFAULT_PRESET` module constant unconditionally (`glide.py:247-252`); `AppConfig.load` always materialises `custom1`/`custom2`/`custom3`; `presets.default` on disk is dropped+logged, confirmed by `tests/test_config.py::test_default_preset_is_immutable_module_constant` and the drift guard against `config.example.json`. 25 tests in `test_config.py` cover the full strict/lenient validation split, all passing. |
| 4 | Dropping from desktop into Game Mode (and back) makes the daemon apply that mode's assigned preset by itself, no manual action, no Decky involved | ⚠️ PRESENT_BEHAVIOR_UNVERIFIED (partial) | `ModeWatcher`'s transition/opt-out/no-op/grab-independence logic is fully unit-tested via the extracted `_observe()` method (`tests/test_modewatcher.py`, 7 tests, including `test_applies_preset_with_grab_in_gamescope_false`), and `ModeWatcher` is confirmed started unconditionally in `run_daemon` (source-inspection check). Real gamescope transition detection on the device is unconfirmed. Routed to `device/VERIFY-phase-01.md` Check 5 (blank). |
| 5 | An existing flat v1 `config.json` loads without error, is upgraded to v2, and every previously tuned value is still in effect afterward | ⚠️ PRESENT_BEHAVIOR_UNVERIFIED (partial) | `migrate_v1_to_v2` is proven against the real device's committed snapshot (`tests/test_migration.py::test_device_snapshot_migration_preserves_every_tuned_value`, plus an inline check in this verification run reproducing the plan's own verify block: flick_threshold 2500.0/friction 3.0/speed_scale 0.85 all preserved into `custom1`, `curve=1.0`, label "Migrated", `config.json.v1.bak` byte-identical to the pre-migration document). Real on-device confirmation of the live file is unconfirmed. Routed to `device/VERIFY-phase-01.md` Check 6 (blank). |

**Score:** 3/5 roadmap success criteria fully closed by automated evidence; 2/5 automated for their testable core with a device-only residual; 0/5 failed.

### Plan-Level Must-Haves (detailed truths from PLAN frontmatter)

46 must-haves truths declared across the 4 plans' `must_haves.truths`. Breakdown:

| Plan | Truths | Automated VERIFIED | Human-only (device-dependent or unconfirmed backstop) |
|---|---|---|---|
| 01-01 (SIGHUP spine, curve physics) | 10 | 8 | 2 (no-restart/no-refd part of truth #1; rapid-double-SIGHUP backstop) |
| 01-02 (default preset, validation) | 12 | 12 | 0 |
| 01-03 (v1→v2 migration) | 13 | 13 | 0 |
| 01-04 (mode watcher, live threshold, checklist) | 11 | 7 | 4 (real transition ×2, PID/fd, curve-feel backstop) |
| **Total** | **46** | **40** | **6** |

All 6 human-only items are either (a) explicitly deferred to `device/VERIFY-phase-01.md`, a 162-line on-device checklist created specifically for this purpose in Plan 04 Task 3 and confirmed to contain all required check tokens (`MainPID`, `kill -s HUP`, `curve`, `mode_presets`, `v1.bak`, `grab_in_gamescope`), or (b) the one `verification: backstop` truth from Plan 01 that has no dedicated test and is not covered by the device checklist either (rapid double-SIGHUP race). The device checklist's results table is currently blank — no evidence these checks have been executed yet.

### Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `src/ggglide/physics.py` | curve-aware distance-preserving decay blend | ✓ VERIFIED | `glide_steps(..., curve)` required keyword-only, absolute-elapsed-time blend of linear/exponential factors (lines 35-76); `MAX_TICKS`/carry accumulator preserved verbatim |
| `src/ggglide/glide.py` | Preset/AppConfig, ConfigHolder, SIGHUP reload, ModeWatcher, migrate_v1_to_v2, GrabWatcher | ✓ VERIFIED | 781 lines; all classes/functions present, wired, and exercised (see below) |
| `tests/test_reload.py` | end-to-end SIGHUP reload proof | ✓ VERIFIED | 3 tests, real signal delivered via `os.kill` |
| `config.example.json` | v2-shaped shipped example | ✓ VERIFIED | Valid JSON, `version: 2`, no `presets.default` key, 3 custom slots field-matching `DEFAULT_PRESET` |
| `tests/test_migration.py` | v1→v2 migration coverage incl. real device snapshot | ✓ VERIFIED | 13 tests, min_lines target (90) exceeded |
| `device/config.legion-go-2.json` | pre-migration v1 device snapshot, annotated | ✓ VERIFIED | `_comment` provenance note present, no `version` key, values unchanged (flick_threshold 2500.0, speed_scale 0.85, etc.) |
| `src/ggglide/tracker.py` | public `is_touching` accessor | ✓ VERIFIED | Read-only property over `_touching`, purely additive |
| `tests/test_modewatcher.py` | mode transition/opt-out/no-op/grab-independence coverage | ✓ VERIFIED | 7 tests, min_lines target (70) exceeded |
| `device/VERIFY-phase-01.md` | on-device checklist for hardware-only criteria | ✓ VERIFIED (artifact) / ⏳ NOT YET EXECUTED | 162 lines, all 6 checks present with commands/expected/failure-meaning; results table blank |

### Key Link Verification

| From | To | Via | Status | Details |
|---|---|---|---|---|
| `install_sighup_reload` | `ConfigHolder.set` | `signal.signal(signal.SIGHUP, _on_sighup)` handler calling `holder.set(new_cfg)` | ✓ WIRED | `glide.py:441-462` |
| `Glider.start_glide` | `physics.glide_steps` | `holder.snapshot()` → `curve=preset.curve` passed into `glide_steps` | ✓ WIRED | `glide.py:477-494` |
| `run_daemon`/`read_loop` | `ConfigHolder` | holder threaded through instead of captured config | ✓ WIRED | `glide.py:671, 711` |
| `AppConfig.preset("default")` | `DEFAULT_PRESET` constant | reserved id resolved directly, never indexes `self.presets` | ✓ WIRED | `glide.py:247-252` |
| `AppConfig.load` | `migrate_v1_to_v2` | version-absent/1 documents routed through migration before continuing | ✓ WIRED | `glide.py:280-295` |
| `migrate_v1_to_v2` | `config.json.v1.bak` | raw pre-migration bytes durably replaced before v2 write | ✓ WIRED | `glide.py:151-157`, confirmed byte-identical in this verification's inline check |
| `tests/test_migration.py` | `device/config.legion-go-2.json` | regression test reads the real device snapshot | ✓ WIRED | `grep -n legion-go-2 tests/test_migration.py` confirms |
| `ModeWatcher` | `gamescope.gamescope_running` | polled every 2.0s via injectable `probe` | ✓ WIRED | `glide.py:604-632` |
| `ModeWatcher` | `ConfigHolder.set_mode_preset` | single-writer seam, no read-modify-write of held AppConfig | ✓ WIRED | `glide.py:625`; structurally confirmed no `holder.set(`/`dataclasses.replace` call inside the class |
| `read_loop` | `TouchTracker.is_touching` | tracker rebuilt from fresh snapshot only when idle | ✓ WIRED | `glide.py:645-668, 689` |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| DMN-01 | 01-01, 01-04 | SIGHUP hot-reload, no restart, glide/grab preserved | ⚠️ Partially human_needed | Automated: reload spine, in-flight survival, corrupt-JSON rejection, live-threshold reload, mid-gesture protection all pass. Device-only: PID/fd stability (`device/VERIFY-phase-01.md` Check 1) |
| DMN-02 | 01-01 | `curve` blends decay shape, preserves distance | ⚠️ Partially human_needed | Automated: full shape/distance test suite passes. Device-only: subjective feel (Check 4, plan's own `backstop` truth) |
| DMN-03 | 01-01, 01-02 | Config schema v2, immutable default + 3 custom slots | ✓ SATISFIED | Fully automated: 25 tests in `test_config.py`, all pass |
| DMN-04 | 01-04 | Auto-switch by mode per per-mode assignment | ⚠️ Partially human_needed | Automated: transition/opt-out/grab-independence logic fully unit-tested. Device-only: real gamescope transition (Check 5) |
| DMN-05 | 01-03 | v1→v2 migration, no lost settings | ⚠️ Partially human_needed | Automated: migration function proven against real device fixture, atomic write, idempotency. Device-only: live-device confirmation (Check 6) |

No orphaned requirements — REQUIREMENTS.md maps exactly DMN-01..05 to Phase 1, and all 4 plans' `requirements:` frontmatter fields collectively cover exactly this set with no gaps and no extras.

### Anti-Patterns Found

None. Scanned `src/ggglide/glide.py`, `src/ggglide/physics.py`, `src/ggglide/tracker.py`, `device/VERIFY-phase-01.md`, `config.example.json`, `device/config.legion-go-2.json` for `TBD`/`FIXME`/`XXX`/`TODO`/`HACK`/`PLACEHOLDER` and placeholder-language comments — zero matches. No stub returns, no hardcoded empty data flowing to a consumer, no debt markers.

### Code Review Findings (prior pass, re-confirmed here)

All 6 warnings + 1 info finding from `01-REVIEW.md` are marked `status: fixed` with commits `eef889f`..`de37056`, and this verification independently re-confirmed each fix is present in the current source and covered by a passing regression test (`tests/test_config.py::test_null_presets_raises_valueerror_not_typeerror`, `::test_non_dict_presets_raises_valueerror`, `tests/test_grabwatcher.py` (5 tests, all pass), `tests/test_tracker.py` stale-coordinate regression, `::test_version_true_raises_valueerror_not_treated_as_v1`, boolean-field-type tests). No open findings remain.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Full suite green | `python3 -m pytest -q` | 126 passed | ✓ PASS |
| Real SIGHUP changes physics | `pytest tests/test_reload.py::test_sighup_reload_changes_next_flick -q` | 1 passed | ✓ PASS |
| In-flight glide byte-equality | `pytest tests/test_reload.py::test_glide_in_flight_survives_reload -q` | 1 passed | ✓ PASS |
| ConfigHolder lock-free | source-inspection assertion (`threading`/`Lock`/`acquire` absent) | printed "holder is lock-free" | ✓ PASS |
| Flat `Config` model removed | `hasattr(g, 'Config')` | `False` | ✓ PASS |
| Real device migration | inline reproduction of Plan 03's verify block against `device/config.legion-go-2.json` | printed "device config migrated, tuning preserved, backup intact" | ✓ PASS |
| `config.example.json` matches `DEFAULT_PRESET` | inline load + field comparison | printed "example loads, default resolves to the constant" | ✓ PASS |
| ModeWatcher single-writer seam | source-inspection (`set_mode_preset` present, no `holder.set(`) | printed "watcher writes through single-writer seam" | ✓ PASS |
| `device/VERIFY-phase-01.md` required tokens | grep loop over 6 required tokens | "all checked" (no MISSING lines) | ✓ PASS |

### Probe Execution

No `scripts/*/tests/probe-*.sh` convention or PLAN/SUMMARY-declared probes found for this phase — this is a pytest-based Python daemon phase, not a migration/CLI-tooling phase using the probe convention. Skipped; behavioral spot-checks (above) and the full test suite serve the equivalent role for this phase's type.

## Human Verification Required

The 6 items below require the real Legion Go 2 device and are outside what a Mac-only pytest environment can settle, per this project's own documented testability constraint (CLAUDE.md: "устройство-зависимое — вручную по чек-листу"). `device/VERIFY-phase-01.md` already exists with exact commands, expected results, and failure meanings for checks 1-6 — its results table is currently blank, meaning these checks have not yet been executed and recorded.

### 1. Reload does not restart the service (device/VERIFY-phase-01.md Check 1)

**Test:** `systemctl show -p MainPID ggglide`, then `systemctl kill -s HUP ggglide`, then re-read the PID.
**Expected:** Identical PID before and after.
**Why human:** Process-level PID stability and touchpad grab/fd retention can't be observed from a test process on the Mac; no restart code path exists in the source (structural evidence), but this needs the real systemd unit.

### 2. A glide in flight is not disturbed (device/VERIFY-phase-01.md Check 3)

**Test:** Flick hard, deliver `SIGHUP` while the cursor is still visibly moving.
**Expected:** Cursor continues and coasts to a stop smoothly — no snap, stutter, or jump.
**Why human:** The unit test proves byte-equality of the step sequence in isolation; visible smoothness through the real uinput/compositor path needs a human eye.

### 3. The curve dial changes decay shape without changing distance (device/VERIFY-phase-01.md Check 4)

**Test:** Flick at `curve=1.0`, note landing point; set `curve=0.0`, reload, flick with comparable force.
**Expected:** Landing point roughly the same; motion feels steady at `curve=0.0` vs. front-loaded at `curve=1.0`.
**Why human:** This is the plan's own explicitly-flagged `backstop` truth (subjective feel) — no automated check can settle it; shape/distance math is already automated and passing.

### 4. Mode switching applies the assigned preset by itself (device/VERIFY-phase-01.md Check 5)

**Test:** Set two different `mode_presets`, confirm `grab_in_gamescope` is `false`, reload, switch into Game Mode and back.
**Expected:** Feel changes on its own within ~2s of each transition, with a `mode -> ...` journal line each time, nothing from Decky.
**Why human:** `ModeWatcher`'s decision logic is fully unit-tested; real gamescope process detection on the device is not.

### 5. The migration preserved the tuning (device/VERIFY-phase-01.md Check 6)

**Test:** After first daemon start on this phase's code, inspect `/home/deck/ggglide/config.json` and `config.json.v1.bak`.
**Expected:** `config.json` is version 2 with the device's real prior tuning under `custom1`; `.v1.bak` holds the old flat document.
**Why human:** The migration function is proven against a committed snapshot fixture; the live file on the live device needs hardware confirmation.

### 6. Rapid double-SIGHUP race (Plan 01 backstop must-have, no dedicated test, not in device checklist)

**Test:** Deliver two `SIGHUP` signals in immediate succession against two different config files.
**Expected:** The holder ends up holding exactly one of the two fully-built `AppConfig` objects, never a field-wise mixture.
**Why human:** Marked `verification: backstop` in the plan (the deterministic edge probe returned `unclassified`/`unresolved` for this edge). No test in `tests/test_reload.py` exercises it, and it is not covered by `device/VERIFY-phase-01.md` either. Structurally very likely safe (signal handlers run serialized on the main thread; `ConfigHolder.set()` assigns one already-fully-constructed reference), but flagged per the honest-verifier protocol rather than silently counted as passed.

## Gaps Summary

No blocking gaps. Every artifact, key link, and automatable behavior declared across all 4 plans' `must_haves` is present, substantive, wired, and covered by a passing test (126/126 suite green, including the code-review fix pass's regression tests). Nothing is stubbed, orphaned, or missing.

What remains open is exactly what the phase's own plans anticipated and explicitly deferred: 5 device-only checks bundled into `device/VERIFY-phase-01.md` (not yet executed — results table blank) plus 1 unconfirmed `backstop` truth with no test anywhere. None of these represent missing or broken implementation — they represent claims that literally cannot be settled without the real Legion Go 2 hardware (per this project's own CLAUDE.md testability constraint), or, in the backstop case, a low-probability race that was deliberately flagged rather than silently assumed safe.

**Recommended next step:** Work through `device/VERIFY-phase-01.md` on the real device and fill in its results table; separately, decide whether the rapid-double-SIGHUP backstop truth needs a dedicated regression test or can be accepted on the structural reasoning above (an override entry would be the appropriate way to record that decision).

---

*Verified: 2026-07-30T14:20:00Z*
*Verifier: Claude (gsd-verifier)*
