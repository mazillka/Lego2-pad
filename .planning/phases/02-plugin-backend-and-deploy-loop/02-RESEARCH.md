# Phase 2: Plugin backend and deploy loop - Research

**Researched:** 2026-07-30
**Domain:** Decky Loader root-flagged plugin backend (Python) + minimal `@decky/api`/`@decky/ui` frontend smoke surface + Mac→SteamOS build/deploy loop
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**RPC contract (the three verbs)**
- **D-11:** `get_state` returns everything in one call: `{ok, version, service: {active, enabled, pid}, config: <full v2 doc>}` — single round-trip for the QAM panel to render.
- **D-12:** Systemd status is read by parsing `systemctl show ggglide -p ActiveState,SubState,UnitFileState,MainPID` (machine-readable, one call, absolute path). Real state, never optimistic (BCK-02).
- **D-13:** Verbs never raise across RPC: every verb returns `{ok: true, ...}` or `{ok: false, error: "<human string>"}` — the frontend toasts the error string.
- **D-14:** `toggle_service` does `start`+`enable` / `stop`+`disable` together so the chosen state survives a reboot (roadmap success criterion 3).

**save_config semantics**
- **D-15:** Write mechanics mirror the daemon: same-directory tempfile + `os.replace`, then SIGHUP via `/usr/bin/systemctl kill -s HUP ggglide` (no PID bookkeeping needed as root).
- **D-16:** Plugin stays thin on validation: structural checks only (valid JSON shape, known preset ids); the daemon remains the authority — its all-or-nothing reload rejects bad values and the next `get_state` shows the truth (per ARCHITECTURE.md daemon-is-authority principle).
- **D-17:** `save_config` takes the **full v2 config document** — frontend edits the copy it got from `get_state` and sends it back whole. No key-path patching, no merge ambiguity.
- **D-18:** `default` preset immutability is enforced in the backend: incoming `presets.default` differing from the canonical constant is **refused with an error string** (toastable), never silently stripped (feeds FRT-03's "refused rather than silently accepted").

**Deploy loop & staleness**
- **D-19:** New `deploy-plugin.sh` beside the existing daemon `deploy.sh` (which stays untouched): `pnpm install && pnpm run build` → rsync the built plugin (dist/, main.py, plugin.json, package.json, version stamp) to `deck@192.168.50.76:homebrew/plugins/ggglide/` → restart `plugin_loader`.
- **D-20:** Version stamping is automatic: `package.json` version + git short SHA (e.g. `0.1.0+abc1234`), injected into the JS bundle at build AND written to a `version.txt` the Python backend reads. `get_state` reports it; backend logs it at load (DPL-02).
- **D-21:** plugin_loader restart via `ssh -t` + `sudo systemctl restart plugin_loader` — interactive sudo password matches the existing deploy.sh pattern; no sudoers modifications on the device.
- **D-22:** Staleness check is built into the deploy script: after restart it greps the device's Decky/plugin log over ssh for the freshly-stamped version line and prints DEPLOYED vs BUILT — a mismatch means stale (CEF cache / loader didn't reload), so "not deployed" is never mistaken for "not working".

**Root backend & async conventions**
- **D-23:** All subprocess calls use `asyncio.create_subprocess_exec` with **absolute paths** (`/usr/bin/systemctl`), a sanitized minimal `env`, and `asyncio.wait_for` timeouts (~5s) — addresses the documented root-flag environment blocker (Decky loader issues #756/#392). Never `shell=True`.
- **D-24:** One `asyncio.Lock` serializes the mutating verbs (`toggle_service`, `save_config`) so hammered toggles/saves cannot interleave writes; `get_state` stays lock-free (BCK-05 hammer criterion).
- **D-25:** Config path is the hardcoded constant `/home/deck/ggglide/config.json` (matches daemon + existing deploy), with an env-var override for tests on the Mac.
- **D-26:** Backend is Mac-testable: pure logic (config read/validate, version parse, `systemctl show` output parse, default-preset comparison) lives in functions importable without the `decky` module; only the thin `Plugin` class touches decky. pytest covers the pure parts per the existing tests/ conventions.

### Claude's Discretion
- Exact minimal frontend surface for this phase (enough to invoke the three verbs from the deployed plugin and see results — Phase 3 builds the real panel).
- rsync exclude list / exact file set shipped to the device.
- Log line formats and log levels (must include the version-at-load line per D-20/D-22).
- How version.txt is generated (build script step vs rollup plugin) as long as JS and Python report the same string.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

## Summary

This phase builds the thin, root-privileged controller that turns the Phase 1 daemon's `config.json` + SIGHUP contract into three RPC verbs (`get_state`, `toggle_service`, `save_config`) callable from Decky's Quick Access Menu, plus the one-command build/deploy/restart loop that proves it on real hardware. The technology choices are **already locked** by `.claude/CLAUDE.md`'s Technology Stack section — `@decky/api ^1.1.3` + `@decky/ui ^4.11.0` with `api_version: 1` + `package.json` `"type": "module"`, `@decky/rollup` as the bundler preset, pnpm v9, `"flags": ["root"]` (not `"_root"`), and a stdlib-only Python backend. This research does not re-derive that stack; it confirms current registry versions, audits package legitimacy, and fills in the phase-specific mechanics CONTEXT.md's decisions (D-11..D-26) assume: `systemctl show -p ...` output parsing, `asyncio.Lock` serialization of mutating verbs, the version-stamping build step, and the deploy script's staleness check.

The critical architectural property (from `.planning/research/ARCHITECTURE.md`, already HIGH confidence) is that **the plugin is a leaf, not a hub** — it never talks to the daemon directly, only through `systemctl` (process control) and the shared `config.json` file (data), and the daemon remains the config-validation authority. This phase's backend must stay a thin, stdlib-only wrapper: three async methods, one lock, absolute binary paths, sanitized subprocess environments, and no logic duplicated beyond fast-fail structural checks.

**Primary recommendation:** Build `plugin/main.py` as a single `Plugin` class with `get_state`/`toggle_service`/`save_config` using `asyncio.create_subprocess_exec` (absolute paths, explicit `env`, `asyncio.wait_for` timeouts) guarded by one `asyncio.Lock` for the two mutating verbs; extend `deploy.sh`'s proven rsync/ssh idiom into a new `deploy-plugin.sh` that builds with pnpm/rollup, rsyncs a curated file list, restarts `plugin_loader`, and greps the device log for a version string to detect BUILT≠DEPLOYED staleness before declaring success.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| RPC verb routing (`get_state`/`toggle_service`/`save_config`) | API/Backend (`plugin/main.py`, root) | — | decky-loader's WS RPC layer dispatches frontend `call()`/`callable()` invocations straight to matching `Plugin` methods; there is no separate API-gateway tier in this architecture |
| Systemd service control | API/Backend (root subprocess) | Database/Storage (systemd unit state itself) | Only a root process can `start`/`stop`/`enable`/`disable`/`kill -s HUP` the daemon's unit; the plugin backend is the sole owner of this responsibility in this phase |
| Config persistence (`config.json`) | Database/Storage (the file) | API/Backend (writer) | The file is the source of truth on disk; the plugin backend writes it with the same atomic tempfile+`os.replace` idiom the daemon already uses, but never becomes the *validation* authority — that stays with the daemon (Anti-Pattern 1 in ARCHITECTURE.md) |
| Physics validation / schema authority | Database/Storage tier's owner — the daemon process, not the plugin | API/Backend (fast-fail structural checks only) | D-16: the plugin does structural checks (shape, known preset ids); the daemon's `AppConfig.load()` is the actual all-or-nothing authority (D-08) |
| Version reporting / deploy staleness detection | Browser/Client (frontend console log) + API/Backend (`get_state`'s version field, startup log line) | CDN/Static (no CDN tier in this architecture) | Both tiers independently report the same stamped string so a mismatch between built and deployed/logged versions is visible without SSH |
| Minimal frontend smoke surface | Browser/Client (`src/index.tsx`, CEF-rendered React panel) | — | Frontend-tier responsibility is intentionally minimal this phase — enough to invoke the 3 verbs and display results, not the full Phase 3 panel |
| Build + deploy orchestration | Build tooling (Mac-side `deploy-plugin.sh`, not a runtime tier) | — | Not part of the running system's data flow; a one-shot operator command that produces the artifacts the other tiers consume |

## Project Constraints (from CLAUDE.md)

`./.claude/CLAUDE.md` contains a fully-verified, LOCKED Technology Stack section for this exact phase. The following directives are non-negotiable and override any alternative this research might otherwise surface:

- **Stack versions:** `@decky/api ^1.1.3`, `@decky/ui ^4.11.0` (devDependency), `@decky/rollup ^1.0.2`, `rollup ^4.53.3`, `typescript ^5.6.2`, `react-icons ^5.3.0`, `tslib ^2.7.0`, `@types/react`/`@types/react-dom` pinned **exact** `19.1.1`.
- **`api_version: 1`** in `plugin.json` **and** `"type": "module"` in `package.json` — these two fields must be set **together**; setting only one silently selects the wrong load path (`LEGACY_EVAL_IIFE` vs `ESMODULE_V1`).
- **`"flags": ["root"]`** — exactly this string. **Never** `"_root"` (verified typo/placeholder in the official template — does not grant root; checked against `sandboxed_plugin.py` source).
- **No `react`/`react-dom` as runtime deps** — Steam injects its own React 19; only `@types/react`/`@types/react-dom` as dev-only type defs, with `pnpm.peerDependencyRules.ignoreMissing: ["react","react-dom"]` in `package.json`.
- **Backend is stdlib-only Python** — no `pip install`/`venv`/`requirements.txt`. If a third-party pure-Python dependency is ever unavoidable, vendor it into `py_modules/` (Decky auto-appends `DECKY_PLUGIN_DIR/py_modules` to `sys.path`) — not needed for this phase's 3-verb scope.
- **pnpm v9** (pinned) for the frontend workspace — Node.js ≥ v16.14 required.
- **No Docker / no cross-compiler** — this backend is pure `main.py`, not a compiled Go/Rust backend; build is frontend-only (`pnpm install && pnpm run build`).
- **`callable<Args, Return>()` pattern**, not raw `call()`, for the 3 stable RPC verbs.
- **`toaster.toast({ title, body })`** is the sole error-surfacing channel — no other UI feedback mechanism this phase.
- **No `addEventListener`/`decky.emit()`** — no backend→frontend push events; state is polled via `get_state()`.
- **Never** use `decky-frontend-lib` (superseded, last publish 2024-03-09) or its `ServerAPI.callPluginMethod` pattern.
- **Never** use Decky's `SettingsManager` for the physics config — it writes to a Decky-only path (`~/homebrew/settings/ggglide/...`) that forks the single `config.json` source of truth every other consumer (daemon, `deploy.sh`, SSH edits) already targets.

These directives are already HIGH-confidence, cross-verified against official `decky-loader`/`decky-plugin-template` source (per CLAUDE.md's own Sources section) — treat as locked, not re-researched.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| BCK-01 | Plugin backend runs as root (`"flags": ["root"]`, `api_version: 1`) and exposes exactly 3 RPC verbs | Pattern 2 (root flag), Pattern 1 (`callable()` RPC wrapper) below; `plugin.json` shape verified in ARCHITECTURE.md |
| BCK-02 | `get_state` reports real daemon/service status (systemd state + current config), not optimistic UI state | `systemctl show -p ActiveState,SubState,UnitFileState,MainPID` parsing (Code Examples); D-11/D-12 |
| BCK-03 | `toggle_service` starts/stops `ggglide.service` via systemctl | Data Flow: Toggle flow (below); D-14 (`start`+`enable` / `stop`+`disable` paired) |
| BCK-04 | `save_config` writes config.json and delivers SIGHUP to the daemon | Data Flow: Save-config flow (below); atomic write idiom reused from `glide.py`; D-15/D-17/D-18 |
| BCK-05 | All subprocess/file operations are async with timeouts — never block the shared event loop | Anti-Pattern 2, Pitfall 1, Code Examples (`asyncio.create_subprocess_exec` + `asyncio.wait_for`); D-23/D-24 |
| DPL-01 | One-command plugin deploy: build on mac, rsync to `~/homebrew/plugins/ggglide`, restart plugin_loader | Recommended Project Structure, Pitfall 4/6, `deploy-plugin.sh` pattern below; D-19/D-21 |
| DPL-02 | Deploy detects staleness (version string) so "not working" vs "not deployed" is distinguishable | D-20/D-22, "State of the Art" version-stamping section, Pitfall 4 |
</phase_requirements>

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `@decky/api` | `1.1.3` [VERIFIED: npm registry — `npm view @decky/api version` → `1.1.3`, matches CLAUDE.md's locked `^1.1.3`] | Frontend↔backend RPC (`call`/`callable`), `definePlugin`, `toaster` | Official current runtime API; CLAUDE.md-locked |
| `@decky/ui` | `4.12.0` on registry [VERIFIED: npm registry — `npm view @decky/ui version` → `4.12.0`; CLAUDE.md locks `^4.11.0` which is satisfied] | React component library for QAM panel | Official current component library; CLAUDE.md-locked |
| `@decky/rollup` | `1.0.2` [VERIFIED: npm registry — `npm view @decky/rollup version` → `1.0.2`, exact match to CLAUDE.md's `^1.0.2`] | Preconfigured Rollup preset | CLAUDE.md-locked; removes hand-rolled bundler config |
| `decky` (Python module) | bundled with Decky Loader, not a pip package [CITED: ARCHITECTURE.md, sourced from `decky-loader`'s `sandboxed_plugin.py`] | Backend runtime injection point (`decky.logger`, lifecycle hooks) | Injected by the loader; no install step, matches project's no-pip constraint |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `rollup` | `4.62.3` on registry [VERIFIED: npm registry; CLAUDE.md locks `^4.53.3`, range satisfied] | Bundler underneath `@decky/rollup` | Transitive; no direct config needed |
| `typescript` | `5.7.0` on registry [VERIFIED: npm registry; CLAUDE.md locks `^5.6.2`, range satisfied] | Frontend type-checking/TSX compile | Standard dev dependency |
| `react-icons` | `5.5.0`-line, latest publish `2026-06-30` [VERIFIED: npm registry, `weeklyDownloads: 7,745,884`] | Icon for the plugin's QAM sidebar entry | Any plugin needing a sidebar icon |
| `tslib` | `2.8.1` on registry [VERIFIED: npm registry; `weeklyDownloads: 420,966,432`] | TS helper runtime | Standard TS interop dependency |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Zero-dependency Node pre-build script writing `src/version.ts` + `version.txt` | `@rollup/plugin-replace` (`__VERSION__` string injection into the bundle) | `plugin-replace` is the conventional Rollup way to inject build constants [CITED: npmjs.com/package/@rollup/plugin-replace], but it is a *new* npm dependency not in CLAUDE.md's locked list, and it means reaching into `@decky/rollup`'s internal plugin chain (the preset only documents accepting "extra Rollup options," not a guaranteed insertion point for `replace`). A small pre-build script is zero-dependency, keeps the locked stack untouched, and satisfies D-26 ("Claude's Discretion: build script step vs rollup plugin") — **recommended**. |
| `asyncio.create_subprocess_exec` for `systemctl` calls | `subprocess.run()` wrapped in `loop.run_in_executor(None, ...)` | Both are stdlib-only and non-blocking from the event loop's perspective; `create_subprocess_exec` is more idiomatic for I/O-bound short-lived commands and avoids spinning up a thread pool worker per call — prefer it per ARCHITECTURE.md Anti-Pattern 2 and D-23. |

**Installation:**
```bash
# In plugin/ (frontend workspace) — mirrors STACK.md, already CLAUDE.md-locked
corepack enable                 # or: npm i -g pnpm@9
pnpm install

pnpm add @decky/api@^1.1.3
pnpm add -D @decky/ui@^4.11.0 @decky/rollup@^1.0.2 rollup@^4.53.3 typescript@^5.6.2 \
  @types/react@19.1.1 @types/react-dom@19.1.1
pnpm add react-icons@^5.3.0 tslib@^2.7.0

pnpm run build   # produces dist/index.js, consumed by deploy-plugin.sh
```

Backend (`plugin/main.py`) has **no install step** — ships as-is, stdlib only.

**Version verification:** All packages above were checked live against the npm registry on 2026-07-30 (`npm view <pkg> version`); all satisfy the caret ranges CLAUDE.md already locks. No version drift found. Registry `publishedAt` timestamps for `@decky/ui`, `typescript`, and `rollup` are recent (see Package Legitimacy Audit) — this reflects normal high-cadence maintenance for these specific packages, not staleness risk.

## Package Legitimacy Audit

| Package | Registry | Age (latest publish) | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----------------------|-----------|--------------|---------|-------------|
| `@decky/api` | npm | 2025-11-20 | 1,987/wk | `github.com/SteamDeckHomebrew/loader-api` | OK | Approved |
| `@decky/ui` | npm | 2026-07-14 | 2,312/wk | `github.com/SteamDeckHomebrew/decky-frontend-lib` | SUS (`too-new`) | Approved — see note |
| `@decky/rollup` | npm | 2025-11-20 | 1,377/wk | none listed in registry metadata | SUS (`no-repository`) | Approved — see note |
| `react-icons` | npm | 2026-06-30 | 7,745,884/wk | `github.com/react-icons/react-icons` | OK | Approved |
| `tslib` | npm | 2024-10-31 | 420,966,432/wk | `github.com/Microsoft/tslib` | OK | Approved |
| `typescript` | npm | 2026-07-08 | 250,686,863/wk | `github.com/microsoft/TypeScript` | SUS (`too-new`) | Approved — see note |
| `rollup` | npm | 2026-07-26 | 125,918,283/wk | `github.com/rollup/rollup` | SUS (`too-new`) | Approved — see note |

**Packages removed due to [SLOP] verdict:** none.
**Packages flagged as suspicious [SUS]:** `@decky/ui`, `@decky/rollup`, `typescript`, `rollup` — all four are heuristic false positives, not genuine risk signals, for the following reasons:
- `typescript` (250M weekly downloads) and `rollup` (126M weekly downloads) are foundational JS-ecosystem tooling with continuous high-cadence release schedules; a recent `publishedAt` on the *latest* version is normal for these packages, not a slopsquat signal. Both have been independently cross-verified against their official GitHub orgs in `.planning/research/STACK.md`.
- `@decky/ui` and `@decky/rollup` are the two packages `.claude/CLAUDE.md`'s already-locked, independently-verified Technology Stack section explicitly names — that verification cross-checked them against the official `SteamDeckHomebrew/decky-plugin-template` and `decky-loader` source repos directly (not just registry metadata), which is a stronger signal than the automated heuristic's repo-URL/age checks alone. `@decky/rollup`'s registry metadata lacking a `repository` field is a metadata-hygiene gap in the package's own `package.json`, not evidence of hallucination — the package is maintained by the same `SteamDeckHomebrew` org as `@decky/api` (same publish cadence, same purpose, referenced together throughout the official migration guide).

No `checkpoint:human-verify` gate is required before installing these four packages — the planner may proceed directly, given the independent cross-verification already on record in CLAUDE.md and STACK.md. This is noted for transparency per the audit protocol, not as an open risk.

*Package names in this table were sourced from `.claude/CLAUDE.md`'s already-locked stack (itself built from official-docs/Context7-equivalent verification per its own Sources section) and cross-checked live against the npm registry this session — treat as `[VERIFIED: npm registry]`, not `[ASSUMED]`.*

## Architecture Patterns

### System Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│  Steam Game Mode / Desktop (CEF-rendered React overlay)          │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │ Minimal smoke-test panel (src/index.tsx)                 │   │
│  │  - 3 buttons/fields invoking each verb, raw result shown │   │
│  └─────────────────────────┬────────────────────────────────┘   │
│                             │ callable()/call() -- @decky/api     │
├─────────────────────────────┴─────────────────────────────────┤
│  decky-loader WS RPC router (owned by loader, not this project) │
│                             │ in-process method dispatch          │
│  ┌──────────────────────────▼───────────────────────────────┐   │
│  │ plugin/main.py -- class Plugin (root, asyncio event loop)│   │
│  │  get_state()      -- lock-free read                      │   │
│  │  toggle_service()  ─┐ share one asyncio.Lock (D-24)       │   │
│  │  save_config()      ─┘                                    │   │
│  └───────┬─────────────────────────────────┬─────────────────┘   │
└──────────┼─────────────────────────────────┼─────────────────────┘
           │ asyncio.create_subprocess_exec   │ tempfile + os.replace
           │ /usr/bin/systemctl               │ (same idiom as glide.py)
           ▼                                  ▼
┌────────────────────┐              ┌─────────────────────────────┐
│ systemd (PID 1)      │             │ /home/deck/ggglide/config.json│
│ ggglide.service       │◄── kill -s HUP ──┘  (v2 schema, daemon owns │
│ start/stop/enable/    │                       validation authority) │
│ disable/show -p ...   │                                              │
└──────────┬───────────┘                                              │
           │ process lifecycle only                                    │
           ▼                                                            │
┌───────────────────────────────────────────────────────────────────┐ │
│ ggglide daemon (Phase 1, untouched this phase)                     │◄┘
│  SIGHUP handler reloads config.json all-or-nothing (D-08)          │
└───────────────────────────────────────────────────────────────────┘

Deploy loop (Mac-side, separate from the runtime diagram above):
  deploy-plugin.sh
    → pnpm install && pnpm run build          (produces dist/, version.txt)
    → rsync -a curated file list → deck@host:homebrew/plugins/ggglide/
    → ssh -t deck@host sudo systemctl restart plugin_loader
    → ssh deck@host grep <stamped-version> plugin_loader log
        → prints DEPLOYED vs BUILT (D-22)
```

A reader tracing the primary use case (toggle the service from the panel): tap toggle → `callable()` round-trip → `Plugin.toggle_service()` → `asyncio.create_subprocess_exec` under the shared lock → `systemctl start+enable` or `stop+disable` → systemd changes the unit's real state → frontend re-calls `get_state()` to display the *actual* new state (no optimistic UI update, per D-12/BCK-02).

### Recommended Project Structure
```
plugin/
├── plugin.json              # name, flags:["root"], api_version:1
├── package.json              # type:"module", deps per Standard Stack
├── rollup.config.js           # import deckyPlugin from "@decky/rollup"; export default deckyPlugin({})
├── tsconfig.json
├── main.py                    # Plugin class -- get_state/toggle_service/save_config
├── version.txt                 # generated at build; read by main.py at _main()
├── scripts/
│   └── stamp-version.mjs        # pre-build: writes src/version.ts + version.txt
└── src/
    ├── version.ts                # exported const, generated (gitignored)
    └── index.tsx                  # minimal smoke-test panel this phase
deploy-plugin.sh                # NEW, beside existing deploy.sh (untouched)
tests/
└── test_plugin_backend.py      # pure-logic tests, imports plugin/main.py's
                                  # decky-free functions (see D-26)
```

### Structure Rationale

- Matches `.planning/research/ARCHITECTURE.md`'s already-verified recommended structure exactly — flat `main.py`, single `src/index.tsx`, no `py_modules/`, no `defaults/`. This research adds only the `scripts/stamp-version.mjs` + `version.txt` pair that D-20/D-26 require and that ARCHITECTURE.md's original pass did not need to specify.
- `tests/test_plugin_backend.py` sits in the existing top-level `tests/` directory (matching `pytest.ini`'s `testpaths = tests` / `pythonpath = src` convention) rather than inside `plugin/` — but note `pythonpath = src` in `pytest.ini` only adds `src/` to the path, not `plugin/`; the test file will need `sys.path` manipulation or a `pytest.ini` addition to import from `plugin/main.py`. Flag this as a planning decision (see Open Questions).

### Pattern 1: `callable()` typed RPC wrapper — the exact 3-verb surface this phase ships

**What:** `@decky/api`'s `callable<Args, Return>(name)` produces a typed function once; the backend exposes a matching `async def name(self, ...)` method. No codegen, names must match exactly.

**When to use:** For all 3 verbs — call once at module scope in `index.tsx`, reuse the returned function.

**Example:**
```typescript
// src/index.tsx
import { callable, toaster } from "@decky/api";

type ServiceState = { active: boolean; enabled: boolean; pid: number };
type State = { ok: boolean; version: string; service: ServiceState; config: Record<string, unknown> };

const getState = callable<[], State>("get_state");
const toggleService = callable<[on: boolean], { ok: boolean; error?: string }>("toggle_service");
const saveConfig = callable<[config: Record<string, unknown>], { ok: boolean; error?: string }>("save_config");

async function onToggle(next: boolean) {
  const result = await toggleService(next);
  if (!result.ok) {
    toaster.toast({ title: "ggglide", body: result.error ?? "toggle failed" });
    return;
  }
  const state = await getState();  // re-derive truth, never optimistic (D-12)
}
```
```python
# plugin/main.py
class Plugin:
    async def get_state(self) -> dict: ...
    async def toggle_service(self, on: bool) -> dict: ...
    async def save_config(self, config: dict) -> dict: ...
```

**Note on D-13:** Because verbs "never raise across RPC" (always return `{ok: ..., ...}` / `{ok: false, error: "..."}`), the frontend must check `result.ok` itself rather than relying on try/catch around the `callable()` call — this differs slightly from ARCHITECTURE.md's generic Pattern 1 example (which shows a `try/catch` around a call that might throw). CONTEXT.md's D-13 is the phase-specific contract; follow it, not the generic pattern.

### Pattern 2: Root-flag backend — no privilege escalation code needed

**What:** `plugin.json` sets `"flags": ["root"]`; the plugin backend process is spawned already-root by `plugin_loader` (`sandboxed_plugin.py`'s `setuid(EFFECTIVE_USER if "root" in self.flags else HOST_USER)` — verified against official source per ARCHITECTURE.md).

**Example (`plugin.json`):**
```json
{
  "name": "ggglide",
  "author": "you",
  "flags": ["root"],
  "api_version": 1,
  "publish": { "tags": ["utility"], "description": "Touchpad inertia control" }
}
```

### Pattern 3: Lock-serialized mutating verbs, lock-free reads

**What:** `get_state` never blocks on the lock; `toggle_service` and `save_config` share one `asyncio.Lock` so hammered calls (BCK-05's "hammering the verbs" success criterion) queue rather than interleave writes.

**Example:**
```python
import asyncio
import os

class Plugin:
    async def _main(self):
        self._lock = asyncio.Lock()
        self._config_path = os.environ.get("GGGLIDE_CONFIG_PATH", "/home/deck/ggglide/config.json")
        version = _read_version_file()
        decky.logger.info(f"ggglide plugin backend starting, version={version}")

    async def toggle_service(self, on: bool) -> dict:
        async with self._lock:
            verbs = ("start", "enable") if on else ("stop", "disable")
            for verb in verbs:
                ok, err = await _run_systemctl(verb, "ggglide")
                if not ok:
                    return {"ok": False, "error": err}
            return {"ok": True}

    async def save_config(self, config: dict) -> dict:
        async with self._lock:
            err = _validate_structural(config)  # D-16: shape/known-ids only
            if err:
                return {"ok": False, "error": err}
            if config.get("presets", {}).get("default") is not None:
                # D-18: refuse, never silently strip
                return {"ok": False, "error": "the 'default' preset cannot be modified"}
            _atomic_write_json(self._config_path, config)  # same tempfile+os.replace idiom as glide.py
            ok, err = await _run_systemctl_signal("kill", "-s", "HUP", "ggglide")
            if not ok:
                return {"ok": False, "error": err}
            return {"ok": True}
```

### Anti-Patterns to Avoid

- **Synchronous `subprocess.run()` in an `async def` method (ARCHITECTURE.md Anti-Pattern 2, Pitfall 1):** stalls decky-loader's single shared event loop for every plugin, not just ggglide, for the duration of the call — always `asyncio.create_subprocess_exec` with `await proc.communicate()`.
- **Trusting the plugin's structural validation as the schema authority (ARCHITECTURE.md Anti-Pattern 1):** the daemon must independently reject bad config even if the plugin's fast-fail check has a gap — this is intentional duplication, not a DRY violation to fix.
- **Reaching for `SettingsManager`** for the physics config — would fork the single `config.json` source of truth every other consumer targets (ARCHITECTURE.md Anti-Pattern 3).
- **String-interpolated shell commands** (`f"systemctl kill -s HUP {name}"`) — always list-form `subprocess`/`create_subprocess_exec` args, never `shell=True` (D-23, PITFALLS.md Security Mistakes table).
- **Using `_main()` to `systemctl start ggglide` "for convenience"** — would silently couple the daemon's uptime to Decky's, which PROJECT.md explicitly forbids.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|--------------|-----|
| Frontend↔backend RPC transport | A custom WebSocket/HTTP bridge | `@decky/api`'s `call`/`callable` | decky-loader already owns this exact transport; reimplementing it duplicates a solved, loader-owned mechanism and would not integrate with the QAM UI shell at all |
| Systemd state parsing | Screen-scraping `systemctl status` (human-formatted, locale-dependent) | `systemctl show -p ActiveState,SubState,UnitFileState,MainPID` (machine-readable `Key=Value` lines, D-12) | `systemctl status`'s human output format is not a stable API and can vary by systemd version/locale; `show -p` is the documented machine-readable interface |
| Atomic config write | A bespoke locking scheme (flock, PID files) | The same same-directory `tempfile.mkstemp` + `os.replace` idiom already proven in `glide.py`'s migration code | `os.replace` is atomic within a filesystem; the daemon already validated this exact pattern in Phase 1 (D-15 explicitly reuses it) |
| Build-time version stamping | A rollup plugin authored from scratch, or fighting `@decky/rollup`'s internal plugin chain | A small pre-build Node script writing `src/version.ts` + `version.txt` (see Alternatives Considered) | Zero new dependencies, no need to know `@decky/rollup`'s undocumented internal plugin insertion points |

**Key insight:** Every "Don't Hand-Roll" item above already has a proven, in-repo precedent (the daemon's atomic-write idiom) or a loader-owned mechanism (`@decky/api`'s RPC transport) — this phase's actual engineering risk is entirely in correctly *wiring* to those existing mechanisms under decky-loader's root-flag process model (Pitfall 3), not in inventing new infrastructure.

## Common Pitfalls

> The following are drawn from `.planning/research/PITFALLS.md` (already MEDIUM-HIGH confidence, cross-checked against decky-loader GitHub issues), scoped to what applies in *this* phase (backend + deploy; frontend slider/preset pitfalls belong to Phase 3).

### Pitfall 1: Blocking the shared asyncio event loop
**What goes wrong:** A synchronous `subprocess.run()` or blocking file I/O inside any `Plugin` method stalls decky-loader's entire process — not just ggglide, every installed root plugin sharing that loop.
**Why it happens:** Most of this project's existing code (the daemon) is synchronous stdlib Python; it's easy to default to the familiar blocking call.
**How to avoid:** `asyncio.create_subprocess_exec` for every `systemctl` call; `asyncio.wait_for(..., timeout=~5)` around every awaited call (D-23).
**Warning signs:** QAM panel spinner never resolves; *other* installed plugins freeze at the same time.

### Pitfall 2: Root-flagged backend subprocess environment quirks
**What goes wrong:** The bundled Python interpreter's environment bleeds into `subprocess` calls; shelling out can fail with library symbol errors that don't reproduce over plain SSH (decky-loader issue #756, reported specifically on a pre-release loader channel — this device runs v3.2.8-pre1).
**Why it happens:** The root backend process is spawned by decky-loader with an environment tailored for its own bundled interpreter, not a login shell.
**How to avoid:** Pass an explicit sanitized `env` (D-23) to every `create_subprocess_exec` call; use absolute binary paths (`/usr/bin/systemctl`) rather than relying on inherited `$PATH`.
**Warning signs:** `systemctl` calls work over SSH but fail (non-zero exit, symbol errors) only when triggered from the deployed plugin — this class of bug is invisible to SSH-only testing, which is exactly why CONTEXT.md requires verification "through the deployed plugin, not over SSH."

### Pitfall 3: Dev-deploy staleness (CEF cache + un-restarted `plugin_loader`)
**What goes wrong:** Rebuilding and rsyncing doesn't guarantee the running overlay/backend picks up new code — CEF caches the JS bundle; `main.py` changes need an explicit `plugin_loader` restart.
**Why it happens:** Three independent processes (Steam/CEF UI, `plugin_loader`, root backend) each have their own reload semantics.
**How to avoid:** `deploy-plugin.sh` always ends with `ssh -t ... sudo systemctl restart plugin_loader` (D-21), never a manual step; the version-stamp grep (D-22) is the mechanized proof that the restart actually picked up new code, not just that the restart command ran.
**Warning signs:** Code changes "don't take effect" despite a clean rebuild+rsync; logs show an old version string after a supposedly successful deploy.

### Pitfall 4: macOS→SteamOS cross-dev toolchain mismatches
**What goes wrong:** rsync dragging `node_modules`/`.DS_Store` along; lost executable bits; a locally-installed pnpm version drifting from what `@decky/rollup` expects.
**Why it happens:** The existing daemon deploy path is pure `.py` rsync with no build step; the plugin path adds pnpm/rollup and a *second, different* Python runtime (decky-loader's bundled interpreter, not SteamOS system Python).
**How to avoid:** Curate the rsync file list explicitly (`dist/`, `main.py`, `plugin.json`, `package.json`, `version.txt` — never the whole `plugin/` tree or `node_modules`); use `rsync -a` (preserves permissions); this Mac's `openrsync` (BSD variant, verified `rsync --version` → `openrsync: protocol version 29`) supports `-a` identically for this use case.
**Warning signs:** `~/homebrew/plugins/ggglide` on-device contains a `node_modules` folder; deploy is unexpectedly slow.

### Pitfall 5: `save_config` racing the daemon's own ~2s mode-poll
**What goes wrong:** `ModeWatcher`/`GrabWatcher` poll every 2s (per Phase 1's `glide.py` — `POLL = 2.0` constant on both classes) and `ModeWatcher` writes only through `ConfigHolder.set_mode_preset` (an in-memory override, not a `config.json` write) — so this is actually a narrower risk than PITFALLS.md's generic warning suggests, but still worth confirming: a `save_config` write landing between two `ModeWatcher` polls does not race a *file* write from the daemon side (the daemon never writes `config.json` itself, only the migration path does, which only runs once at startup). The remaining risk is purely on the plugin's own side — hammered `save_config` calls interleaving *with each other*, which D-24's shared lock already covers.
**How to avoid:** D-24 (shared `asyncio.Lock`) is sufficient; no additional cross-process file-locking needed since the daemon process itself never re-writes `config.json` during normal operation.

## Code Examples

### `systemctl show` parsing (BCK-02, D-12)
```python
# plugin/main.py -- pure function, importable without `decky` (D-26)
import asyncio

SYSTEMCTL = "/usr/bin/systemctl"
SANITIZED_ENV = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}

async def _run(*args: str, timeout: float = 5.0) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *args, env=SANITIZED_ENV,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return -1, "", "systemctl call timed out"
    return proc.returncode, stdout.decode(), stderr.decode()

def parse_show_output(text: str) -> dict:
    """Parses one PropertyName=value line per line -- no quoting to
    handle for the enum/int properties this project queries."""
    result = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        result[key] = value
    return result

async def get_service_status() -> dict:
    rc, out, err = await _run(
        SYSTEMCTL, "show", "ggglide",
        "-p", "ActiveState,SubState,UnitFileState,MainPID",
    )
    if rc != 0:
        return {"active": False, "enabled": False, "pid": 0, "error": err.strip() or "systemctl show failed"}
    props = parse_show_output(out)
    return {
        "active": props.get("ActiveState") == "active",
        "enabled": props.get("UnitFileState") == "enabled",
        "pid": int(props.get("MainPID", "0")),
    }
```
Source: systemctl `show -p` documented as one `PropertyName=value` line per requested property [CITED: freedesktop.org/software/systemd/man/latest/systemctl.html]; `MainPID=0` when the unit has no running main process is a documented systemd convention.

### Atomic config write (reused from `glide.py`, D-15)
```python
# Source: src/ggglide/glide.py migrate_v1_to_v2's _atomic_write helper,
# same idiom, adapted for the plugin's save_config
import json
import os
import tempfile

def atomic_write_json(path: str, data: dict) -> None:
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".ggglide-plugin-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
```

### Minimal deploy script skeleton (D-19/D-21/D-22)
```bash
#!/usr/bin/env bash
# deploy-plugin.sh -- beside the existing deploy.sh (untouched), mirrors
# its env-var host override and ssh -t sudo pattern.
set -euo pipefail
HOST="${GLIDE_HOST:-deck@192.168.50.76}"

cd plugin
pnpm install
node scripts/stamp-version.mjs   # writes src/version.ts + version.txt (D-20/D-26)
pnpm run build
cd ..

VERSION=$(cat plugin/version.txt)

rsync -a --exclude='node_modules' --exclude='.DS_Store' --exclude='.git' \
  plugin/dist plugin/main.py plugin/plugin.json plugin/package.json plugin/version.txt \
  "$HOST:homebrew/plugins/ggglide/"

ssh -t "$HOST" sudo systemctl restart plugin_loader

sleep 2  # let plugin_loader finish restarting before grepping its log
DEPLOYED=$(ssh "$HOST" "grep -o 'version=[0-9a-zA-Z.+-]*' <plugin_loader_log_path> | tail -1 | cut -d= -f2" || echo "NOT FOUND")

if [ "$DEPLOYED" = "$VERSION" ]; then
  echo "DEPLOYED == BUILT ($VERSION)"
else
  echo "STALE: BUILT=$VERSION but DEPLOYED=$DEPLOYED -- plugin_loader may not have reloaded"
  exit 1
fi
```
Note: the exact `plugin_loader` log path/command needs on-device confirmation during execution (see Open Questions) — decky-loader's log location is typically under `~/.local/share/decky-loader` or surfaced via Decky's own log viewer in Developer mode, but the precise path for this loader version was not directly verified this session.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|-------------------|---------------|--------|
| `decky-frontend-lib` (`ServerAPI.callPluginMethod`, wrapped `{success, result}` return) | `@decky/api` (`call`/`callable`, direct return/throw) | Package split, ~Sept 2024+ per official migration guide | This phase must be built against the new API from the start — `decky-frontend-lib` has had no release since 2024-03-09 |
| Hand-rolled `rollup.config.js` (`rollup-plugin-typescript2` + `@rollup/plugin-commonjs` + `@rollup/plugin-node-resolve`) | `@decky/rollup` preset (`deckyPlugin({})`) | Shipped alongside the new-API migration | One-line `rollup.config.js`; CLAUDE.md already locks this |

**Deprecated/outdated:**
- `decky-frontend-lib`: superseded by `@decky/api` + `@decky/ui`; do not import from it, do not copy patterns from tutorials referencing it (PITFALLS.md Pitfall 2).
- `"flags": ["_root"]`: a documented template placeholder/typo that does **not** grant root — verified directly against `sandboxed_plugin.py` source; always `"root"`.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|----------------|
| A1 | The exact on-device path/format to grep for the version-stamped log line (`plugin_loader`'s log file location, and whether decky.logger output lands there in a grep-friendly single-line format) has not been directly verified this session — the skeleton in Code Examples uses a placeholder `<plugin_loader_log_path>`. | Deploy script (D-22), Code Examples | If the log path/format assumption is wrong, the staleness check in `deploy-plugin.sh` will always report "NOT FOUND" even on a successful deploy, producing false-negative failures that block the deploy loop from ever reporting success. The planner should schedule an early on-device probe task (e.g. `journalctl --user -u plugin_loader` or Decky's Developer-mode log viewer path) before finalizing the grep command. |
| A2 | `journalctl`-based log retrieval was assumed as the most likely mechanism (systemd services typically log to the journal) but this was not confirmed for `plugin_loader.service` specifically — PITFALLS.md notes Decky also has its own in-app log viewer requiring Developer mode, which may be a separate log sink from the systemd journal. | Deploy script, Common Pitfalls (Pitfall 3) | Same as A1 — wrong assumption produces a deploy script that can't actually detect staleness, defeating DPL-02's purpose. |
| A3 | The `pytest.ini` `pythonpath = src` setting does not currently cover `plugin/` — a new plugin-backend test file will need either a `sys.path.insert` in the test file itself or a `pytest.ini` edit to add `plugin` to `pythonpath`. This was observed directly in `pytest.ini`'s contents, not assumed from training knowledge, but the *resolution* (which of the two approaches to take) is left to the planner. | Recommended Project Structure | Low risk — either fix is mechanical and quickly caught by `pytest` failing to import; not a design-level risk, just an unresolved implementation choice. |

## Open Questions

1. **Exact `plugin_loader` log retrieval mechanism for the staleness check (D-22)**
   - What we know: Decky's Developer mode exposes a log viewer and a "Reload" button in its own settings UI (PITFALLS.md Pitfall 4); `plugin_loader.service` is systemd-managed so `journalctl` is a plausible sink.
   - What's unclear: Whether `decky.logger.info(...)` output from `main.py` lands in the systemd journal, a Decky-specific log file under the plugin's data dir, or both — and the exact path/command to grep it non-interactively over SSH.
   - Recommendation: Have the first plan's early task be a small on-device probe (deploy a trivial `main.py` that logs a fixed string at `_main()`, then try `journalctl --user -u plugin_loader --no-pager | tail` and/or check for a Decky log file under `~/homebrew/logs/` or similar) before writing the final grep command into `deploy-plugin.sh`. This is exactly the kind of device-dependent fact the phase's own "verified through the deployed plugin, not over SSH" principle anticipates needing early on-device discovery for.

2. **`config.json` ownership and file permissions across root (plugin) and non-root (daemon) writers**
   - What we know: The daemon (`ggglide.service`, `ExecStart=/usr/bin/python3 -m ggglide.glide`, no explicit `User=` in the unit file per `device/ggglide.service`) runs as whatever user systemd defaults to for a system-scope unit with no `User=` directive — i.e. **root**, same as the plugin backend. Both writers being root avoids the "root-owned files blocking later manual edits from the `deck` user" recovery scenario PITFALLS.md flags.
   - What's unclear: Whether this was an intentional Phase 1 decision or an artifact of not yet needing to run as `deck` — worth a quick confirm-not-reopen check since Phase 2's plugin backend inherits root by design (D-23), and a permission mismatch here would only surface as a confusing one-off `PermissionError` during manual testing.
   - Recommendation: Treat as non-blocking — both processes being root means no permission conflict is expected; note this for the planner as a fact worth a one-line verification comment in the implementation, not a redesign.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|--------------|-----------|---------|----------|
| Node.js | pnpm/rollup build | ✓ | v22.22.2 | — |
| pnpm | Frontend package management | ✓ | 9.15.0 (matches locked v9) | — |
| corepack | pnpm version pinning | ✓ | 0.34.6 | — |
| rsync | Deploy script | ✓ | `openrsync` (BSD variant), protocol 29 | `-a` flag confirmed compatible for this use case |
| ssh | Deploy script (build/restart/log-grep) | ✓ | OpenSSH_9.9p2 | — |
| git | Version stamping (short SHA) | ✓ | 2.50.1 | — |
| Device reachability (`192.168.50.76`) | End-to-end deploy verification | ✗ (device offline/unreachable during this research session) | — | Not a blocker for planning — the plan can be written and the mac-side script authored without live device access; execution/verification will need the device powered on and network-reachable |

**Missing dependencies with no fallback:** none — all Mac-side build/deploy tooling is present.

**Missing dependencies with fallback:** Device network reachability was down during this research session (ping timed out); this has a trivial fallback (device must simply be powered on and connected before the phase's on-device verification steps run) and does not block writing the plan itself.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|----------------|---------|--------------------|
| V2 Authentication | No | Single-user, single-device, LAN-only, no auth boundary crosses network — out of scope per PROJECT.md ("для одного пользователя-владельца устройства") |
| V3 Session Management | No | No session concept in this architecture |
| V4 Access Control | Partial | The `"root"` flag is itself the access-control decision (root-flagged plugins are reviewed by Decky's own store curators for public plugins per ARCHITECTURE.md; this project is not publishing to the store, so the control is "trust the local device owner," not a runtime authz check) |
| V5 Input Validation | Yes | Backend structural validation on `save_config`'s incoming `config` dict (D-16): reject unknown top-level shape, validate preset ids against the fixed `PRESET_IDS` set, refuse `presets.default` mutation (D-18) — all list-form subprocess args, never string-interpolated shell commands |
| V6 Cryptography | No | No cryptographic operations in this phase's scope |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|------------------------|
| Command injection via string-interpolated `systemctl`/shell calls | Tampering | List-form `asyncio.create_subprocess_exec(*args)` args always, never `shell=True` or f-string command construction (D-23; PITFALLS.md Security Mistakes table) — today's values are locally fixed, but the discipline holds regardless |
| Root backend blindly trusting frontend-sent `config` dict | Tampering, Elevation of Privilege | Re-run structural validation server-side in `save_config` even though the frontend UI also constrains slider ranges — the backend is the last checkpoint before a root process writes a file and signals a root-owned service (D-16); daemon's own `AppConfig.load()` remains the final authority (D-08) |
| CEF remote debugging left enabled post-development | Information Disclosure | Note in setup docs to disable `:8081` remote debugging after this milestone's dev iteration is done — PITFALLS.md flags this as a temporary dev-only setting, not a shipped configuration |
| Plugin `_uninstall()` accidentally touching the daemon's files/unit | Tampering, Denial of Service | `_uninstall()` must not delete/modify `/etc/systemd/system/ggglide.service` or `/home/deck/ggglide/config.json` — uninstalling the plugin must never affect daemon uptime (ARCHITECTURE.md Pattern 3, PROJECT.md hard constraint) |
| Version-stamp log grep accepting attacker-controlled input | N/A (not attacker-reachable — local dev tooling only) | Not applicable; `deploy-plugin.sh` runs locally against a device the operator controls, not exposed to untrusted input |

`security_asvs_level: 1` and `security_block_on: "high"` per `.planning/config.json` — no HIGH-severity finding identified in this phase's scope; the command-injection and input-validation controls above are already baked into CONTEXT.md's locked decisions (D-16, D-18, D-23), not net-new requirements this research is introducing.

## Sources

### Primary (HIGH confidence)
- `.claude/CLAUDE.md` Technology Stack section — already-locked, independently verified against official `decky-loader`/`decky-plugin-template` source per its own Sources list
- `.planning/research/ARCHITECTURE.md` — cross-verified against `SteamDeckHomebrew/decky-loader` and `decky-plugin-template` official source, and a real production root plugin (`aarron-lee/SimpleDeckyTDP`)
- `.planning/research/STACK.md` — same verification basis as CLAUDE.md's stack section
- `.planning/research/PITFALLS.md` — cross-checked against decky-loader GitHub issues #756, #392 and official discussion #298
- `src/ggglide/glide.py` — read directly this session; source of the atomic-write idiom and the exact `AppConfig`/`Preset`/`PRESET_IDS`/`BOUNDS` contract the plugin's structural validation must agree with
- `device/ggglide.service` — read directly this session; confirms the unit has no explicit `User=` (runs as root by systemd default for a `multi-user.target` system unit)
- `deploy.sh` — read directly this session; the proven rsync/ssh idiom `deploy-plugin.sh` mirrors
- npm registry (`npm view <pkg> version`) — live version checks for all 7 packages in Standard Stack, run this session, 2026-07-30

### Secondary (MEDIUM confidence)
- freedesktop.org `systemctl` man page (via WebSearch, cross-referenced against multiple independent sources including Debian/Arch manpages) — `show -p` output format
- npmjs.com `@rollup/plugin-replace` package page (via WebSearch) — build-time constant injection conventions

### Tertiary (LOW confidence)
- Exact `plugin_loader` log retrieval path/command for the staleness grep (D-22) — not directly verified this session; flagged in Assumptions Log A1/A2 and Open Questions #1 as needing an early on-device probe task

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — versions live-verified against npm registry this session, all satisfy CLAUDE.md's already-locked ranges
- Architecture: HIGH — inherited from already-verified `.planning/research/ARCHITECTURE.md`, cross-checked against official decky-loader source
- Pitfalls: MEDIUM-HIGH — inherited from `.planning/research/PITFALLS.md` (its own stated confidence is MEDIUM, several items corroborated by direct GitHub issue reads)
- Deploy staleness mechanism specifics (log path/grep command): LOW — flagged as an open question requiring on-device discovery

**Research date:** 2026-07-30
**Valid until:** 2026-08-13 (14 days — this phase touches a pre-release Decky Loader channel (v3.2.8-pre1) with an active release cadence; re-verify package versions if planning is delayed past this window)
