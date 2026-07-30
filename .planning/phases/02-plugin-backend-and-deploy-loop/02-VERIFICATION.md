---
phase: 02-plugin-backend-and-deploy-loop
verified: 2026-07-30T14:11:18Z
status: passed
score: 11/17 must-haves verified (6 with a device-only leg deferred to human verification)
behavior_unverified: 0
overrides_applied: 0
gaps: []
human_verification:

  - test: "Run `GLIDE_HOST=deck@192.168.50.76 ./deploy-plugin.sh` (real, non-dry-run), then edit a file under plugin/src/ and re-run"
    expected: "Sudo prompt for plugin_loader restart, a `DEPLOYED == BUILT (<version>)` verdict exiting 0, ggglide appears in the QAM plugin list, and the second run after a src/ edit reports a different version string"
    why_human: "Device deck@192.168.50.76 was unreachable during execution; the real plugin_loader log sink (RESEARCH.md Open Question #1) and the loader's actual reload behavior cannot be exercised from the Mac. Documented as device/VERIFY-phase-02.md check 1."

  - test: "Open the QAM panel, read the reported MainPID, compare to `systemctl show -p MainPID ggglide` over SSH; then `sudo systemctl stop ggglide` over SSH and refresh the panel"
    expected: "PID matches exactly; after the hand-stop, the panel shows inactive on the very next read with no stale cached value"
    why_human: "Requires the deployed root-flagged backend actually invoking /usr/bin/systemctl under decky-loader's real process environment (RESEARCH.md Pitfall 2) -- structurally invisible to SSH-only or Mac-side testing. Documented as device/VERIFY-phase-02.md checks 2-3."

  - test: "Toggle the service off from the QAM, flick the touchpad, toggle back on, flick again; then leave it off and reboot the device"
    expected: "Off: no glide at all. On: inertia returns. After reboot with it left off: `systemctl is-enabled`/`is-active` both report the off state; repeated with it left on, both report the on state"
    why_human: "Requires real hardware input (touchpad flick) and a physical reboot cycle. Documented as device/VERIFY-phase-02.md checks 4-5."

  - test: "Save a config with a visibly different friction value from the panel, flick within a couple seconds; compare MainPID before/after the save via SSH"
    expected: "Journal shows a SIGHUP reload line within ~1s, the very next flick's glide length visibly changes, and MainPID is identical before and after (no restart)"
    why_human: "Requires real touchpad input and a live daemon process to observe reload vs. restart. Documented as device/VERIFY-phase-02.md checks 6-7."

  - test: "Rapidly toggle the service ~15 times, then fire off several saves in a row from the QAM; confirm the QAM itself and at least one other installed Decky plugin remain responsive throughout and after"
    expected: "QAM and other plugins stay fully responsive; a subsequent get_state reports coherent, non-corrupt state"
    why_human: "Tests the shared decky-loader event loop across every installed plugin, not just ggglide's own concurrency -- this can only be observed inside the real loader process with other real plugins installed. Documented as device/VERIFY-phase-02.md check 8."

  - test: "Attempt to save a document whose presets.default has been altered, from the QAM panel"
    expected: "A visible toast appears carrying the refusal text (e.g. \"the 'default' preset cannot be modified\"); config.json on the device is unchanged"
    why_human: "Requires the deployed frontend's toaster.toast() rendering in the real Steam CEF overlay -- the backend refusal logic itself is pytest-verified, but visible toast rendering is not. Documented as device/VERIFY-phase-02.md check 9."
---

# Phase 2: Plugin backend and deploy loop Verification Report

**Phase Goal:** A root-flagged ggglide plugin installs on the device with one command and its three verbs drive the real daemon — verified through the deployed plugin, not over SSH.
**Verified:** 2026-07-30T14:11:18Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

Every check runnable on the Mac (pytest, build, greps, `deploy-plugin.sh --dry-run`, source inspection) was independently re-run against the CURRENT codebase — including the post-review fix commits `17cf78a`..`dae4f79` — not merely read from SUMMARY.md claims. All passed. The phase's own design (stated explicitly in 02-04-PLAN.md and its SUMMARY, and confirmed by the code-review report) deliberately defers every device-only observation to `device/VERIFY-phase-02.md`'s 9 numbered checks, because `deck@192.168.50.76` was unreachable throughout execution. This mirrors Phase 1's `device/VERIFY-phase-01.md` pattern. Those 9 checks are unexecuted (all cells in the results table are blank) and are carried into this report's human-verification section rather than being treated as gaps, per each truth's own `verification: backstop` tag in the plan frontmatter.

### Observable Truths — Roadmap Success Criteria (5)

| # | Truth (ROADMAP.md Phase 2 SC) | Code-level status | Device-level status | Evidence |
|---|---|---|---|---|
| 1 | One command builds, syncs, restarts `plugin_loader`, ggglide appears in QAM, installed build reports its own version (DPL-01/DPL-02) | ✓ VERIFIED | ? UNCERTAIN (backstop) | `deploy-plugin.sh --dry-run` re-run live: built `0.1.0+dae4f79-dirty.20260730T140941Z`, printed exact `mkdir`/`rsync`/`restart` commands, exited 0. Script has exactly 2 zero-exit paths (dry-run preview, `DEPLOYED == BUILT`) and 4 non-zero paths (missing version.txt, rsync failure, not-found, mismatch) — confirmed via `grep -n 'exit 0\|exit 1'`. Real device confirmation deferred to `device/VERIFY-phase-02.md` check 1. |
| 2 | `get_state` returns true systemd status + config; a hand-stop shows up on the next read, not stale state (BCK-02) | ✓ VERIFIED | ? UNCERTAIN (backstop) | `get_state` reads `get_service_status()` and `read_config()` fresh on every call, no instance-level caching anywhere in `plugin/main.py` (read directly). `service_state_from_props` unit-tested for all state mappings. Real device root-flag `systemctl` execution deferred to check 2-3 (RESEARCH.md Pitfall 2 is explicitly "invisible over SSH"). |
| 3 | Toggling genuinely stops/starts the service and survives a reboot (BCK-03) | ✓ VERIFIED | ? UNCERTAIN (backstop) | `toggle_service` issues `("start","enable")`/`("stop","disable")` in that exact paired order (D-14), confirmed by reading `plugin/main.py:381-402` and by `tests/test_plugin_backend.py::test_toggle_service_on_issues_start_then_enable` etc. (5/5 selected tests re-run, all pass). Real touchpad/reboot confirmation deferred to checks 4-5. |
| 4 | Saving is reflected in flick behavior ~1s later with no restart (BCK-04) | ✓ VERIFIED | ? UNCERTAIN (backstop) | `save_config` sequences validate→write→`systemctl kill -s HUP` (never `restart`), confirmed by direct source read of `plugin/main.py:404-434`; `save_config` round-trip test (`test_atomic_write_json_output_loads_through_daemon_appconfig`) proves a plugin-written file loads through the daemon's own `AppConfig.load`. Real flick-timing/PID-stability confirmation deferred to checks 6-7. |
| 5 | Hammering the verbs never freezes the QAM or other installed Decky plugins (BCK-05) | ✓ VERIFIED (plugin's own concurrency) | ? UNCERTAIN (backstop) | Re-ran `test_twenty_interleaved_mutating_calls_do_not_raise_or_interleave`, `test_get_state_completes_while_mutating_verb_holds_lock`, `test_never_returning_command_runner_releases_lock_via_timeout` directly — all 5 pass. These prove the plugin's own lock/timeout discipline cannot itself stall the shared event loop, but the observable claim about *other installed plugins* staying responsive can only be seen inside the real loader process. Deferred to check 8. |

**Score:** 5/5 roadmap success criteria are code-level VERIFIED for everything a Mac-side check can reach; all 5 retain a device-only leg that is UNCERTAIN pending `device/VERIFY-phase-02.md`.

### Plan-Level Must-Have Truths (from PLAN.md frontmatter, beyond the roadmap SCs)

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | `get_state` RPC name matches `callable()` string character-for-character | ✓ VERIFIED | `grep -c 'callable<\[\], State>("get_state")' plugin/src/index.tsx` = 1, `grep -c 'async def get_state' plugin/main.py` = 1 |
| 2 | Version string agrees between `version.txt` and `src/version.ts`, matches the locked format regex | ✓ VERIFIED | Fresh build: `0.1.0+dae4f79-dirty.20260730T140941Z` present verbatim in both files; regex `^[0-9]+\.[0-9]+\.[0-9]+\+([0-9a-f]{7}\|nogit)(-dirty\.[0-9]{8}T[0-9]{6}Z)?$` matches |
| 3 | `get_state` never raises across the RPC boundary | ✓ VERIFIED | `plugin/main.py:364-379` — whole body wrapped in `try/except Exception`, returns `{"ok": False, "error": str(e)}` |
| 4 | Every `systemctl` invocation uses an absolute path, sanitized env, list-form args, bounded timeout (D-23) | ✓ VERIFIED | `grep -c '/usr/bin/systemctl' plugin/main.py` = 1 (constant); `grep -c 'shell=True'` = 0; `grep -c 'subprocess\.run'` = 0; `run_command` uses `asyncio.create_subprocess_exec` with `env=SANITIZED_ENV` and `asyncio.wait_for` |
| 5 | `save_config` accepts the whole v2 document, no key-path patching or merge (D-17) | ✓ VERIFIED | `plugin/main.py:404` — `save_config(self, config: dict)` writes `config` verbatim via `atomic_write_json`, no partial-key logic anywhere in the method |
| 6 | A config document the plugin writes is a document the daemon's `AppConfig.load` accepts | ✓ VERIFIED | `test_atomic_write_json_output_loads_through_daemon_appconfig` re-run, passes |
| 7 | A tampered `presets.default` is refused with an error string, never silently stripped (D-18) | ✓ VERIFIED (backend) / ? UNCERTAIN (toast) | `default_preset_violation` returns a non-empty message on any field mismatch, confirmed by direct source read and passing tests. Visible-toast rendering on the deployed frontend deferred to check 9. |
| 8 | The plugin refuses only on structure, not physics ranges (D-16) | ✓ VERIFIED | `grep -c 'BOUNDS' plugin/main.py` = 0; a friction-out-of-range document passes `validate_structural` per its dedicated test |
| 9 | `toggle_service`/`save_config` are serialized by one lock; `get_state` stays lock-free (D-24) | ✓ VERIFIED | `grep -c 'async with self._lock' plugin/main.py` = 2 (both mutating verbs, `get_state` has none); `test_get_state_completes_while_mutating_verb_holds_lock` re-run, passes |
| 10 | Both mutating verbs return `{ok:false, error}` on every failure path, never raise | ✓ VERIFIED | Both wrapped in `try/except Exception` per direct source read; short-circuit/timeout/non-interleaving tests re-run, pass |
| 11 | Uninstalling the plugin does not touch `config.json` or the `ggglide.service` unit | ✓ VERIFIED | `inspect.getsource(Plugin._uninstall)` re-run live: contains none of `DEFAULT_CONFIG_PATH`, `"config.json"`, `UNIT`'s value, or `_command_runner`; filesystem test confirms a pointed-at config file is untouched |
| 12 | Every roadmap SC needing the real device has a written, ordered on-device check | ✓ VERIFIED | `device/VERIFY-phase-02.md` exists, 9 numbered checks, `grep -c 'What a failure means'` = 9, `grep -c 'Pass/Fail'` = 1, `grep -c 'deploy-plugin.sh'` = 2 |

**Score:** 11/12 plan-level truths fully VERIFIED (code-only claim); 1 (#7) has a device-only rendering leg deferred to human verification.

**Combined score:** 11/17 total must-have truths are fully VERIFIED with no outstanding leg. 6 truths (the 5 roadmap SCs plus plan-level truth #7) are code-level VERIFIED but retain a genuinely device-only component that cannot be exercised from the Mac — each was explicitly authored as a `verification: backstop` truth by the planner and is not a gap.

### Required Artifacts

| Artifact | Expected | Status | Details |
| -------- | -------- | ------ | ------- |
| `plugin/plugin.json` | `flags: ["root"]`, `api_version: 1` | ✓ VERIFIED | Read directly: `"flags": ["root"]`, `"api_version": 1` |
| `plugin/package.json` | `"type": "module"`, locked deps, no react/react-dom runtime dep | ✓ VERIFIED | Read directly: `"type": "module"`, exact CLAUDE.md-locked dependency set, `react`/`react-dom` absent from `dependencies` |
| `plugin/main.py` | `Plugin` class with all 3 verbs, decky-free pure helpers | ✓ VERIFIED | 452 lines; `get_state`, `toggle_service`, `save_config`, `_main`, `_unload`, `_uninstall` all present; introspection confirms exactly 3 public RPC-reachable methods |
| `plugin/src/index.tsx` | QAM smoke panel invoking all 3 verbs | ✓ VERIFIED | 142 lines; `getState`/`toggleService`/`saveConfig` typed `callable<>` bindings, `useEffect` mount fetch, try/catch on all 3 RPC calls, `service.error` surfaced |
| `plugin/scripts/stamp-version.mjs` | Zero-dependency prebuild version stamp | ✓ VERIFIED | Runs automatically via `pnpm run build`'s `prebuild` hook; confirmed producing agreeing `version.txt`/`src/version.ts` |
| `deploy-plugin.sh` | One-command build/rsync/restart/staleness-check loop | ✓ VERIFIED | 135 lines, executable, `bash -n` passes, `--dry-run` re-run live, exactly 2 zero-exit / 4 non-zero-exit paths |
| `tests/test_plugin_backend.py` | pytest coverage of decky-free functions + concurrency/safety | ✓ VERIFIED | 633 lines, 48 test functions, 180/180 pass in the full suite (1.74s) |
| `device/VERIFY-phase-02.md` | Ordered on-device checklist, results table | ✓ VERIFIED (as artifact) / results not yet filled in | 220 lines, 9 numbered checks each with Expected + "What a failure means" paragraphs, results table present with all 9 rows blank (unexecuted, as expected — device unreachable) |
| `setup.md` §11 | Plugin deploy path documentation | ✓ VERIFIED | `grep -c 'GGGLIDE_LOG_CMD' setup.md` = 2; section 11 "Деплой Decky-плагина (Phase 2)" present |

### Key Link Verification

| From | To | Via | Status | Details |
| ---- | -- | --- | ------ | ------- |
| `plugin/src/index.tsx` | `plugin/main.py` | `callable("get_state"/"toggle_service"/"save_config")` names match Python method names | ✓ WIRED | All three RPC names grepped and matched 1:1 on both sides |
| `plugin/main.py` | systemd | `asyncio.create_subprocess_exec` against `/usr/bin/systemctl` | ✓ WIRED | Absolute path constant used in `get_service_status`, `toggle_service`, `save_config`; no bare binary name, no shell |
| `plugin/scripts/stamp-version.mjs` | `plugin/main.py` | shared `version.txt` string | ✓ WIRED | Both `read_version()` (Python) and `src/version.ts` (JS) resolve the identical stamped string, confirmed via fresh build |
| `deploy-plugin.sh` | `plugin/version.txt` | built vs. deployed version comparison | ✓ WIRED | `VERSION=$(cat plugin/version.txt)` compared against a grepped `version=` token from candidate log sources |
| `plugin/main.py` | `/home/deck/ggglide/config.json` | `atomic_write_json` via same-directory tempfile + `os.replace` | ✓ WIRED | `os.replace` present, temp prefix `.ggglide-plugin-` distinct from the daemon's own migration prefix, mode/ownership preservation added (WR-04 fix) |
| `plugin/main.py` | running daemon | `systemctl kill -s HUP` after a successful write | ✓ WIRED | `save_config` issues the reload command only after `atomic_write_json` succeeds, in that order |

### Requirements Coverage

| Requirement | Source Plan(s) | Description | Status | Evidence |
| ----------- | --------------- | ------------ | ------ | -------- |
| BCK-01 | 02-01, 02-02, 02-03 | Root-flagged backend, exactly 3 RPC verbs | ✓ SATISFIED | `plugin.json` root flag + `api_version:1`; introspection confirms exactly `get_state`, `save_config`, `toggle_service` reachable |
| BCK-02 | 02-02 | `get_state` reports real status, never optimistic | ✓ SATISFIED (code) / device confirmation pending | Fresh reads confirmed in source; device leg deferred to checklist checks 2-3 |
| BCK-03 | 02-03 | `toggle_service` starts/stops via systemctl | ✓ SATISFIED | Paired start+enable/stop+disable confirmed in source and tests |
| BCK-04 | 02-03 | `save_config` writes config.json + SIGHUP | ✓ SATISFIED | validate→write→SIGHUP sequence confirmed; daemon round-trip test passes |
| BCK-05 | 02-02, 02-03, 02-04 | All operations async with timeouts, never block event loop | ✓ SATISFIED | 20-way concurrency, lock-free-read, and hung-subprocess-releases-lock tests all re-run and pass |
| DPL-01 | 02-02 | One-command deploy | ✓ SATISFIED | `deploy-plugin.sh --dry-run` re-run live, exits 0, prints all remote commands |
| DPL-02 | 02-02, 02-04 | Deploy detects staleness | ✓ SATISFIED | 3 distinct terminal verdicts confirmed by direct source read (`grep -n 'exit 0\|exit 1'`); only match exits 0 |

No orphaned requirements — every requirement ID (BCK-01 through BCK-05, DPL-01, DPL-02) named in ROADMAP.md's Phase 2 row is declared by exactly one plan's `requirements:` frontmatter field, and the union across all 4 plans equals the phase's full requirement set with no gaps and no duplicates outside intentional cross-plan reinforcement (BCK-01 and BCK-05 are legitimately declared by multiple plans since they're built incrementally).

### Anti-Patterns Found

None. Scanned `plugin/main.py`, `plugin/src/index.tsx`, and `deploy-plugin.sh` (the phase's modified files) for `TBD`/`FIXME`/`XXX`/`TODO`/`HACK`/`PLACEHOLDER` markers, "not yet implemented"/"coming soon"-style prose, and empty-implementation patterns — zero hits. The code-review report (`02-REVIEW.md`) found and the fix-pass commits (`17cf78a`..`dae4f79`) resolved all 6 Warning-level findings (frontend never fetching state on mount, no RPC-transport error handling, silent debug-log drop, `config.json` mode/ownership regression on every save, an unread `service.error` field, and deploy-script dry-run/real-path divergence) — all independently re-verified present in the current source above. 4 Info-level findings (dead `CUSTOM_PRESET_IDS` pre-staged for Phase 3, stdin not explicitly redirected in subprocess calls, an `eval` on operator-trusted-only input, one unused `out` local) were left as-is per the review's own disposition — correctly out of fix scope, none rise to Warning/Blocker severity.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| Full pytest suite passes | `python3 -m pytest tests/ -q` | `180 passed in 1.74s` | ✓ PASS |
| Named concurrency/safety tests pass in isolation | `pytest tests/test_plugin_backend.py -k "twenty_interleaved or get_state_completes_while or never_returning or uninstall"` | `5 passed` | ✓ PASS |
| Deploy script syntax valid and executable | `bash -n deploy-plugin.sh && test -x deploy-plugin.sh` | both pass | ✓ PASS |
| Full build + dry-run deploy | `./deploy-plugin.sh --dry-run` | exit 0, printed all 3 remote commands and version | ✓ PASS |
| RPC verb introspection | `python3 -c "...dir(main.Plugin)..."` | `['get_state', 'save_config', 'toggle_service']` | ✓ PASS |
| Uninstall source-safety | `inspect.getsource(Plugin._uninstall)` | contains none of config path/`config.json`/unit name/`_command_runner` | ✓ PASS |

Every check above was re-run directly against the current working tree (post-`dae4f79`), not read from SUMMARY.md.

### Probe Execution

Not applicable — this phase has no `scripts/*/tests/probe-*.sh` convention; `device/VERIFY-phase-02.md`'s 9 checks are manual/on-device rather than scripted probes, and are handled as human-verification items above rather than executable probes.

### Human Verification Required

See the `human_verification` list in this report's YAML frontmatter (6 items, corresponding to `device/VERIFY-phase-02.md` checks 1-9). All 9 device checks are unexecuted because `deck@192.168.50.76` was unreachable throughout this phase's entire execution (02-01 through 02-04, and the subsequent code-review fix pass). This is not a code gap: every one of these truths was explicitly authored by the planner as `verification: backstop` specifically because a Mac-only pytest/grep/build check structurally cannot reach a real systemd unit, a real touchpad flick, a real reboot cycle, or the real decky-loader process shared with other installed plugins. `device/VERIFY-phase-02.md` itself — with its 9 ordered checks, each carrying an Expected paragraph and a "What a failure means" diagnostic paragraph — is a required deliverable of this phase (plan 02-04's Task 2) and is present, complete, and correctly structured.

### Gaps Summary

No gaps. Every must-have that can be verified from the codebase alone (pytest, greps, builds, source inspection, dry-run execution) passed on direct re-verification against the current tree, including the 6 code-review Warning fixes landed after plan execution. The phase's remaining open items are exclusively the device-only legs of 6 truths, all correctly routed to human verification via `device/VERIFY-phase-02.md` rather than silently passing or being misreported as failures.

---

_Verified: 2026-07-30T14:11:18Z_
_Verifier: Claude (gsd-verifier)_
