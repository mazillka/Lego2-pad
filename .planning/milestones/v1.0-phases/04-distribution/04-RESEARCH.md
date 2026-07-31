# Phase 4: Distribution - Research

**Researched:** 2026-07-30
**Domain:** Decky Loader plugin packaging/distribution mechanics, GitHub Actions release automation, root-flagged privileged install/uninstall backend flows, systemd + InputPlumber + KDE device bootstrap
**Confidence:** MEDIUM-HIGH (core distribution mechanics VERIFIED/CITED directly against decky-loader and decky-plugin-template source; CI conventions CITED against a real production example; icon choice VERIFIED against the locally-installed package)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Daemon install experience**
- D-43: Explicit **Install daemon** button in the QAM panel when the daemon is missing — no silent auto-install on plugin load. User acts once, sees a result toast.
- D-44: Pre-install panel is an install-only view: status line ("Daemon not installed"), the Install button, and a short hint. Tuning controls are hidden until a daemon exists.
- D-45: The daemon payload (sources + `frickpad.service` unit + default config) ships **inside the plugin ZIP**. Install is a fully offline local copy — plugin and daemon versions can never mismatch. Reversibility: costly.
- D-46: Install does the **full bootstrap** in one press: copy daemon to `~/frickpad/`, install + `enable --now` the unit, write the KDE flat-acceleration `kcminputrc` entry (chowned to deck; takes effect next Desktop login), and run the InputPlumber patch. The patch is **mandatory on Legion Go 2** (stock `50-legion_go_2.yaml` ships the raw evdev touchpad `blocked: true` — without the patch the daemon sees zero events while looking healthy). Patch is idempotent and a clean no-op/skip on hardware without that file.
- D-47: The panel **detects the re-blocked state** after SteamOS updates (which rewrite `/usr/share` and revert the patch) and surfaces a one-tap "fix touchpad" action. This is the recurring failure mode for every Legion user — it must not require SSH.
- D-48: The whole journey requires **no sudo password** — the root-flagged backend performs all privileged steps.

**Uninstall semantics**
- D-49: Decky's `_uninstall` hook **stays a no-op** — upholds the Phase 2 decision; a plugin update/reinstall firing the hook must never kill the daemon.
- D-50: An explicit **Uninstall daemon** button (panel, Advanced section) is the intentional way out: **full wipe** — stop + disable the unit, remove the unit file, remove `~/frickpad/` **including config.json**. Users who reinstall start fresh.
- D-51: Uninstall **leaves system tweaks in place**: the InputPlumber patch and the KDE `kcminputrc` entry. No root file surgery for zero user benefit.

**First-run defaults & hardware**
- D-52: Fresh installs ship the **Legion-tuned physics** (values from `device/config.legion-go-2.json`) as the default config.
- D-53: The daemon gets a **smarter device-selection heuristic**: prefer devices whose name contains "Touchpad" / that look like pointers, deprioritize touchscreens; `device_filter` remains the documented manual override. Small, low-risk change to `find_touchpad`.
- D-54: Docs position: **built and verified on Legion Go 2 + SteamOS**; other devices with a raw multitouch touchpad may work via `device_filter` — unsupported but welcome.

**Release packaging & automation**
- D-55: **GitHub Actions on tag push** (`vX.Y.Z`): CI builds the plugin, bundles the daemon payload, and attaches `frickpad.zip` to the GitHub Release. Reversibility: reversible.
- D-56: **Clean semver for releases**: tagged builds report exactly `X.Y.Z` (in QAM, logs, version.txt); dev builds keep the existing `0.1.0+sha` stamp scheme.
- D-57: **Single ZIP artifact only** — the plugin with the daemon bundled inside. No standalone daemon tarball. ZIP structure must match Decky sideload expectations (verified during this research — see Architecture Patterns).

**Cosmetics (user-directed)**
- D-58: `plugin.json` `name` changes `"frickpad"` → `"FrickPad"` — the Decky plugin list must display **FrickPad with exact case**. Follow-through required: `deploy-plugin.sh`'s staleness grep and any log-path references must track the new name, and the device's existing plugin/log dirs need a one-time migration at next deploy. **(Research finding below corrects the mechanism of this follow-through — see Common Pitfalls #1.)**
- D-59: The `custom1` preset label **"Migrated" → "Custom 1"**: fix the migration default label in `src/frickpad/glide.py` (line ~210) AND one-time fix of the live device `config.json` (currently `custom1.label == "Migrated"`, active preset).
- D-60: Plugin icon: replace `FaWind` with a **mouse-cursor-themed** react-icons icon.

### Claude's Discretion
- Exact react-icons cursor icon choice (e.g. `FaMousePointer`, `LuMousePointer2`, `BsCursorFill`).
- Install/uninstall button copy, toast wording, and the pre-install hint text (English, concise).
- Exact touchpad-preference heuristic implementation (name match vs INPUT_PROP-based), as long as the Legion Go 2 keeps matching its touchpad and `device_filter` still overrides.
- GitHub Actions workflow details (runner, pnpm caching, release-notes generation).
- Where the bundled daemon payload lives inside the plugin dir (e.g. `defaults/` per Decky conventions — research confirms below).
- INSTALL.md structure and tone.

### Deferred Ideas (OUT OF SCOPE)
- **Update path / update checks** — sideloaded Decky plugins don't auto-update; an "update available" indicator or self-update flow is its own future capability. For now docs say "download the new ZIP and reinstall".
- **Panel device picker** (dropdown of candidate input devices writing `device_filter`) — declined in favor of the heuristic + docs; revisit if non-Legion users actually show up.
- **Decky store submission** — explicitly out of scope for this milestone; tier-3 path if the ZIP proves itself.
</user_constraints>

<phase_requirements>
## Phase Requirements

No REQUIREMENTS.md IDs are mapped to Phase 4 ("none mapped (TBD)" per phase description). All 18 v1 requirements (DMN/BCK/FRT/DPL) are already traced to Phases 1–3 and marked Complete in `.planning/REQUIREMENTS.md`. Phase 4 was added to the roadmap after that traceability table closed (`STATE.md`: "Phase 4 added ... before milestone v1.0 close"), so its scope is governed entirely by `04-CONTEXT.md`'s D-43..D-60 decisions above, not by a REQUIREMENTS.md row. The planner should treat the Locked Decisions list as the requirement set for this phase.
</phase_requirements>

## Project Constraints (from CLAUDE.md)

- Daemon backend stays **stdlib-only Python ≥3.10** — no pip, no venv, no compiler on SteamOS. Any new install/uninstall logic in `plugin/main.py` must use only `os`, `shutil`, `subprocess`/`asyncio.create_subprocess_exec`, `json`, `tempfile` — same constraint the existing verbs already respect.
- Plugin frontend: `@decky/api ^1.1.3` (`call`/`callable`, `toaster`, `definePlugin`), `@decky/ui ^4.11.0` (`PanelSection`, `PanelSectionRow`, `ToggleField`, `SliderField`, `DropdownItem`, `ButtonItem`), `api_version: 1` + `package.json` `"type": "module"` — both already set, do not touch.
- `"flags": ["root"]` in `plugin.json` (NOT `"_root"`) is the sanctioned mechanism for password-less privileged operations — this is what makes D-48 ("no sudo password") possible at all.
- No Docker / no cross-compiler — this project's backend has no compiled component, so the official `decky` CLI's Docker-based build path is unnecessary. Do not introduce Docker into the release pipeline (see Common Pitfalls #7 and Architecture Patterns for why a hand-rolled zip step is preferred over the official CLI here).
- pnpm v9 pinned for the frontend workspace; Node.js ≥ v16.14 required (matches `plugin/package.json`'s existing toolchain, reused unchanged in CI).
- No react/react-dom runtime deps — Steam injects React 19; any new icon import must come from `react-icons` (already a `dependencies` entry), never a new UI library.
- Decky Loader device version: v3.2.8-pre1. The new API (`@decky/api`+`@decky/ui`, `api_version:1`) requires Decky Loader ≥3.0 — already satisfied, no compatibility risk from this phase's changes.

## Summary

Phase 4 turns FrickPad from a Mac-deployed dev project into something a stranger can install with zero SSH: a `frickpad.zip` on GitHub Releases, side-loaded through Decky's developer-mode "Install from ZIP/URL", followed by pressing one **Install** button. This research verified the two riskiest unknowns directly against `SteamDeckHomebrew/decky-loader`'s actual source (`backend/decky_loader/browser.py`, `loader.py`, `plugin/plugin.py`) rather than trusting docs paraphrase or training-data assumptions:

1. **ZIP structure.** The loader requires exactly one `plugin.json` at zip-path depth 1 (`<folder>/plugin.json`) and reads the plugin's `name` from that file (not the folder name) for install-time bookkeeping — but extraction itself (`ZipFile.extractall`) preserves whatever the zip's internal folder was literally called, with **no rename step**. This matches the `decky-plugin-template` README's documented layout exactly (`pluginname/{dist/index.js, package.json, plugin.json, main.py, README, LICENSE}`), so the safe move is to build a ZIP whose internal top-level folder is named `FrickPad` and whose `plugin.json` `name` field also says `"FrickPad"` — belt and suspenders, even though the loader would function with a mismatch.

2. **Log/directory migration.** `04-CONTEXT.md`'s D-58 assumed changing `plugin.json`'s `name` field requires migrating the device's plugin/log directories, reasoning "Decky derives `~/homebrew/logs/<name>` from it." **Source inspection shows this is not how the loader works**: the log directory is built from `plugin.plugin_directory` — the literal on-disk folder name discovered by `listdir()` — not from `plugin.json`'s `name` field, which only keys the in-memory plugin registry (used for dedup/reload, not paths). Since `deploy-plugin.sh` already targets a fixed directory name (`homebrew/plugins/frickpad`, lowercase, unrelated to the JSON `name` value) and that script is not being renamed in this phase, **no device-side directory or log migration is actually required for D-58** — only the JSON field itself changes. This materially simplifies the D-58 task; the planner should not schedule a `mv`-style migration step for it (contrast with the real `ggglide → frickpad` migration in `device/MIGRATION-frickpad.md`, which *did* need a directory move because the physical directory name itself was changing).

3. **`defaults/` convention.** The official `decky-plugin-template` does ship a `defaults/` directory, and its README documents that files placed there get flattened into the release zip's root by the official `decky` CLI build tool. Since this project deliberately avoids the `decky` CLI (it requires Docker for compiled backends, an unneeded dependency here per `.claude/CLAUDE.md`), this flattening is not automatic — the project's own hand-rolled CI zip step must replicate the desired final layout explicitly. `plugin/defaults/daemon/` is still a good *source* location (forward-compatible with the ecosystem convention, self-documenting), but the CI script decides its target path inside the zip, not the `defaults/` name itself.

4. **CI conventions.** A real, working example (`aarron-lee/SimpleDeckyTDP`) confirms the shape: tag-push-triggered workflow, `actions/checkout` + `actions/setup-node` + `pnpm/action-setup`, a build job that uploads the zip as a workflow artifact, and a separate `publish` job gated on `startsWith(github.ref, 'refs/tags/v')` that calls `softprops/action-gh-release` with `permissions: contents: write` declared explicitly (GitHub's default token permissions are read-only as of the platform's current default settings).

**Primary recommendation:** Hand-roll the release ZIP in a GitHub Actions workflow using the exact same curated file list `deploy-plugin.sh` already uses (`dist/`, `main.py`, `plugin.json`, `package.json`, `version.txt`) plus a new vendored `daemon/` payload staged under a folder literally named `FrickPad/`, avoiding the official `decky` CLI/Docker entirely; extend `plugin/main.py` with `install_daemon`/`uninstall_daemon`/`fix_touchpad` verbs that reuse every existing subprocess/lock/atomic-write convention rather than inventing new ones; and correct the D-58 migration plan to skip the (unnecessary) log-directory move.

## Architectural Responsibility Map

FrickPad is not a web app, so the standard Browser/SSR/API/CDN/DB tiers don't map cleanly — adapted to this project's real tiers (QAM React frontend, root-flagged Decky Python backend, the independent systemd daemon, on-disk config storage, and the OS/desktop-environment layer the backend manipulates):

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Install daemon (full bootstrap: copy files, enable unit, kcminputrc, InputPlumber patch) | Decky plugin backend (root-flagged Python) | OS/systemd | Only the root-flagged backend can do all four privileged steps with zero sudo prompt (D-48); it is a one-shot orchestrator, not a persistent service |
| Detect re-blocked touchpad / "fix touchpad" one-tap action | Decky plugin backend | OS (InputPlumber's `/usr/share` config file) | Read-only detection must be cheap enough to run on every `get_state()`; the fix itself re-invokes the same vendored patch script the installer uses |
| Uninstall daemon (full wipe) | Decky plugin backend | — | Symmetric with install; must use hardcoded absolute paths, never composed from RPC input (Common Pitfalls #4) |
| First-run default config values (Legion-tuned physics) | Storage (config.json shipped inside the plugin ZIP) | Decky plugin backend (writes it during install) | The daemon remains config-format authority; the backend's job is only to place a valid v2 document, not decide values at runtime |
| Touchpad device-selection heuristic | Daemon (`src/frickpad/glide.py::find_touchpad`) | — | "Daemon is the authority" pattern from Phases 1–3 continues — this is device-selection logic, not plugin/UX logic, and must keep working even with Decky closed |
| Release ZIP packaging & clean-semver stamping | CI/Build (GitHub Actions, build-time only) | — | No runtime tier owns this; it produces the artifact the other tiers consume |
| Install-only panel view / status gating | Browser/Client (QAM React panel, `plugin/src/index.tsx`) | Decky plugin backend (`get_state` install-state fields) | Pure UI branching on backend-reported truth — panel never guesses whether the daemon exists |
| Cosmetic changes (display name, icon, preset label) | Browser/Client (name, icon) + Storage (label field) | — | No backend logic changes for cosmetics beyond the migration-default-label fix in the daemon |

## Standard Stack

### Core (no new packages — reusing the locked Phase 2/3 stack)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `react-icons` (`fa` subset) | `^5.3.0` (already a `dependencies` entry) | `FaMousePointer` icon for the plugin list entry (D-60) | Already the pinned dependency; `FaMousePointer` [VERIFIED: local `plugin/node_modules/react-icons@5.3.0` inspection] exists in the exact installed version and has the identical `IconType` export shape as the currently-used `FaWind` — a zero-new-import-surface swap |
| Python `shutil` (stdlib) | bundled with Python ≥3.10 | `shutil.copytree(..., dirs_exist_ok=True)` for the daemon payload copy, `shutil.rmtree` for the uninstall wipe | stdlib-only constraint (CLAUDE.md); avoids hand-rolled recursive copy loops |
| Python `subprocess`/`asyncio` (stdlib, already used) | bundled | `systemctl enable --now`, `kwriteconfig6`, invoking the vendored `patch-inputplumber.py` | Reuse `run_command`/`_run_command_with_timeout` exactly as Phase 2 established (D-23) |

### Supporting (CI-only, not runtime dependencies)
| Tool | Version | Purpose | When to Use |
|------|---------|---------|-------------|
| `actions/checkout` | `@v4` | Checkout repo in CI | Every job |
| `actions/setup-node` | `@v4` | Node.js runtime for the build job | Before `pnpm install` |
| `pnpm/action-setup` | `@v4`, pinned `version: "9"` | Installs pnpm matching the project's pinned v9 (CLAUDE.md) | Before `pnpm install` |
| `actions/upload-artifact` / `actions/download-artifact` | `@v4` | Pass the built zip between the build and publish jobs | Only needed if using a two-job split (build + gated publish) — see Architecture Patterns |
| `softprops/action-gh-release` | `@v2` | Attach `frickpad.zip` to the GitHub Release on tag push | [CITED: github.com/aarron-lee/SimpleDeckyTDP/blob/main/.github/workflows/release.yml] — a real, working Decky-plugin example using this exact action; simpler than hand-rolling GitHub REST API calls |

### Alternatives Considered
| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|--------------------------|
| Hand-rolled `zip`/`mkdir`+`cp` staging step in CI, mirroring `deploy-plugin.sh`'s curated file list | Official `decky` CLI (`decky plugin build`) | Only if the project later adds a compiled/non-Python backend component — the CLI's Docker-based build exists specifically for that case (per CLAUDE.md's own "No Docker" research) and would be pure overhead here |
| `FaMousePointer` (react-icons `fa`) | `LuMousePointer2`, `BsCursorFill` | `LuMousePointer2` does not exist in the pinned `react-icons@5.3.0` (only `LuMousePointer`/`LuPointer` do — [VERIFIED: local inspection]); `BsCursorFill` exists and is a fine alternative if a filled-cursor-arrow look is preferred, but pulling from a new subset (`bs`) adds an import surface `fa` doesn't |
| `softprops/action-gh-release` | `actions/create-release` + `actions/upload-release-asset` (older, now largely superseded) | Only for parity with a pre-existing workflow already using the older actions |

**Installation:** No new `pnpm add` / `pip install` needed. The only new "dependency" is the GitHub Actions workflow file itself (`.github/workflows/release.yml`) and its marketplace action references, pinned by tag as shown above.

## Package Legitimacy Audit

No new npm/PyPI/crates packages are introduced by this phase — `react-icons` is already an approved, installed dependency (Phase 2/3), and the backend additions use only Python stdlib. The `npm view`/`pip index versions` gate is therefore **not applicable**; skipping the formal per-package table.

The only new external references are GitHub Actions marketplace actions (not registry packages, so the npm/pypi legitimacy seam doesn't apply to them either). All four are widely-used, officially-maintained or long-established community actions:

| Action | Publisher | Trust signal |
|--------|-----------|---------------|
| `actions/checkout`, `actions/setup-node`, `actions/upload-artifact`, `actions/download-artifact` | GitHub (official `actions` org) | First-party GitHub Actions, used in effectively all public-repo CI |
| `pnpm/action-setup` | pnpm project (official org) | First-party pnpm tooling |
| `softprops/action-gh-release` | Community, but extremely high adoption (tens of thousands of dependent repos) [CITED: verified in use by a real Decky plugin, aarron-lee/SimpleDeckyTDP] | Long-lived, actively maintained, no known supply-chain incidents |

**Packages removed due to [SLOP] verdict:** none.
**Packages flagged as suspicious [SUS]:** none.

## Architecture Patterns

### System Architecture Diagram

```
 [Developer machine]                         [GitHub]
 git tag vX.Y.Z ────push──────────────────▶  Actions: release.yml triggers
                                               │
                                               ▼
                                     checkout → setup-node → pnpm/action-setup
                                               │
                                               ▼
                                pnpm install && pnpm run build   (plugin/, unchanged pipeline)
                                stamp-version.mjs: RELEASE_VERSION env → clean "X.Y.Z" (D-56)
                                               │
                                               ▼
                        stage curated files + vendored daemon payload into out/FrickPad/
                        (mirrors deploy-plugin.sh's file list + device/*.service,
                         device/patch-inputplumber.py, synthesized default config.json)
                                               │
                                               ▼
                                  zip -r frickpad.zip FrickPad/   (top-level folder = "FrickPad")
                                               │
                                               ▼
                     softprops/action-gh-release  ──▶  GitHub Release: frickpad.zip attached

 ============================================================================================

 [Legion Go 2 device — end user, zero SSH]

 Steam → Decky Loader Developer Settings → "Install from ZIP/URL"
   │  (points at the frickpad.zip URL, or a locally-downloaded copy)
   ▼
 decky-loader: browser.py _install()
   - reads <FrickPad>/plugin.json inside the zip for the plugin `name`        [CITED: decky-loader browser.py]
   - ZipFile.extractall(homebrew/plugins/)  → homebrew/plugins/FrickPad/      (folder name = zip's internal name, unchanged)
   - plugin_loader restarts, scans homebrew/plugins/, finds plugin.json, loads main.py
   ▼
 QAM → FrickPad panel opens → get_state() → { installed: false, service: {...}, config: null|missing }
   │
   ▼ (D-43/D-44 install-only view)
 User taps "Install daemon"
   ▼
 plugin/main.py install_daemon()  [root-flagged, no sudo prompt — D-48]
   1. shutil.copytree(pluginDir/daemon, "/home/deck/frickpad", dirs_exist_ok=True)
   2. write synthesized v2 config.json (Legion-tuned custom1 — D-52) via existing atomic_write_json + _apply_target_perms
   3. install frickpad.service unit + `systemctl enable --now frickpad`
   4. kwriteconfig6 kcminputrc (Flat pointer-accel profile) — chowned to deck
   5. run vendored patch-inputplumber.py (idempotent; no-op off-Legion)
   ▼
 Backend returns {ok:true} → frontend refresh()'s get_state() → panel switches to full control view
   (same never-optimistic re-read pattern as toggle_service/save_config — D-32/D-34 precedent)

 [Later: SteamOS update reverts /usr/share patch]
   ▼
 Next get_state() (or a lightweight dedicated check) detects touchpad_blocked: true
   ▼
 Panel surfaces one-tap "Fix touchpad" (D-47) → backend re-runs patch-inputplumber.py only
```

### Recommended Project Structure (additions to `plugin/`)
```
plugin/
├── defaults/
│   └── daemon/                  # NEW — vendored daemon payload, source of truth for install_daemon()
│       ├── src/frickpad/...     # copy of the daemon package (or a build step vendors it — see Open Questions)
│       ├── frickpad.service     # copy of device/frickpad.service
│       ├── patch-inputplumber.py# copy of device/patch-inputplumber.py
│       └── config.default.json  # NEW — synthesized v2 doc, NOT device/config.legion-go-2.json verbatim (Pitfall #2)
├── main.py                      # + install_daemon/uninstall_daemon/fix_touchpad verbs, extended get_state
├── src/index.tsx                # + install-only view branch, icon swap, "Fix touchpad" banner
└── ...                          # unchanged: plugin.json (name→"FrickPad"), package.json, rollup.config.js
```

### Pattern 1: Install-state detection extends `get_state`, no new polling verb
**What:** Add `installed: bool` (and optionally `touchpad_blocked: bool`) fields to the existing single-round-trip `get_state()` payload, rather than a separate `is_installed()` RPC.
**When to use:** Any time the frontend needs to branch on backend-observable truth before rendering (D-11's "everything in one call" precedent, D-41's "fetch on mount + re-read after every mutation, no polling").
**Example:**
```python
# Source: extends plugin/main.py's existing get_state() shape (D-11)
DAEMON_DIR = "/home/deck/frickpad"  # hardcoded constant, mirrors DEFAULT_CONFIG_PATH (D-25)

async def get_state(self) -> dict:
    try:
        installed = os.path.isdir(DAEMON_DIR)
        service = await get_service_status()  # existing helper, unchanged
        config = read_config(self._config_path) if installed else None
        return {
            "ok": True,
            "installed": installed,
            "version": self._version,
            "service": service,
            "config": config,
        }
    except Exception as e:
        _log_error(f"get_state failed: {e}")
        return {"ok": False, "error": str(e)}
```
Filesystem presence of `DAEMON_DIR` is the primary "installed" signal because it is exactly what `install_daemon`/`uninstall_daemon` create/destroy (D-46/D-50) — `systemctl show`'s `LoadState` alone cannot distinguish "never installed" from "installed but stopped" (a currently-uninvestigated gap in the existing `get_service_status()`, see Common Pitfalls #3).

### Pattern 2: Release ZIP staging mirrors `deploy-plugin.sh`'s curated file list
**What:** The CI packaging step stages files into a folder literally named `FrickPad`, using the same explicit file list `deploy-plugin.sh`'s `RSYNC_ARGS` already uses, plus the new `defaults/daemon/` payload.
**When to use:** Any release build — never `zip -r` the whole `plugin/` directory verbatim (see Common Pitfalls #7 for why that breaks the loader's structural check).
**Example:**
```bash
# Source: adapted from deploy-plugin.sh's existing RSYNC_ARGS array (curated, not "the whole tree")
STAGE=out/FrickPad
mkdir -p "$STAGE"
cp -r plugin/dist plugin/main.py plugin/plugin.json plugin/package.json plugin/version.txt "$STAGE/"
cp -r plugin/defaults/daemon "$STAGE/daemon"
cd out && zip -r ../frickpad.zip FrickPad
```

### Anti-Patterns to Avoid
- **Renaming the device's plugin/log directory for D-58:** the source-verified finding above shows this is unnecessary — `plugin_directory` (and therefore the log path) comes from the on-disk folder name `deploy-plugin.sh` already controls, not from `plugin.json`'s `name` field. Don't schedule a directory `mv` for this.
- **Zipping the repo's `plugin/` folder as-is:** produces either the wrong folder name ("plugin" instead of "FrickPad") or the wrong nesting depth depending on how the zip command is invoked — always stage into a deliberately-named folder first (Pattern 2).
- **Shipping `device/config.legion-go-2.json` byte-for-byte as the fresh-install config:** it's a flat v1 fixture (its own `_comment` says so) that would trigger an unnecessary migration-on-first-boot and inherit the (now-fixed) "Migrated" label bug. Synthesize a proper v2 document instead (Common Pitfalls #2).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Recursive daemon-payload copy with correct ownership | Manual `os.walk` + per-file open/write loop | `shutil.copytree(src, dst, dirs_exist_ok=True)` (stdlib), then reuse the existing `_apply_target_perms` pattern for the config file specifically | stdlib gives correct recursive copy semantics for free; only the config.json write needs the atomic+perms treatment `save_config` already implements |
| ZIP internal layout | Guessing folder depth / naming from memory | The verified layout: single top-level folder matching `plugin.json`'s `name`, containing `dist/`, `main.py`, `plugin.json`, `package.json` at depth 1 [CITED: decky-plugin-template README + decky-loader browser.py source] | A wrong depth silently fails Decky's own structural check (`file.count("/") == 1`) with no useful error surfaced to the installing user |
| Re-blocked-touchpad detection | New regex/parsing logic duplicated in `plugin/main.py` | Extend the already-idempotent `device/patch-inputplumber.py` with a `--check` (dry-run, no write) mode and shell out to it from the backend | The regex that defines "patched" already lives in one place and is proven correct on-device; duplicating it in Python plugin code risks drift |
| Systemd unit install/enable, HUP reload | New ad-hoc subprocess wrapper | Reuse `run_command`/`_run_command_with_timeout`/`self._lock` exactly as `toggle_service`/`save_config` already do (D-23/D-24) | Same timeout, sanitized-env, absolute-path, and serialization guarantees the existing verbs rely on |
| Clean-semver stamping for tagged releases | A second, parallel version-stamping script | Extend `plugin/scripts/stamp-version.mjs` with an env-var override (e.g. `FRICKPAD_RELEASE_VERSION`) checked before the git-sha fallback | One script remains the single source of truth for both `version.txt` and `src/version.ts`; avoids the two ever disagreeing (the exact failure mode D-20/D-22 were created to prevent) |
| Creating/uploading the GitHub Release | Hand-rolled `curl` calls to the GitHub REST API | `softprops/action-gh-release@v2` | Handles create-vs-update, asset upload, and release-notes generation in one step; proven in a real Decky-plugin release workflow |

**Key insight:** Every new privileged operation in this phase (install, uninstall, fix-touchpad) is structurally identical to the RPC verbs Phase 2 already built and hardened (D-11..D-26) — absolute paths, sanitized env, bounded timeouts, one shared lock, never-raise-across-RPC, never-optimistic UI. The temptation in a "one big Install button" phase is to write one large ad-hoc script; resist it and decompose into the same small, individually-testable pure functions the existing verbs use.

## Runtime State Inventory

> Phase 4 is not primarily a rename phase, but it carries forward D-58 (plugin display-name change) and D-59 (preset-label fix), both of which touch already-migrated device state from the prior `ggglide → FrickPad` cutover. Inventoried explicitly per the rename/migration trigger.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | Live device `~/frickpad/config.json` still has `presets.custom1.label == "Migrated"` (D-59) — confirmed by reading `device/config.legion-go-2.json`'s sibling `config.example.json`, which already shows the *corrected* `"Custom 1"` label, meaning the repo-side migration default was already fixed but the **already-migrated live device document** was not. | Data migration: next `deploy-plugin.sh`/`save_config` cycle (or a one-time manual `config.json` edit) must rewrite the live label field. Not a code edit alone — the value already exists on disk in its pre-fix form. |
| Live service config | None — the daemon's systemd unit and InputPlumber patch are file-based (git-tracked patterns), not stored in an opaque external service DB. | None. |
| OS-registered state | `plugin.json`'s `name` field changes `"frickpad"` → `"FrickPad"` (D-58). **Corrected finding:** this does NOT require renaming `/etc/systemd/system/frickpad.service`, `~/frickpad/`, or `~/homebrew/plugins/frickpad/` — none of those are keyed by `plugin.json`'s `name` field (see Summary point 2 and Common Pitfalls #1). Only the JSON field itself changes. | Code edit only (`plugin/plugin.json`). No OS-level re-registration needed, contrary to the CONTEXT.md D-58 note's original assumption. |
| Secrets/env vars | None — this phase introduces no new secrets. `GITHUB_TOKEN` used by `softprops/action-gh-release` is CI-ephemeral and auto-provided by GitHub Actions, not a repo secret to manage. | None. |
| Build artifacts | `deploy-plugin.sh`'s staleness-grep candidates (`~/homebrew/logs/frickpad/*.log` etc.) are unaffected by the `plugin.json` name change per the corrected finding above — they already key off the directory name, which doesn't change. | None — verified via source, not assumed. |

## Common Pitfalls

### Pitfall 1: Assuming the ZIP's internal folder name must equal `plugin.json`'s `name` field (or vice versa)
**What goes wrong:** Planning a migration/rename step under the belief that Decky derives install paths from the declared plugin name.
**Why it happens:** It's a reasonable mental model for how "app manifests" usually work, and matches how the plugin's *identity* (dedup, reload) does work — just not its *file paths*.
**How to avoid:** Trust the source-verified split: `plugin.json`'s `name` field keys the in-memory registry (`self.plugins[name]`) and is read out of the zip's `plugin.json` for install-time bookkeeping; the on-disk directory name (and therefore all path-derived behavior — logs, dist bundle serving, data dir) comes from whatever `listdir()` finds, i.e. whatever the zip's internal folder — or `deploy-plugin.sh`'s rsync target — was actually named.
**Warning signs:** A plan step that says "migrate `~/homebrew/logs/frickpad` to `~/homebrew/logs/FrickPad`" — this is unnecessary per this research.

### Pitfall 2: Shipping `device/config.legion-go-2.json` verbatim as the fresh-install default
**What goes wrong:** A brand-new install ends up going through the v1→v2 migration path on first daemon start (writing a `.v1.bak`, defaulting `active_preset` to a migration-generated `custom1` whose label is the now-fixed-in-code-but-still-wrong-on-disk "Migrated" string) instead of booting straight into a clean v2 document.
**Why it happens:** `device/config.legion-go-2.json` is explicitly documented as "an archival v1 snapshot ... a fresh install should start from `config.example.json` instead" (its own `_comment` field) — easy to overlook when D-52 says "ship the values from this file."
**How to avoid:** Synthesize a proper v2 document (same shape as `config.example.json`) with `presets.custom1`'s `flick_threshold`/`friction`/`speed_scale` overridden to the tuned values (`2500.0`/`3.0`/`0.85`), `curve: 1.0`, `label: "Custom 1"` (D-59's already-fixed label), and `active_preset: "custom1"`. Ship *this* synthesized file as `plugin/defaults/daemon/config.default.json`, not the v1 fixture.
**Warning signs:** A fresh install's first-boot log contains a migration/backup line.

### Pitfall 3: `get_state`'s existing `systemctl show` cannot currently distinguish "not installed" from "installed but stopped"
**What goes wrong:** `systemctl show <unit> -p ActiveState,...` does not fail (rc stays 0) for a unit name that doesn't exist at all — it returns `LoadState=not-found` and empty/false-ish values for the other properties, which today's `service_state_from_props` interprets identically to "installed, inactive, disabled."
**Why it happens:** The existing Phase 2 helper was never designed to answer "does this unit exist at all" — only "what state is it in," under the assumption the unit always exists (Phases 1–3 pre-supposed a manually-deployed daemon).
**How to avoid:** Use filesystem presence of `DAEMON_DIR` (`/home/deck/frickpad`) as the primary `installed` signal (Pattern 1) since that is exactly what install/uninstall create/destroy — don't rely on `systemctl show` alone to answer this question.
**Warning signs:** The pre-install panel view flickers or fails to show for a user who has never installed, because `get_state` reports a plausible-looking (but fabricated) "stopped" service state.

### Pitfall 4: Building the uninstall `rm -rf`-equivalent path from anything other than a hardcoded constant
**What goes wrong:** If `uninstall_daemon()` ever composes its deletion target from RPC input, config content, or any value not baked into the module as a literal (mirroring `DEFAULT_CONFIG_PATH`'s existing pattern), a malformed or malicious value could delete outside `~/frickpad/`.
**Why it happens:** Tempting shortcut when "the full wipe" (D-50) needs to also handle an env-var override for tests (mirroring `CONFIG_PATH_ENV`).
**How to avoid:** Define `DAEMON_DIR` (and its env-override, mirroring `CONFIG_PATH_ENV`/`FRICKPAD_CONFIG_PATH`) once as a module constant; `shutil.rmtree(DAEMON_DIR)` is the only deletion call, never a path built from a variable that isn't this constant.
**Warning signs:** Any `rmtree`/`unlink` call in the new code whose argument isn't literally the `DAEMON_DIR` constant (or a path joined under it, like the unit file path, which is a separate fixed constant of its own).

### Pitfall 5: `plugin_loader` restart / CEF bundle staleness masking a broken Phase 4 build
**What goes wrong:** Same known Phase 2 pitfall (D-22's whole reason for existing) resurfaces because this phase edits both `plugin/main.py` and `plugin/src/index.tsx` again — a stale CEF-cached frontend could appear to work while actually running Phase-3-era code with no install button at all.
**Why it happens:** Decky Loader's frontend bundle caching behavior, already documented as unconfirmed/candidate-list-based in `deploy-plugin.sh`.
**How to avoid:** Continue relying on `deploy-plugin.sh`'s existing DEPLOYED-vs-BUILT staleness check during Phase 4's own on-device verification pass — don't skip it just because this phase's own artifact is the release ZIP, not the rsync path (dev iteration on this phase should still go through `deploy-plugin.sh`, not the ZIP, until the very final release-flow smoke test).
**Warning signs:** The panel doesn't show the new install-only view after a deploy that should have changed it.

### Pitfall 6: GitHub Actions default token permissions block the release step
**What goes wrong:** `softprops/action-gh-release` (or any release-creation action) fails with a 403/permission error creating the release or uploading the asset.
**Why it happens:** Repository/organization-level default `GITHUB_TOKEN` permissions are commonly restricted to read-only; a workflow that doesn't explicitly request write access inherits that restriction.
**How to avoid:** Declare `permissions: contents: write` at the workflow (or at minimum the publish job) level — confirmed in the real example workflow [CITED: aarron-lee/SimpleDeckyTDP release.yml].
**Warning signs:** CI logs show a 403 from the GitHub API on the release-creation step specifically, with the build/zip steps having succeeded.

### Pitfall 7: Zipping the repo's `plugin/` directory verbatim produces the wrong structure
**What goes wrong:** `cd plugin && zip -r ../frickpad.zip .` puts `plugin.json` at the zip root (0 slashes in its path) — fails the loader's `file.count("/") == 1` structural check outright (no plugin.json found at any depth-1 folder). `zip -r frickpad.zip plugin` (from the repo root) instead produces a folder literally named `plugin` — passes the structural check but installs under the wrong, non-`FrickPad` display folder and doesn't include the new `daemon/` payload (which lives outside `plugin/` in the repo, at `device/`).
**Why it happens:** The repo's existing directory layout (`plugin/` for the Decky plugin, `device/` for the daemon-bootstrap files) doesn't match the zip's required internal layout 1:1 — a naive "just zip the folder" instinct misses this.
**How to avoid:** Always stage into a deliberately-named `out/FrickPad/` directory first (Pattern 2), copying files from both `plugin/` and the vendored `defaults/daemon/` payload, then zip *that* staging directory.
**Warning signs:** "Install from ZIP/URL" silently does nothing, or Decky's loader log shows "No plugin.json found in plugin ZIP" / "Multiple plugin.json found in plugin ZIP".

## Code Examples

### Extending `stamp-version.mjs` for clean-semver release builds (D-56)
```javascript
// Source: extends plugin/scripts/stamp-version.mjs's existing buildVersionString()
function buildVersionString() {
  const releaseOverride = process.env.FRICKPAD_RELEASE_VERSION;
  if (releaseOverride && /^\d+\.\d+\.\d+$/.test(releaseOverride)) {
    return releaseOverride; // clean "X.Y.Z" -- no +sha suffix (D-56)
  }
  const pkgVersion = readPackageVersion();
  const sha = gitShortSha();
  const dirty = isDirty();
  if (dirty) {
    return `${pkgVersion}+${sha}-dirty.${utcTimestamp()}`;
  }
  return `${pkgVersion}+${sha}`;
}
```
CI sets `FRICKPAD_RELEASE_VERSION` (stripped of the leading `v`) from `github.ref_name` before running `pnpm run build` on a tag-triggered workflow.

### `--check` mode for `device/patch-inputplumber.py` (supports D-47's "fix touchpad" detection)
```python
# Source: extends device/patch-inputplumber.py's existing PATTERN.subn-based logic
def main() -> int:
    check_only = "--check" in sys.argv
    src = open(CONF).read()
    out, n_block = PATTERN.subn("", src)
    out, n_target = re.subn(r"^  - touchpad\n", "", out, flags=re.M)
    already_patched = (n_block == 0 and n_target == 0)
    if check_only:
        print("patched" if already_patched else "blocked")
        return 0 if already_patched else 1
    if already_patched:
        print("already patched — nothing to change")
        return 0
    # ... existing write path unchanged
```
The plugin backend's `fix_touchpad`/`get_state` check shells out with `--check` (read-only, no `steamos-readonly`/systemd calls) and interprets exit code 1 as `touchpad_blocked: true`.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|---------------|--------|
| Manual rsync/ssh deploy only (Phase 2/3 workflow) | Add a parallel, user-facing release channel: tag-push CI → GitHub Release ZIP → Decky sideload | This phase | The rsync path remains the dev-iteration loop; the ZIP path is the new distribution channel — they coexist, not replace each other |
| Decky loader ZIP-install name resolution: folder-path-derived name only | `plugin.json`'s `name` field takes precedence when present (fixed by decky-loader PR #706, "Plugin install from ZIP getting stuck indefinitely") | Landed upstream before this research's snapshot of `main` | Confirms current `main`-branch behavior already includes this fix — safe to rely on `plugin.json`'s `name` field being read, on any reasonably current Decky Loader (device runs v3.2.8-pre1, well past this fix) |

**Deprecated/outdated:** None identified specific to this phase's scope.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `find_touchpad`'s heuristic upgrade (D-53) can safely stay a simple name-substring preference/deprioritization without needing `EVIOCGPROP`/`INPUT_PROP_POINTER` ioctl-based classification | Architecture Patterns / Don't Hand-Roll (implicit — not covered in a dedicated code example this session, deferred to planner/implementer as Claude's Discretion per CONTEXT.md) | Low — D-53 explicitly scopes this as "small, low-risk change," and the existing `is_touchpad` (ABS_MT + BTN_TOUCH) already filters out most non-touchpad devices; a name-substring refinement is additive, not a replacement of working detection |
| A2 | The `decky` CLI's `defaults/` directory flattening behavior (children merged into the zip root) is CLI-build-specific and does not apply to zips produced by a hand-rolled CI step | Summary point 3, Architecture Patterns | Medium — based on the template README's plain-English description of the CLI's behavior, not on reading the CLI's own source code (only its consuming template's docs were fetched this session); if wrong, the planner should still get correct results either way since the plan is to hand-roll the layout explicitly regardless of what the CLI would have done |
| A3 | GitHub's current default `GITHUB_TOKEN` permissions are read-only unless a workflow explicitly grants `contents: write` | Common Pitfalls #6 | Low — this is current GitHub Actions platform behavior (has been the default since 2023), independent of this project; if a specific org has different defaults configured, the explicit `permissions:` block is required regardless and is harmless to include even if unnecessary |

**If this table is empty:** N/A — see entries above; all three are low/medium-risk and don't block planning, but the planner should be aware A2 in particular could shift where the `defaults/` directory's contents literally land in the final zip if a future implementer reaches for the official CLI instead of the hand-rolled approach this research recommends.

## Open Questions

1. **Where exactly does the vendored daemon source tree get its copy of `src/frickpad/`?**
   - What we know: D-45 requires the daemon payload (sources + unit + default config) inside the plugin ZIP; `plugin/defaults/daemon/` is the recommended staging location.
   - What's unclear: Whether the CI workflow should `cp -r src/frickpad plugin/defaults/daemon/src/frickpad` at build time (keeping a single source of truth in `src/frickpad/`, no drift risk) versus maintaining a second physical copy under `plugin/defaults/` that must be kept in sync manually. The former is clearly better (matches the project's existing "duplicated as data, not imported" caution elsewhere, e.g. `PRESET_IDS`/`DEFAULT_PRESET` in `plugin/main.py`, but that duplication is for the *plugin backend's Python constants*, a much smaller surface than the entire daemon package).
   - Recommendation: CI-time copy from `src/frickpad/` into the staging directory (never a second checked-in copy) — the planner should make this an explicit build/packaging task, not something `defaults/daemon/` holds permanently in git.

2. **Exact `fix_touchpad`/`touchpad_blocked` field wiring into `get_state`'s existing shape.**
   - What we know: D-47 requires detection to "surface a one-tap fix action"; Code Examples above show a `--check` mode for the patch script as the detection mechanism.
   - What's unclear: Whether `touchpad_blocked` should be computed on every `get_state()` call (cheap: one `open()` + regex search, well under the 5s subprocess timeout budget even as a subprocess call) or only surfaced via a dedicated lighter-weight verb to avoid adding subprocess overhead to the hot `get_state` path used for every panel refresh.
   - Recommendation: Given D-41's "no interval polling — fetch on mount + re-read after mutation" policy, `get_state` is already called relatively rarely (not every second); folding the check into `get_state` (matching D-11's single-round-trip philosophy) is likely fine, but the planner should confirm the subprocess overhead is acceptable given the QAM panel's open-frequency, and could gate the check to skip it if `installed: false` already (no daemon = no useful signal from the touchpad check anyway... actually the InputPlumber patch state is independent of daemon install, so this check should probably run regardless of `installed`).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|--------------|-----------|---------|----------|
| `gh` CLI (dev machine, for research/verification only) | Verifying this phase's GitHub Actions/release setup during development | ✓ | authenticated, repo `xinkiex/Lego2-pad` (public) | — |
| pnpm v9 | Frontend build (both `deploy-plugin.sh` and the new CI workflow) | ✓ (already required by Phases 2/3) | pinned per CLAUDE.md | — |
| `zip`/equivalent archiving tool | CI packaging step | ✓ (standard on `ubuntu-latest` GitHub-hosted runners) | — | — |
| `kwriteconfig6`/`qdbus6` | `install_daemon`'s KDE flat-profile step | Device-only (SteamOS/KDE Plasma 6) — not available on the Mac dev machine or GitHub Actions runner | — | None needed — this step only ever runs on-device via the root-flagged backend, never in CI |
| `steamos-readonly`, `systemctl` | `patch-inputplumber.py`, unit management | Device-only | — | None needed — same reasoning |
| GitHub-hosted `ubuntu-latest` runner | CI build/release job | ✓ (standard GitHub Actions offering) | — | — |

**Missing dependencies with no fallback:** none — every device-only tool (`kwriteconfig6`, `systemctl`, `steamos-readonly`) is only ever invoked by the on-device root-flagged backend, never by CI, so there's no environment where a missing dependency would silently block this phase's automated portions.

**Missing dependencies with fallback:** none applicable.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|----------------|---------|-------------------|
| V2 Authentication | No | No auth surface — Decky's own device-local trust model (physical device access + Developer Mode toggle) is the perimeter; this phase doesn't add a new auth boundary |
| V3 Session Management | No | Not applicable — no sessions |
| V4 Access Control | Yes | Root-flag privilege boundary (existing pattern, extended): every new privileged verb (`install_daemon`, `uninstall_daemon`, `fix_touchpad`) must follow the same absolute-path, sanitized-env, bounded-timeout, single-lock discipline as `toggle_service`/`save_config` (D-23/D-24) |
| V5 Input Validation | Yes | Structural validation pattern (`validate_structural`) extended if the synthesized default config is ever accepted as RPC input rather than a build-time-baked file; more importantly, **no new privileged verb accepts a filesystem path as an RPC argument** — every path (`DAEMON_DIR`, unit file path, InputPlumber config path) stays a hardcoded module constant, never derived from caller input (Common Pitfalls #4) |
| V6 Cryptography | No | Not applicable — no new cryptographic operations; the ZIP's SHA-256 is handled entirely by Decky Loader itself (`hash` parameter in `_install`/`_unzip_to_plugin_dir`), not by this project's code |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|-----------------------|
| Path traversal / unbounded deletion via a privileged uninstall verb | Tampering / Elevation of Privilege | Hardcoded `DAEMON_DIR` constant, never RPC-argument-derived (Common Pitfalls #4) — mirrors the existing `DEFAULT_CONFIG_PATH` pattern |
| CI supply-chain: unpinned or over-privileged third-party GitHub Actions | Tampering | Pin all marketplace actions to major-version tags from well-known publishers (table in Standard Stack); scope `permissions: contents: write` to only the job that needs it, not the whole workflow, if the build job doesn't need write access |
| Malicious/malformed ZIP re-uploaded to a spoofed release URL, side-loaded via "Install from URL" | Tampering / Spoofing | Out of this project's control surface — Decky Loader itself supports an optional SHA-256 `hash` check on install (`_unzip_to_plugin_dir`'s `hash` param); documenting the release ZIP's published SHA-256 alongside the GitHub Release (a checksum file or the release notes) is a low-cost mitigation worth including in INSTALL.md, though Decky's own developer-mode ZIP install UI may not surface a hash-entry field for the user — verify during on-device testing whether this is user-facing or store-only plumbing |
| Root-flagged backend executing a subprocess with attacker-influenced arguments | Elevation of Privilege | Continue the existing pattern: fixed argv lists, sanitized minimal `env`, absolute binary paths (`/usr/bin/systemctl` etc.) — no shell interpolation, ever (D-23 precedent, unchanged by this phase) |

## Sources

### Primary (MEDIUM-HIGH confidence — direct source-code inspection this session)
- `SteamDeckHomebrew/decky-loader` `backend/decky_loader/browser.py` (raw file fetched via `gh api`, current `main`) — `_install`, `_unzip_to_plugin_dir`, `find_plugin_folder`, `uninstall_plugin` — ZIP structure requirement, name-resolution precedence, no-rename-on-extract behavior
- `SteamDeckHomebrew/decky-loader` `backend/decky_loader/loader.py` (raw file fetched via `gh api`) — `import_plugins`, `import_plugin` — confirms `plugin_directory` = literal `listdir()` folder name; `self.plugins` dict keyed by `plugin.json`'s `name` field
- `SteamDeckHomebrew/decky-loader` `backend/decky_loader/plugin/plugin.py` (fetched via WebFetch) — confirms log directory path built from `self.plugin_directory`, not `self.name`
- `SteamDeckHomebrew/decky-plugin-template` `README.md` + `defaults/defaults.txt` (fetched via `gh api`) — documented ZIP layout, `defaults/` flattening behavior
- `aarron-lee/SimpleDeckyTDP` `.github/workflows/release.yml` (fetched via `gh api`) — real, working tag-triggered release workflow for a Decky plugin
- Local inspection of `plugin/node_modules/react-icons@5.3.0` (the exact pinned version) — confirmed `FaMousePointer` export exists and matches `FaWind`'s shape

### Secondary (MEDIUM confidence)
- `SteamDeckHomebrew/decky-loader` PR #706 ("fix: Plugin install from ZIP getting stuck indefinitely") — confirms the `plugin.json`-name-precedence behavior was a deliberate, tracked fix, not incidental

### Tertiary (LOW confidence)
- None relied upon for load-bearing claims — all WebSearch-only findings were cross-checked against a primary source fetch before being included in this document.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new packages; the one new icon dependency was verified against the exact locally-installed version
- Architecture (ZIP structure, log-path correction): MEDIUM-HIGH — direct source-code inspection of the current `decky-loader` `main` branch, cross-checked against the official template's documented behavior; not independently verified on the physical device this session (recommend confirming during Phase 4's own on-device verification pass, same discipline as `device/VERIFY-phase-02.md`/`VERIFY-phase-03.md`)
- Pitfalls: HIGH for the source-verified ones (#1, #7); MEDIUM for the reasoning-based ones (#2, #3, #4 — sound engineering inference from the existing codebase's own patterns and documented comments, not independently fetched from an external source)

**Research date:** 2026-07-30
**Valid until:** 2026-08-29 (30 days — Decky Loader's plugin-install code path is stable/slow-moving, but re-verify against `main` if a Decky Loader major version bump lands before this phase executes)
