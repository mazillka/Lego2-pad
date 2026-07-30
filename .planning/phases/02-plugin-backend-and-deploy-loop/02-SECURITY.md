---
phase: 02
slug: plugin-backend-and-deploy-loop
status: verified
threats_open: 0
asvs_level: 1
created: 2026-07-30
---

# Phase 02 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| QAM frontend → root backend | Decky RPC (`callable`) from Steam's CEF into the root-flagged plugin process | Config documents (physics values), toggle booleans |
| root backend → systemd | `systemctl` subprocess for start/stop/enable/disable/status | Fixed unit name, fixed verb tuples only |
| root backend → config.json | Atomic write consumed by the root daemon via SIGHUP | Validated v2 config document |
| Mac → device | rsync/ssh deploy of built plugin + `plugin_loader` restart | Built JS bundle, main.py, version stamp |

---

## Threat Register

Register authored at plan time across plans 02-01..02-04. Mitigations verified against source (repo + deployed copy byte-checked earlier this session), the 208-test suite, and live on-device evidence in 02-UAT.md (2026-07-30).

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-02-SC | Tampering | npm installs (@decky/ui, rollup, typescript…) | high | mitigate | Blocking human legitimacy checkpoint completed in plan 02-01 (user approval recorded in 02-01-SUMMARY.md); pnpm lockfile pins tree | closed |
| T-02-01-01 | Tampering | transitive dependency graph | medium | accept | Lockfile-pinned; deep transitive audit out of scope (single-user, non-published, ASVS L1) | closed |
| T-02-02-01 | Tampering | `run_command`/`get_service_status` argv | high | mitigate | List-form `create_subprocess_exec`, absolute `/usr/bin/systemctl`, fixed `UNIT`, `SANITIZED_ENV` (main.py:65-67,324-326); zero shell invocations (grep-verified) | closed |
| T-02-02-02 | EoP | config path resolution | high | mitigate | Module constant + one-time env override in `_main`; never derived from RPC args | closed |
| T-02-02-03 | DoS | subprocess hang | medium | mitigate | `asyncio.wait_for` 5s + `proc.kill()` + await wait (main.py:331-333,373); QAM survived hammering live (UAT test 5) | closed |
| T-02-02-04 | Spoofing | deploy staleness verdict | medium | mitigate | Version stamp from package.json+git SHA; unlocatable version exits non-zero; two live DEPLOYED==BUILT verdicts with distinct stamps (UAT test 1) | closed |
| T-02-02-05 | Info Disclosure | CEF remote debugging port 8081 | low | accept | Dev-only affordance, single-user LAN device; noted in setup.md | closed |
| T-02-03-01 | Tampering | `save_config` argument handling | high | mitigate | `validate_structural` before any write (main.py:447); write target is stored constant | closed |
| T-02-03-02 | EoP | `default_preset_violation` | medium | mitigate | Differing `presets.default` aborts whole save with error; live-proven on device with exact refusal string (UAT test 6) | closed |
| T-02-03-03 | Tampering | `toggle_service` argv | high | mitigate | Fixed literal verb tuples `("start","enable")`/`("stop","disable")` (main.py:424); boolean never contributes a string | closed |
| T-02-03-04 | DoS | concurrent mutating verbs | medium | mitigate | Shared `asyncio.Lock` serializes mutations; `get_state` lock-free (D-24); concurrency tests + live hammering (UAT test 5) | closed |
| T-02-03-05 | Tampering | partial config write | medium | mitigate | Same-dir mkstemp + `os.replace` + cleanup-on-exception; since 01-05 also preserves ownership/mode (G-01-5, live-verified deck:deck 0644 after root save) | closed |
| T-02-03-06 | Repudiation | silently weakened validation | medium | mitigate | Daemon's `AppConfig.load` independently re-validates on reload; round-trip test pins format agreement | closed |
| T-02-04-01 | Tampering | `Plugin._uninstall` | high | mitigate | Single-log-line no-op (main.py:480-483); source-inspection test + filesystem assertion | closed |
| T-02-04-02 | DoS | shared decky-loader event loop | high | mitigate | Timeout releases lock (never-returning-runner test); 20-interleaved-call test; live QAM responsive under hammering (UAT test 5) | closed |
| T-02-04-03 | DoS | lock starvation of reads | medium | mitigate | `get_state` completes while mutation holds lock (test-pinned, D-24) | closed |
| T-02-04-04 | Info Disclosure | CEF remote debugging port 8081 | low | accept | Same as T-02-02-05 | closed |

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-02-1 | T-02-01-01 | Lockfile-pinned transitive tree; single-user non-published plugin, ASVS L1 | plan-time register (owner) | 2026-07-30 |
| R-02-2 | T-02-02-05 / T-02-04-04 | CEF debug port is a documented dev-only affordance on a single-user LAN device | plan-time register (owner) | 2026-07-30 |

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-07-30 | 17 | 17 | 0 | secure-phase L1 (orchestrator source verification + 208-test suite + live device UAT evidence) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-07-30
