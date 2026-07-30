# Phase 4: Distribution - Context

**Gathered:** 2026-07-30
**Status:** Ready for planning

<domain>
## Phase Boundary

A stranger can install FrickPad without SSH or build tools: they download a single `frickpad.zip` from GitHub Releases, point Decky's developer-mode "Install from ZIP/URL" at it, press one **Install** button in the QAM panel, and the touchpad glides. The phase delivers: the packaged plugin ZIP with the daemon bundled inside, a daemon install/uninstall flow in the root-flagged plugin backend, a GitHub Actions release pipeline, end-user install docs, a smarter touchpad-detection heuristic, and the naming/icon cosmetics (FrickPad display name, Custom 1 label, cursor icon).

</domain>

<decisions>
## Implementation Decisions

### Daemon install experience
- **D-43:** Explicit **Install daemon** button in the QAM panel when the daemon is missing — no silent auto-install on plugin load. User acts once, sees a result toast.
- **D-44:** Pre-install panel is an install-only view: status line ("Daemon not installed"), the Install button, and a short hint. Tuning controls are hidden until a daemon exists.
- **D-45:** The daemon payload (sources + `frickpad.service` unit + default config) ships **inside the plugin ZIP**. Install is a fully offline local copy — plugin and daemon versions can never mismatch. — **Reversibility:** costly — switching to download-at-install later changes the release artifact contract and the backend install path.
- **D-46:** Install does the **full bootstrap** in one press: copy daemon to `~/frickpad/`, install + `enable --now` the unit, write the KDE flat-acceleration `kcminputrc` entry (chowned to deck; takes effect next Desktop login), and run the InputPlumber patch. The patch is **mandatory on Legion Go 2** (stock `50-legion_go_2.yaml` ships the raw evdev touchpad `blocked: true` — without the patch the daemon sees zero events while looking healthy). Patch is idempotent and a clean no-op/skip on hardware without that file.
- **D-47:** The panel **detects the re-blocked state** after SteamOS updates (which rewrite `/usr/share` and revert the patch) and surfaces a one-tap "fix touchpad" action. This is the recurring failure mode for every Legion user — it must not require SSH.
- **D-48:** The whole journey requires **no sudo password** — the root-flagged backend performs all privileged steps. This is the core UX promise of the phase ("zip → Decky → one button").

### Uninstall semantics
- **D-49:** Decky's `_uninstall` hook **stays a no-op** — upholds the Phase 2 decision; a plugin update/reinstall firing the hook must never kill the daemon.
- **D-50:** An explicit **Uninstall daemon** button (panel, Advanced section) is the intentional way out: **full wipe** — stop + disable the unit, remove the unit file, remove `~/frickpad/` **including config.json**. Users who reinstall start fresh.
- **D-51:** Uninstall **leaves system tweaks in place**: the InputPlumber patch (harmless without the daemon; SteamOS updates revert it anyway) and the KDE `kcminputrc` entry (inert without the virtual mouse). No root file surgery for zero user benefit.

### First-run defaults & hardware
- **D-52:** Fresh installs ship the **Legion-tuned physics** (values from `device/config.legion-go-2.json`) as the default config — the audience is Legion Go 2 owners and the first flick should feel right out of the box.
- **D-53:** The daemon gets a **smarter device-selection heuristic**: prefer devices whose name contains "Touchpad" / that look like pointers, deprioritize touchscreens; `device_filter` remains the documented manual override. Small, low-risk change to `find_touchpad`.
- **D-54:** Docs position: **built and verified on Legion Go 2 + SteamOS**; other devices with a raw multitouch touchpad may work via `device_filter` — unsupported but welcome.

### Release packaging & automation
- **D-55:** **GitHub Actions on tag push** (`vX.Y.Z`): CI builds the plugin, bundles the daemon payload, and attaches `frickpad.zip` to the GitHub Release. — **Reversibility:** reversible — a local build script can replace it if CI becomes a burden.
- **D-56:** **Clean semver for releases**: tagged builds report exactly `X.Y.Z` (in QAM, logs, version.txt); dev builds keep the existing `0.1.0+sha` stamp scheme.
- **D-57:** **Single ZIP artifact only** — the plugin with the daemon bundled inside. No standalone daemon tarball. ZIP structure must match Decky sideload expectations (top-level `frickpad/` folder... verify exact layout during research).

### Cosmetics (user-directed)
- **D-58:** `plugin.json` `name` changes `"frickpad"` → `"FrickPad"` — the Decky plugin list must display **FrickPad with exact case**. Follow-through required: Decky derives `~/homebrew/logs/<name>` from it, so `deploy-plugin.sh`'s staleness grep and any log-path references must track the new name, and the device's existing plugin/log dirs need a one-time migration at next deploy.
- **D-59:** The `custom1` preset label **"Migrated" → "Custom 1"**: fix the migration default label in `src/frickpad/glide.py` (line ~210) AND one-time fix of the live device `config.json` (currently `custom1.label == "Migrated"`, active preset).
- **D-60:** Plugin icon: replace `FaWind` with a **mouse-cursor-themed** react-icons icon.

### Claude's Discretion
- Exact react-icons cursor icon choice (e.g. `FaMousePointer`, `LuMousePointer2`, `BsCursorFill`).
- Install/uninstall button copy, toast wording, and the pre-install hint text (English, concise).
- Exact touchpad-preference heuristic implementation (name match vs INPUT_PROP-based), as long as the Legion Go 2 keeps matching its touchpad and `device_filter` still overrides.
- GitHub Actions workflow details (runner, pnpm caching, release-notes generation).
- Where the bundled daemon payload lives inside the plugin dir (e.g. `defaults/` per Decky conventions — research confirms).
- INSTALL.md structure and tone.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Device install/migration mechanics
- `device/MIGRATION-frickpad.md` — the manual cutover runbook; documents ordering constraints (old daemon down before new up), the KDE profile keying, and why config.json must be preserved on moves
- `device/patch-inputplumber.py` — the InputPlumber unblock patch the Install button must run; idempotent, backs up beside itself, edits `/usr/share/inputplumber/devices/50-legion_go_2.yaml`
- `device/frickpad.service` — the unit file the installer writes to `/etc/systemd/system/`
- `device/config.legion-go-2.json` — the tuned physics values that become fresh-install defaults (D-52)
- `setup.md` §8-10 — live-tuning results, InputPlumber background, KDE flat-profile command — source material for INSTALL.md

### Plugin & deploy contracts
- `plugin/plugin.json` — root flag, name field (changes to "FrickPad" per D-58)
- `plugin/main.py` — root backend; install/uninstall verbs land here; `_uninstall` no-op stays (D-49); existing subprocess conventions (absolute paths, sanitized env, timeouts, asyncio.Lock) apply to new verbs
- `deploy-plugin.sh` — staleness-check pattern (DEPLOYED vs BUILT) that the release ZIP and name change must not break
- `.claude/CLAUDE.md` — Decky stack constraints (api_version 1, pnpm v9, no store submission tooling assumed)

### Prior decisions that bind this phase
- `.planning/phases/02-plugin-backend-and-deploy-loop/02-CONTEXT.md` — D-11..D-26: RPC contract, root-backend conventions, version stamping, `_uninstall` no-op rationale
- `.planning/phases/03-qam-control-panel/03-CONTEXT.md` — D-27..D-42: panel structure the install view slots into (status-first ordering, toast conventions, refresh policy)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `plugin/main.py` subprocess helpers: absolute-path `asyncio.create_subprocess_exec`, sanitized env, `wait_for` timeouts, mutation lock — install/uninstall verbs follow the same pattern
- `_apply_target_perms` (both trees): permission-preserving write helper — reuse for installer-written config.json (must land deck:deck 0644, not root-owned)
- `device/patch-inputplumber.py`: already idempotent + self-backing-up; can be vendored into the plugin payload and invoked by the backend
- Version stamping (`plugin/scripts/stamp-version.mjs` + version.txt): extend for clean-semver release builds (D-56)
- `get_state` single-round-trip shape: install-state detection (daemon present? unit active? touchpad blocked?) extends this payload rather than adding new polling verbs

### Established Patterns
- Daemon is the authority; plugin stays thin — installer copies files and manages the unit but never grows physics/config logic
- Errors return `{ok: false, error}` and toast; no exceptions across RPC
- Panel refresh: fetch on mount + re-read after every mutation (no polling) — install/fix actions follow the same re-read-after-mutate rule

### Integration Points
- `find_touchpad` in `src/frickpad/glide.py` — the heuristic change (D-53) lands here; `is_touchpad` property in `src/frickpad/evdev.py` may grow touchscreen deprioritization
- `src/frickpad/glide.py:210` — "Migrated" label fix (D-59)
- `plugin/src/index.tsx` — install-only view branches on new install-state fields from `get_state`; icon swap at line ~510
- Device state today: daemon live at `~/frickpad/` with tuned config, plugin at `~/homebrew/plugins/frickpad` — the D-58 name change implies one more device-side dir/log migration at next deploy

</code_context>

<specifics>
## Specific Ideas

- The UX bar the user set: "user just gets zip, uses Decky, points to zip and that's it" — zero terminal, and (better than they hoped) zero password, since the root backend does all privileged work.
- Display name must be exactly **FrickPad** (capital F, capital P) everywhere a user sees it.
- Icon should "reflect a mouse cursor".

</specifics>

<deferred>
## Deferred Ideas

- **Update path / update checks** — sideloaded Decky plugins don't auto-update; an "update available" indicator or self-update flow is its own future capability. For now docs say "download the new ZIP and reinstall".
- **Panel device picker** (dropdown of candidate input devices writing `device_filter`) — declined in favor of the heuristic + docs; revisit if non-Legion users actually show up.
- **Decky store submission** — explicitly out of scope for this milestone (PROJECT.md); tier-3 path if the ZIP proves itself.

</deferred>

---

*Phase: 4-Distribution*
*Context gathered: 2026-07-30*
