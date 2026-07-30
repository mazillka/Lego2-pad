---
phase: 03
slug: qam-control-panel
status: verified
threats_open: 0
asvs_level: 1
created: 2026-07-30
---

# Phase 03 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Panel UI → root backend | All writes flow through `save_config`/`toggle_service` RPC; frontend builders are convenience, backend re-validates everything | Full config documents |
| Operator strings → React render | Preset labels / backend error strings rendered in dropdowns and toasts | Untrusted operator-editable text |

---

## Threat Register

Register authored at plan time across plans 03-01..03-04. Mitigations verified against source, the 38-test frontend suite, the clean 3-iteration code review (03-REVIEW.md), and 14/14 live device checks (03-UAT.md, 2026-07-30).

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-03-01 | Tampering | builders → `save_config` | medium | mitigate | Full-document deep-copy discipline; backend `validate_structural` + `default_preset_violation` sole authority (main.py unmodified); live-proven by the custom9 refusal (UAT test 13) | closed |
| T-03-02 | Info Disclosure | toast/error row shows backend strings | low | accept | Only diagnostic channel on-device; single owner with root already | closed |
| T-03-03 | Tampering | operator-editable labels/errors in panel | low | mitigate | React text nodes only, no raw-HTML prop (grep-asserted) | closed |
| T-03-04 | DoS | save volume against root backend | medium | mitigate | One shared 300ms debouncer for all seven controls; live-proven 1 write per settle, burst coalesced to 1 (UAT test 3); backend lock + timeout second layer | closed |
| T-03-05 | Tampering | `withCopyToSlot` | medium | mitigate | Merge-not-replace, `CustomPresetId` type excludes immutable id; label preservation live-proven (UAT test 9) | closed |
| T-03-06 | Tampering | dropdown option handling | medium | mitigate | Option data from fixed `PRESET_IDS` tuple; backend re-validates (live-proven refusal path) | closed |
| T-03-07 | Info Disclosure | labels/errors as option/toast text | low | accept | Owner's own data; stock Steam truncation | closed |
| T-03-08 | Tampering | `withModePreset` → ModeWatcher | medium | mitigate | Fixed tuple + single null-translation point; backend and daemon both re-check; live-proven (UAT test 11: correct ids + JSON null on disk) | closed |
| T-03-09 | Tampering | Advanced writes | low | mitigate | Identical path to main sliders, no new write mechanism (UAT test 12) | closed |
| T-03-10 | DoS | Advanced in debounce group | low | mitigate | Shared single timer (single-instance grep); reveal produces zero RPCs (UAT test 12: 21s silent gap) | closed |
| T-03-11 | Tampering | commands in device/VERIFY-phase-03.md | medium | mitigate | Commands copied from existing proven scripts; no destructive commands; checklist executed live this session without incident | closed |
| T-03-12 | Repudiation | phase verification record | medium | mitigate | Mac-proven vs device-pending separation enforced; all 14 device checks now executed and recorded in 03-UAT.md with evidence | closed |
| T-03-13 | Info Disclosure | LAN address/user in docs | low | accept | Already present throughout repo; private single-owner repo | closed |
| T-03-SC | Tampering | npm dependency surface | high | mitigate | Zero new packages phase-wide; 03-04's drift gate asserted package.json dependency blocks + lockfile unchanged; post-phase editableValue fix (06ec134) also dependency-free | closed |

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-03-1 | T-03-02/07 | Backend/operator strings shown to the single owner-operator; only diagnostic channel | plan-time register (owner) | 2026-07-30 |
| R-03-2 | T-03-13 | LAN details already repo-wide; private repo | plan-time register (owner) | 2026-07-30 |

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-07-30 | 14 | 14 | 0 | secure-phase L1 (source verification + 38-test suite + clean code review + 14/14 live device UAT) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-07-30
