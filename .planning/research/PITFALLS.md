# Pitfalls Research

**Domain:** Decky Loader plugin development (root backend + React/@decky/ui frontend) for SteamOS, cross-developed on macOS
**Researched:** 2026-07-30
**Confidence:** MEDIUM (cross-checked against decky-loader GitHub issues/PRs and community docs; no single canonical "gotchas" page exists — Decky's own wiki is thin and several fetches returned JS-rendered shells with no body text, so specifics were triangulated across search snippets, not read as full authoritative docs)

## Critical Pitfalls

### Pitfall 1: Blocking the shared asyncio event loop in root backend

**What goes wrong:**
`main.py`'s `Plugin` class runs inside decky-loader's single asyncio event loop. A synchronous, blocking call in any method (`subprocess.run(...)` without `run_in_executor`, `time.sleep`, blocking file I/O with slow disk) stalls the *entire* loader process for that root plugin — not just ggglide. `get_state()`/`toggle_service()`/`save_config()` calls from the frontend will hang, and if other root plugins share the same root backend process model, they can be affected too.

**Why it happens:**
Python devs default to `subprocess.run()` because it's simple and works fine in scripts/tests. It's easy to forget the backend is a long-lived async server, not a one-shot CLI tool, especially when most of this project's existing code (the daemon, diag.py) is synchronous stdlib Python.

**How to avoid:**
- Use `asyncio.create_subprocess_exec` (or wrap `subprocess.run` in `loop.run_in_executor`) for every `systemctl`/file-write call in `main.py`.
- Keep `get_state()` cheap: reading `config.json` and one `systemctl is-active`/`is-enabled` call is fine if async; never poll expensive checks in a tight loop from the backend itself (let the frontend poll on an interval instead).
- Set a timeout on every subprocess call so a hung `systemctl` can't wedge the loop forever.

**Warning signs:**
- Quick Access panel becomes unresponsive (spinner never resolves) after a toggle/slider action.
- Other Decky plugins' panels freeze at the same time ggglide's does.
- `journalctl`/decky logs show the backend call started but never logged a return.

**Phase to address:** Backend implementation phase (root `main.py`), before frontend wiring.

---

### Pitfall 2: `decky-frontend-lib` vs `@decky/ui`/`@decky/api` API mismatch

**What goes wrong:**
Tutorials, example plugins, and even AI-generated snippets frequently mix old `decky-frontend-lib` (DFL) patterns with the new split libraries. The most common breakage: calling `ServerAPI.callPluginMethod(...)` (removed) instead of `call<Args, Ret>(...)` from `@decky/api`; DFL's `call` returns a wrapped result object while `@decky/api`'s `call()` returns the value directly and throws JS errors when the Python side raises — code written against the old contract silently reads `undefined` or crashes on the new one.

**Why it happens:** The rename/split (`decky-frontend-lib` → `@decky/ui` + `@decky/api`) is recent relative to most tutorials still indexed by search engines; copy-pasted examples are the default failure mode.

**How to avoid:**
- Start from the current `decky-plugin-template` (not an older plugin's source) so `package.json` already has `@decky/api`, `@decky/ui`, `@decky/rollup`, and `"type": "module"`.
- Never import from `decky-frontend-lib`. Grep the repo for it before first build.
- Wrap every `call()` in try/catch (or `.catch()`) in the frontend — since backend errors now throw as JS errors, an unguarded call will produce an unhandled promise rejection and a silently broken toggle/slider instead of the toast the design calls for.
- Pin `@decky/ui`/`@decky/api` versions against what's compatible with the installed loader (v3.2.8-pre1) rather than "latest" — being on a pre-release loader channel increases the odds of a version skew with the newest published packages.

**Warning signs:**
- Build succeeds but `plugin_loader` log shows `ServerAPI is not defined` or `call is not a function`.
- Frontend actions silently do nothing (backend never invoked) instead of showing an error toast.
- TypeScript errors referencing types that don't exist in `@decky/ui`.

**Phase to address:** Frontend scaffolding phase, before writing any slider/toggle logic — verify `call()` round-trips with a trivial "ping" method first.

---

### Pitfall 3: Root-flagged backend Python import/subprocess environment quirks

**What goes wrong:**
Two related, independently-confirmed classes of bugs:
1. **Import path**: decky-loader injects its `plugin/imports` path into `sys.path` before loading `main.py`; a wrong relative path assumption in scaffolding code causes `ModuleNotFoundError: No module named 'decky_plugin'` (or the current `decky` module) specifically when deploying/running outside the exact expected directory layout (this bit even the official template's own VSCode task — GitHub issue #392).
2. **Subprocess environment**: the bundled Python interpreter's own `LD_LIBRARY_PATH`/env bleeds into `subprocess`/`os.system` calls, so shelling out to `bash`/`systemctl` can fail with library symbol errors (e.g. `bash: undefined symbol: rl_trim_arg_from_keyseq`, GitHub issue #756) that don't reproduce when the same command is run manually over SSH. This was reported specifically on a **pre-release loader channel** — which is what this device runs (v3.2.8-pre1).

**Why it happens:** The root backend process is spawned by decky-loader with an environment tailored for its own bundled interpreter, not a clean login shell environment. Code that "works when I test it in a normal SSH session" doesn't automatically work inside the plugin process.

**How to avoid:**
- Import `decky` (current module name) via the mechanism decky-loader provides — don't hand-roll `sys.path` manipulation; copy the pattern from the current `decky-plugin-template`, not an old tutorial.
- For every `subprocess`/`systemctl` call in `main.py`, pass an explicit sanitized `env` (e.g. `env={**os.environ, "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}` or strip `LD_LIBRARY_PATH`) rather than trusting the inherited environment, and call binaries by absolute path (`/usr/bin/systemctl`) rather than relying on `$PATH` resolution.
- Test `save_config()`'s `systemctl kill -s HUP ggglide` call specifically through the deployed plugin (not just via manual SSH) before considering the reload path done — SSH-only testing will not catch this class of bug.
- Because the device runs a **pre-release** Decky Loader channel, treat any subprocess-related bug as plausibly a loader bug, not just your own code — check decky-loader's GitHub issues for the pre-release channel before deep-debugging.

**Warning signs:**
- `ModuleNotFoundError` only when launched via `plugin_loader`, never when run manually.
- `systemctl`/subprocess calls that work over plain SSH but fail (non-zero exit, symbol lookup errors) when triggered from the plugin's toggle/save actions.

**Phase to address:** Backend implementation phase — add an explicit manual test step ("toggle from Quick Access, not just SSH") to that phase's verification checklist.

---

### Pitfall 4: Dev-deploy loop — stale frontend from CEF cache / stale backend from un-restarted `plugin_loader`

**What goes wrong:**
Two independent staleness traps compound during iteration:
- **Frontend**: CEF (the embedded Chromium the Steam/Game-Mode UI runs on) aggressively caches the built JS bundle. Rebuilding and rsyncing `dist/index.js` doesn't guarantee the running overlay picks it up — a full Steam client restart is sometimes needed, not just re-opening the Quick Access panel.
- **Backend**: `main.py` changes require `sudo systemctl restart plugin_loader.service` on-device; forgetting this step means you're testing against the previous backend code while believing you deployed the new one, producing confusing "my fix didn't work" sessions.
- **Developer Mode gate**: Decky's own dev conveniences (log viewer, one-click frontend "Reload" button, "Allow Remote CEF Debugging") are hidden behind toggling **Developer mode** in Decky's own settings General tab — easy to skip if following generic "install a plugin" instructions instead of plugin-dev docs, leaving you without the fast reload path and CEF devtools at :8081.

**Why it happens:** Decky's plugin lifecycle spans three independent processes (Steam/CEF UI, `plugin_loader` daemon, and the root backend subprocess), each with its own reload semantics; there's no single "restart everything" command, and generic install docs don't mention the dev-only Developer mode toggle.

**How to avoid:**
- In `deploy.sh`'s plugin path, always end the deploy with `ssh ... sudo systemctl restart plugin_loader` after rsync — never leave it as a manual step.
- Enable Decky's Developer mode once during setup; use its frontend "Reload" button as the first troubleshooting step before assuming code is broken.
- If frontend changes still don't show after Reload, fall back to a full Steam restart (`systemctl --user restart steam` or reboot in Game Mode) before spending time debugging phantom behavior.
- Keep CEF remote debugging (`http://<deck-ip>:8081`) enabled during this milestone to inspect the live DOM/console and confirm which bundle version is actually loaded (e.g. log a version string on plugin init).

**Warning signs:**
- Code changes "don't take effect" despite a clean rebuild and rsync.
- Console/log shows old log lines or an old version string after a supposedly-successful deploy.
- Behavior differs between "freshly booted device" and "been iterating for an hour" sessions — classic cache symptom.

**Phase to address:** Deploy tooling phase (extending `deploy.sh`) — bake the `plugin_loader` restart into the script itself; document the Developer-mode toggle and Reload button in setup.md as a one-time setup step, not something to rediscover per session.

---

### Pitfall 5: Slider live-apply causes call storms / perceived lag in Quick Access

**What goes wrong:**
`@decky/ui`'s slider component fires `onChange` continuously during drag (many events per second while the user's thumb is moving), not just on release. If each event synchronously awaits a round-trip backend call (`save_config` → file write → `systemctl kill -s HUP`), the UI either lags behind the finger/drag or floods the backend with redundant writes and SIGHUPs, and — combined with Pitfall 1 — a slow one can back up the queue and make the slider feel broken.

**Why it happens:** Sliders are the one Quick Access control where "live-apply" (feel the physics change immediately, per this project's success criteria) is explicitly desired, which is in tension with the natural instinct to just call the backend directly in `onChange`.

**How to avoid:**
- Keep the slider's displayed value in local React state, updated synchronously on every `onChange` for instant visual feedback.
- Debounce the actual `save_config()` backend call (the design already specifies ~300ms) — trigger on a pause in dragging, not every tick, and cancel/replace any in-flight debounce timer rather than stacking calls.
- Since `save_config` triggers a SIGHUP + file write, treat it as the expensive path: one write per "settle", not per pixel of drag.
- Verify with the CEF devtools network/console (Pitfall 4's debugging setup) that dragging a slider for 2 seconds produces roughly one backend call, not dozens.

**Warning signs:**
- Physical lag between finger movement and slider thumb position.
- Backend log shows many `save_config` calls per second during a single drag gesture.
- Device fan/CPU spikes noticeably while merely dragging a slider (from write + SIGHUP thrash).

**Phase to address:** Frontend slider implementation phase — this is already anticipated by the approved design's 300ms debounce; the pitfall is *not* designing debounce, it's forgetting to also decouple displayed value from debounced backend value (i.e., don't debounce the local state itself, only the backend write, or the slider will feel unresponsive).

---

### Pitfall 6: macOS-to-SteamOS cross-dev toolchain mismatches

**What goes wrong:**
Building on macOS and deploying to SteamOS over rsync introduces failure modes that don't show up in same-machine development:
- `pnpm`/lockfile version drift — Decky's build tooling (`@decky/rollup`) pins expectations about `pnpm-lock.yaml` format version; a locally-installed `pnpm` that's older/newer than what the template expects produces confusing build or CI-lockfile errors.
- rsync dragging along `node_modules` (huge, macOS-specific `.pnpm` binary shims, `.DS_Store` files) instead of just the built `dist/` + `main.py` + `plugin.json`, bloating deploys and occasionally shipping macOS-only native binaries that don't run on SteamOS.
- File permission bits: rsync without `-a`/explicit mode flags can drop the executable bit on scripts, or (opposite direction) `.DS_Store`/resource-fork cruft ending up on-device.
- Python version skew: the stdlib-only daemon code is written/tested against macOS's Python 3, but decky-loader on-device ships its *own bundled* Python interpreter for the backend (separate from SteamOS's system Python) — a stdlib feature that works in local pytest may not exist in the on-device bundled interpreter's version if there's a mismatch.

**Why it happens:** The existing daemon deploy path (already proven in this project) is pure rsync of `.py` files run by SteamOS's system Python, which mostly sidesteps these issues. The *new* plugin path adds a build step (pnpm/rollup) and a *second, different* Python runtime (Decky's bundled interpreter for the root backend), both absent from the already-validated daemon workflow — easy to assume "deploy just works like it did for the daemon."

**How to avoid:**
- Add explicit `--exclude node_modules --exclude .DS_Store --exclude .git` (or deploy only `dist/`, `main.py`, `plugin.json`, `package.json`) to the plugin's rsync step in `deploy.sh`, mirroring the existing daemon deploy's discipline.
- Pin the `pnpm` version in the plugin's `package.json` (`packageManager` field) or document the required version in setup.md, so a future macOS Node/pnpm upgrade doesn't silently break builds.
- Use `rsync -a` (already preserves permissions/executable bits) and verify with a smoke test (`ssh ... ls -la ~/homebrew/plugins/ggglide`) after first deploy.
- Confirm which Python interpreter `main.py` actually runs under on-device (decky-loader's bundled one, not system `python3`) and avoid relying on stdlib features newer than what that bundled interpreter provides — check version with a log line at plugin startup (`decky.logger.info(sys.version)`).

**Warning signs:**
- Build works locally but device-side plugin fails to load with import/syntax errors tied to Python version.
- Deploy is unexpectedly slow or `~/homebrew/plugins/ggglide` contains a `node_modules` folder.
- Scripts lose executable permission after a deploy (`Permission denied` on-device).

**Phase to address:** Deploy tooling phase (extending `deploy.sh` for the plugin) — same phase as Pitfall 4's `plugin_loader` restart; both are "deploy.sh gets a plugin-aware upgrade" concerns and should be verified together.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|-----------------|------------------|
| Skip debouncing on advanced-section fields (stop_speed, max_speed) since they're collapsed/rarely touched | Less code | Same call-storm risk as main sliders if a user does drag them | Only if those controls are number inputs with explicit apply, not live sliders |
| Call `subprocess.run()` synchronously in `main.py` "just to get it working" during early scaffolding | Faster first working demo | Freezes the whole plugin loader under load (Pitfall 1) | Never past the first scaffolding commit — convert to async before any UI wiring |
| Deploy plugin by rsyncing the whole repo instead of a curated file list | One less script edit | Slow deploys, risk of shipping `node_modules`/dev artifacts to an immutable-adjacent filesystem | Never — curate the deploy list from day one, mirroring the existing daemon deploy.sh discipline |
| Test only via SSH-triggered `main.py` functions, skip testing the actual Quick Access panel path | Faster iteration, no CEF reload wait | Misses loader-injected env/import bugs (Pitfall 3) that only manifest through `plugin_loader` | Acceptable for pure-logic unit tests (schema validation, migration) but not for the toggle/SIGHUP path before calling a phase done |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|-----------------|-------------------|
| `@decky/api` `call()` | Assuming it returns a wrapped result object like old `ServerAPI.callPluginMethod` | Treat return value as the raw Python return value; wrap in try/catch since backend exceptions now throw as JS errors |
| `systemctl` from root backend | Relying on inherited `$PATH`/env from the loader's spawn context | Use absolute binary paths and an explicit sanitized `env=` in subprocess calls |
| `plugin_loader.service` | Assuming a backend code change is live after rsync alone | Always `sudo systemctl restart plugin_loader` after backend deploy |
| Decky's `decky` python module import | Copying old `decky_plugin` sys.path hacks from outdated tutorials | Use the current `decky-plugin-template`'s import pattern verbatim |
| Existing `ggglide.service` (systemd) | Backend `toggle_service`/`save_config` racing the daemon's own gamescope-mode poll (~2s) if both write config around the same time | Treat config.json writes as backend-owned during a save; rely on SIGHUP rather than assuming instant daemon pickup, and don't call `save_config` in a tight loop |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|-----------------|
| Undebounced slider `onChange` → backend call | Laggy slider feel, CPU/fan spike while dragging | Local state for display + debounced backend write (Pitfall 5) | Immediately, on first live-slider interaction — not a scale issue, a correctness issue |
| Synchronous subprocess in async backend | Whole Quick Access panel (all plugins) freezes during a toggle/save | `asyncio.create_subprocess_exec` / `run_in_executor` (Pitfall 1) | Any call that takes >tens of ms, which `systemctl` calls routinely do |
| Frontend polling `get_state()` too aggressively for "live" status display | Battery/CPU drain from panel left open in background, backend log spam | Poll only while the panel is visibly open/mounted; reasonable interval (e.g. 1-2s), not sub-second | Noticeable on handheld battery life if panel stays mounted while gaming |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Root backend blindly trusting frontend-sent `config` dict in `save_config()` | A bug (or, later, a malicious frontend if ever multi-user) writes arbitrary keys/values that the demon's stricter validation would reject, or writes outside expected value ranges before the daemon even sees it | Re-run the *same* schema/range validation in the backend that the daemon enforces, reject unknown keys server-side, not just trust the UI's slider bounds |
| Root backend shelling out with string-interpolated commands (`f"systemctl kill -s HUP {name}"`) | Command injection if any value is ever attacker/user-influenced | Always use list-form `subprocess` args, never shell string interpolation, even though today's values are locally fixed |
| Leaving CEF remote debugging enabled after this dev milestone | Exposes a debug port (8081) on the local network with DOM/JS execution access | Treat CEF remote debugging as a temporary dev-only setting; note it in setup.md as something to disable before considering the device "done" for the milestone |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-------------------|
| Slider allows dragging while `default` preset is active without the "save as custom" prompt firing reliably | User thinks they changed default physics; changes silently discarded or applied to the wrong slot | Gate the slider's `onChange`/`onChangeEnd` handler on preset identity check *before* any live-apply happens, exactly as the design specifies — verify this path with a manual test, not just code review |
| No feedback distinguishing "service is off" from "service is on but plugin can't reach it" | User toggles and sees no visible difference, assumes it's broken | Toast/error surface for `get_state`/`toggle_service` failures, per design; add a distinct "unreachable" visual state, not just treating errors as "off" |
| Advanced section defaults collapsed, but auto-mode assignments buried under it too if miscategorized | User can't find why physics "randomly" changes when they enter Game Mode (it's auto-switch, not a bug) | Keep Auto-mode section visible/uncollapsed per the design (it's a distinct section from Advanced) — don't let it drift into the collapsed Advanced group during implementation |

## "Looks Done But Isn't" Checklist

- [ ] **Slider live-apply:** Often missing the "displayed value updates instantly, backend write is debounced" split — verify by dragging slowly and watching for stutter, and by checking backend logs show ~1 call per settle, not per frame.
- [ ] **Toggle/save error handling:** Often missing actual error propagation from a failed `systemctl`/file-write to a visible toast — verify by intentionally breaking something (e.g. temporarily `chmod`-lock config.json) and confirming a toast appears, not a silent no-op.
- [ ] **`plugin_loader` restart on deploy:** Often missing from the deploy script itself (left as a manual step the developer forgets) — verify `deploy.sh` output explicitly shows the restart command running.
- [ ] **Reload after frontend deploy:** Often "looks deployed" but CEF is still serving cached JS — verify by logging a build timestamp/version string on plugin mount and confirming it changes after each deploy.
- [ ] **Default-preset immutability:** Often enforced in the UI's happy path but not when a slider is dragged via keyboard/DPad focus instead of stick — verify the "save as custom" prompt fires via every input method Quick Access supports, not just the one tested during development.
- [ ] **Auto-mode assignment fallback to a deleted/empty custom slot:** Often works when tested in the direction "assign then delete," but not "delete the currently-assigned slot's contents while it's the active assignment" — verify against the design's stated fallback-to-default rule.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|-----------------|------------------|
| Frontend CEF cache stuck on stale bundle | LOW | Use Decky's dev "Reload" button first; if that fails, full Steam restart; last resort, reboot device |
| Backend event loop frozen by a blocking call | MEDIUM | `sudo systemctl restart plugin_loader` recovers the loader; then fix the offending call to be async before redeploying |
| `decky_plugin`/`decky` import path wrong post-deploy | LOW | Compare against current `decky-plugin-template`'s import snippet, fix path math, redeploy + restart `plugin_loader` |
| Config corrupted by a bad `save_config()` write mid-migration | LOW | Daemon's own SIGHUP handler already logs and keeps the old in-memory config on bad JSON per the design; worst case, restore from the v1 backup the migration path should leave behind |
| Root-owned files blocking later manual edits from the `deck` user | LOW | `sudo chown deck:deck` the affected file(s); prevent recurrence by having the root backend `chown` after every write if the daemon (non-root) also needs to touch the same file |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|-------------------|----------------|
| Blocking the shared event loop (Pitfall 1) | Backend implementation phase | Toggle/save actions stay responsive while another root plugin (of the 10 already installed) is also active; no loader freeze under a rapid sequence of calls |
| DFL vs @decky/ui/api mismatch (Pitfall 2) | Frontend scaffolding phase | A trivial ping `call()` round-trips successfully before any slider/toggle code is written |
| Root backend import/subprocess env quirks (Pitfall 3) | Backend implementation phase | `save_config`'s SIGHUP path tested through the actual deployed plugin (not just SSH), on the pre-release loader channel |
| Dev-deploy staleness (CEF cache, `plugin_loader` restart, Developer mode) (Pitfall 4) | Deploy tooling phase | `deploy.sh` plugin path ends with an on-device `plugin_loader` restart; a version string logged in both frontend console and backend log confirms freshness after each deploy |
| Slider call storms (Pitfall 5) | Frontend slider implementation phase | Dragging a slider for several seconds produces roughly one backend call at drag end/pause, not one per event; displayed value never visibly lags the finger |
| macOS→SteamOS toolchain mismatches (Pitfall 6) | Deploy tooling phase | `~/homebrew/plugins/ggglide` on-device contains only curated build output (no `node_modules`/`.DS_Store`); executable bits intact; bundled backend Python version logged and confirmed compatible with code written |

## Sources

- [Migrating to the new decky API | Deckbrew](https://wiki.deckbrew.xyz/en/plugin-dev/new-api-migration) — MEDIUM (search-snippet corroborated, page body itself not directly retrievable)
- [decky-frontend-lib CHANGELOG](https://github.com/SteamDeckHomebrew/decky-frontend-lib/blob/main/CHANGELOG.md) — MEDIUM (official repo)
- [@decky/ui on npm](https://www.npmjs.com/package/@decky/ui) — MEDIUM (official package registry)
- [decky-plugin-template](https://github.com/SteamDeckHomebrew/decky-plugin-template) — MEDIUM (official template repo)
- [Root Access | Deckbrew](https://wiki.deckbrew.xyz/en/user-guide/root) — LOW (title-only fetch, content triangulated from search snippets)
- [Testing your plugin? — decky-loader Discussion #298](https://github.com/SteamDeckHomebrew/decky-loader/discussions/298) — MEDIUM (official repo discussion, community-maintained)
- [decky-loader issue #756 — subprocess symbol lookup error on prerelease channel](https://github.com/SteamDeckHomebrew/decky-loader/issues/756) — MEDIUM (official repo issue, matches this project's pre-release loader version)
- [decky-loader issue #392 — decky_loader module not found via VSCode deployandrun](https://github.com/SteamDeckHomebrew/decky-loader/issues/392) — MEDIUM (official repo issue)
- [decky-loader PR #827 — respect PATH when creating subprocess](https://github.com/SteamDeckHomebrew/decky-loader) (referenced via search, not directly opened) — LOW
- [decky.pyi — decky-loader plugin imports interface](https://github.com/SteamDeckHomebrew/decky-loader/blob/main/backend/decky_loader/plugin/imports/decky.pyi) — MEDIUM (official repo source)
- General React debounce patterns (developerway.com, dev.to) — LOW, used only as generic engineering background, not Decky-specific

---
*Pitfalls research for: Decky Loader plugin development (ggglide milestone)*
*Researched: 2026-07-30*
