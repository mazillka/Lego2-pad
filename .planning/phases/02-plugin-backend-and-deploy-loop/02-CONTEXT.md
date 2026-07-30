# Phase 2: Plugin backend and deploy loop - Context

**Gathered:** 2026-07-30
**Status:** Ready for planning

<domain>
## Phase Boundary

A root-flagged ggglide Decky plugin installs on the device with one command, and its three RPC verbs (`get_state`, `toggle_service`, `save_config`) drive the real daemon — verified through the deployed plugin, not over SSH. Requirements: BCK-01..05, DPL-01..02. Frontend UI is Phase 3 — this phase needs only enough frontend to prove the backend verbs work from the deployed plugin (a minimal panel or callable smoke-test surface). The daemon itself is not modified in this phase; its config.json + SIGHUP contract (Phase 1, D-08/D-09/D-10) is the API this plugin builds against.

</domain>

<decisions>
## Implementation Decisions

### RPC contract (the three verbs)
- **D-11:** `get_state` returns everything in one call: `{ok, version, service: {active, enabled, pid}, config: <full v2 doc>}` — single round-trip for the QAM panel to render.
- **D-12:** Systemd status is read by parsing `systemctl show ggglide -p ActiveState,SubState,UnitFileState,MainPID` (machine-readable, one call, absolute path). Real state, never optimistic (BCK-02).
- **D-13:** Verbs never raise across RPC: every verb returns `{ok: true, ...}` or `{ok: false, error: "<human string>"}` — the frontend toasts the error string.
- **D-14:** `toggle_service` does `start`+`enable` / `stop`+`disable` together so the chosen state survives a reboot (roadmap success criterion 3).

### save_config semantics
- **D-15:** Write mechanics mirror the daemon: same-directory tempfile + `os.replace`, then SIGHUP via `/usr/bin/systemctl kill -s HUP ggglide` (no PID bookkeeping needed as root).
- **D-16:** Plugin stays thin on validation: structural checks only (valid JSON shape, known preset ids); the daemon remains the authority — its all-or-nothing reload rejects bad values and the next `get_state` shows the truth (per ARCHITECTURE.md daemon-is-authority principle).
- **D-17:** `save_config` takes the **full v2 config document** — frontend edits the copy it got from `get_state` and sends it back whole. No key-path patching, no merge ambiguity.
- **D-18:** `default` preset immutability is enforced in the backend: incoming `presets.default` differing from the canonical constant is **refused with an error string** (toastable), never silently stripped (feeds FRT-03's "refused rather than silently accepted").

### Deploy loop & staleness
- **D-19:** New `deploy-plugin.sh` beside the existing daemon `deploy.sh` (which stays untouched): `pnpm install && pnpm run build` → rsync the built plugin (dist/, main.py, plugin.json, package.json, version stamp) to `deck@192.168.50.76:homebrew/plugins/ggglide/` → restart `plugin_loader`.
- **D-20:** Version stamping is automatic: `package.json` version + git short SHA (e.g. `0.1.0+abc1234`), injected into the JS bundle at build AND written to a `version.txt` the Python backend reads. `get_state` reports it; backend logs it at load (DPL-02).
- **D-21:** plugin_loader restart via `ssh -t` + `sudo systemctl restart plugin_loader` — interactive sudo password matches the existing deploy.sh pattern; no sudoers modifications on the device.
- **D-22:** Staleness check is built into the deploy script: after restart it greps the device's Decky/plugin log over ssh for the freshly-stamped version line and prints DEPLOYED vs BUILT — a mismatch means stale (CEF cache / loader didn't reload), so "not deployed" is never mistaken for "not working".

### Root backend & async conventions
- **D-23:** All subprocess calls use `asyncio.create_subprocess_exec` with **absolute paths** (`/usr/bin/systemctl`), a sanitized minimal `env`, and `asyncio.wait_for` timeouts (~5s) — addresses the documented root-flag environment blocker (Decky loader issues #756/#392). Never `shell=True`.
- **D-24:** One `asyncio.Lock` serializes the mutating verbs (`toggle_service`, `save_config`) so hammered toggles/saves cannot interleave writes; `get_state` stays lock-free (BCK-05 hammer criterion).
- **D-25:** Config path is the hardcoded constant `/home/deck/ggglide/config.json` (matches daemon + existing deploy), with an env-var override for tests on the Mac.
- **D-26:** Backend is Mac-testable: pure logic (config read/validate, version parse, `systemctl show` output parse, default-preset comparison) lives in functions importable without the `decky` module; only the thin `Plugin` class touches decky. pytest covers the pure parts per the existing tests/ conventions.

### Claude's Discretion
- Exact minimal frontend surface for this phase (enough to invoke the three verbs from the deployed plugin and see results — Phase 3 builds the real panel).
- rsync exclude list / exact file set shipped to the device.
- Log line formats and log levels (must include the version-at-load line per D-20/D-22).
- How version.txt is generated (build script step vs rollup plugin) as long as JS and Python report the same string.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

- `.claude/CLAUDE.md` — Technology Stack section is LOCKED: `@decky/api ^1.1.3` + `@decky/ui ^4.11.0` (`api_version: 1`, `package.json` `"type": "module"`), `@decky/rollup`, pnpm v9, `"flags": ["root"]` (NOT `"_root"`), no react/react-dom runtime deps, stdlib-only Python backend, `callable<>` pattern, `toaster.toast` for errors, no events plumbing.
- `.planning/research/ARCHITECTURE.md` — daemon-is-authority principle: daemon validates config, plugin's copy is UX convenience only.
- `.planning/research/PITFALLS.md` — reload/deploy pitfalls (CEF cache staleness, plugin_loader restart needs).
- `src/ggglide/glide.py` — Phase 1's `AppConfig`/`Preset`/`DEFAULT_PRESET`/`PRESET_IDS`/`BOUNDS` and the migration/validation contract the plugin's structural checks must agree with.
- `device/ggglide.service` — the systemd unit `toggle_service` manages.
- `deploy.sh` — the existing daemon deploy pattern `deploy-plugin.sh` mirrors (rsync/ssh style, GLIDE_HOST env var; device host is deck@192.168.50.76).
- `.planning/phases/01-daemon-config-foundation/01-CONTEXT.md` — Phase 1 decisions D-01..D-10 (config v2 schema, reload semantics).

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/ggglide/glide.py` exposes `DEFAULT_PRESET`, `PRESET_IDS`, `BOUNDS`, and the v2 document shape — the plugin backend's structural validation and default-immutability check compare against these (duplicated as data, not imported, since the plugin ships as a separate directory tree; keep the constants in sync via a test that reads both).
- `deploy.sh` — established rsync/ssh deploy idiom (env-var host override, `ssh -t` for sudo) to mirror in `deploy-plugin.sh`.
- `tests/` layout with pytest.ini — plugin backend pure-logic tests follow the same conventions (a `plugin/` test file or `tests/test_plugin_backend.py`).

### Established Patterns
- Atomic config write: same-directory `tempfile.mkstemp` + `os.replace` (implemented twice in glide.py — migration backup and config write; reuse the same idiom in the plugin backend).
- Frozen-dataclass immutability and lock-free single-writer patterns in the daemon; the plugin backend is a separate asyncio world — use asyncio primitives there, never threading.
- Stdlib-only Python everywhere; the `decky` module is injected by the loader at runtime (not pip-installable) — code must import it lazily/guarded so pure logic stays testable.

### Integration Points
- Daemon contract: write `/home/deck/ggglide/config.json` (v2 schema) + `systemctl kill -s HUP ggglide` → daemon reloads all-or-nothing (D-08), applies on next flick (D-10). Stopping/starting via `systemctl start/stop/enable/disable ggglide`.
- Decky Loader v3.2.8-pre1 on the device: plugin dir `~/homebrew/plugins/ggglide`, loader restart via `sudo systemctl restart plugin_loader`.
- New top-level `plugin/` directory in this repo: `plugin.json`, `package.json`, `main.py`, `src/index.tsx`, `rollup.config.js` per the decky-plugin-template shapes documented in CLAUDE.md.

</code_context>

<specifics>
## Specific Ideas

- "Verified through the deployed plugin, not over SSH" — every backend success criterion must be demonstrable from the QAM side; SSH is for deployment and log inspection only.
- Version reporting exists specifically because deploy staleness masked failures before — treat DEPLOYED≠BUILT as a first-class failure mode, not an edge case.
- The plugin is a thin remote: no plugin↔daemon socket, no state cache — config.json + SIGHUP + systemctl is the entire contract (PROJECT constraint).

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 2-Plugin backend and deploy loop*
*Context gathered: 2026-07-30*
