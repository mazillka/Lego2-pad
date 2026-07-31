---
phase: 01
slug: daemon-config-foundation
status: verified
threats_open: 0
asvs_level: 1
created: 2026-07-30
---

# Phase 01 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| deck user → root daemon | Unprivileged `deck` user writes `/home/deck/ggglide/config.json`; root daemon consumes it (SIGHUP reload) | Touchpad physics tuning values only — no credentials, tokens, or personal data |
| signal handler → daemon threads | Async SIGHUP handler swaps config held by `ConfigHolder`, read by `Glider`/`read_loop`/`ModeWatcher` | In-memory `AppConfig` reference |
| /proc probe → mode selection | `ModeWatcher` scans `/proc` for gamescope to pick the per-mode preset | Process names (local, read-only) |

---

## Threat Register

Register authored at plan time across plans 01-01..01-05. All mitigations verified against source and the passing test suite (208 tests) on 2026-07-30; SIGHUP semantics, in-flight-glide survival, mode auto-switching, and migration additionally proven live on the device (01-UAT.md).

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-01-01 | Tampering | `AppConfig.load` reading config.json | high | mitigate | Load errors propagate; `_on_sighup` try/except logs and returns without `holder.set` — prior config survives (glide.py:498-505; device-verified) | closed |
| T-01-02 | DoS | SIGHUP handler | high | mitigate | Handler body fully guarded by try/except, no re-raise (glide.py:499-503) | closed |
| T-01-03 | DoS | SIGHUP default disposition | high | mitigate | `signal.signal(SIGHUP, _on_sighup)` registered in main before read loop (glide.py:507); PID stability device-verified (UAT test 1) | closed |
| T-01-04 | DoS | `glide_steps` loop | medium | mitigate | `MAX_TICKS = 2000` unconditional bound (physics.py:7,63) | closed |
| T-01-05 | DoS | `ConfigHolder` from signal handler | high | mitigate | Lock-free holder, plain attribute reads/writes; structural test | closed |
| T-01-06 | Tampering | in-flight glide parameters | medium | mitigate | `start_glide` snapshots preset+tick; device-verified (UAT test 2, 10 mid-glide reloads) | closed |
| T-01-07 | Info Disclosure | config logged to journal | low | accept | Physics values only; single-owner device | closed |
| T-01-08 | Tampering | `AppConfig.load` value handling | high | mitigate | Range-check vs BOUNDS; whole-document rejection (D-08) | closed |
| T-01-09 | DoS | pathological physics values | medium | mitigate | BOUNDS ends + MAX_TICKS backstop | closed |
| T-01-10 | DoS | invalid config at boot | high | mitigate | `load_or_default` logs and falls back — no crash-restart loop | closed |
| T-01-11 | Tampering | on-disk `presets.default` | medium | mitigate | Reserved id resolves to `DEFAULT_PRESET` constant; on-disk value never read | closed |
| T-01-12 | EoP | deck-writable config consumed by root | medium | mitigate | Only enumerated numeric fields + fixed preset ids honored; values never used as path/command/format string; residual accepted (single-owner) | closed |
| T-01-13 | Spoofing | crafted `active_preset` id | medium | mitigate | `PRESET_IDS` membership checks before any index (glide.py:350,357) | closed |
| T-01-14 | Tampering | migration rewriting config.json | high | mitigate | Backup-first: `.v1.bak` durably replaced before v2 write; content-compare test; device-verified (UAT test 5) | closed |
| T-01-15 | Tampering | interrupted write during migration | high | mitigate | Same-dir tempfile + `os.replace` atomicity for both writes | closed |
| T-01-16 | DoS | corrupt v1 file at start | medium | mitigate | Parse before write; abort touches nothing; no-backup-produced test | closed |
| T-01-17 | Tampering | future schema version | medium | mitigate | version ∉ {1,2} is strict ValueError, never best-effort migration | closed |
| T-01-18 | Repudiation | silent config rewrite | low | mitigate | Migration logs backup path (device journal confirmed 2026-07-30 18:41) | closed |
| T-01-19 | Tampering | concurrent ConfigHolder writes | high | mitigate | Single-writer-per-attribute; watcher uses only `set_mode_preset` (glide.py:670) | closed |
| T-01-20 | Tampering | tracker destroyed mid-gesture | medium | mitigate | Rebuild idle-gated on `is_touching`; helper tests | closed |
| T-01-21 | Spoofing | process named gamescope fooling probe | low | accept | Single-owner device; no capability gained | closed |
| T-01-22 | DoS | extra polling thread | low | accept | One 2s /proc scan; cadence production-proven | closed |
| T-01-23 | DoS | auto-switch inoperative at default config | medium | mitigate | ModeWatcher starts unconditionally; automated guard test; device-verified (UAT test 4) | closed |
| T-01-24 | Info Disclosure | `_apply_target_perms` (01-05, both modules) | low | mitigate | Preserves existing mode (0600 stays 0600, not widened); explicit tests | closed |
| T-01-25 | EoP | root chown of new file to parent-dir uid | low | accept | Hands file to owner of the deck-owned directory; single-owner, fixed path | closed |
| T-01-26 | Tampering | symlink at config path during stat-then-replace | low | accept | `os.replace` replaces the link itself; fixed path under deck-owned dir; pre-existing behavior | closed |
| T-01-SC | Tampering | supply chain | low | accept | Zero third-party packages — stdlib only per CLAUDE.md no-pip constraint | closed |

*Note: plan 01-05's register reused ids T-01-01..03; renumbered here as T-01-24..26 to keep ids unique phase-wide.*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-01-1 | T-01-07 | Journal shows physics values only — no secrets on a single-owner device | plan-time register (owner) | 2026-07-30 |
| R-01-2 | T-01-12 | Residual after validation bounding: config author is the device owner | plan-time register (owner) | 2026-07-30 |
| R-01-3 | T-01-21 | Process-name spoofing grants nothing the local user lacks | plan-time register (owner) | 2026-07-30 |
| R-01-4 | T-01-22 | One extra 2s /proc scan — negligible | plan-time register (owner) | 2026-07-30 |
| R-01-5 | T-01-25/26 | Root-context perms handling scoped to deck-owned fixed path | plan-time register (owner) | 2026-07-30 |
| R-01-6 | T-01-SC | stdlib-only, no packages to audit | plan-time register (owner) | 2026-07-30 |

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-07-30 | 27 | 27 | 0 | secure-phase L1 (orchestrator source verification + 208-test suite + live device evidence) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-07-30
