<!-- GSD:project-start source:PROJECT.md -->

## Project

**FrickPad — инерция тачпада для Legion Go 2**

FrickPad даёт тачпаду Lenovo Legion Go 2 на SteamOS инерцию курсора «как на макбуке»: флик пальцем — курсор продолжает лететь с плавным затуханием; касание — мгновенно останавливается. Состоит из системного демона (чистый Python, evdev/uinput) и — в текущей вехе — Decky Loader-плагина для управления из игрового оверлея. Порт идеи IOrot/ggglide (Windows AutoHotkey) для одного пользователя-владельца устройства.

**Core Value:** Флик по тачпаду ощущается предсказуемо и повторяемо — физика инерции работает в десктопе и Game Mode и настраивается с самого девайса без SSH.

### Constraints

- **Tech stack**: демон — только stdlib Python ≥3.10 — на SteamOS нет pip-зависимостей и компилятора
- **Совместимость**: плагин против Decky Loader v3.2.8 (@decky/ui, @decky/api); бэкенд с флагом root
- **Архитектура**: плагин — тонкий пульт; демон самодостаточен (systemd), работает без Decky — инерция не должна умирать вместе с оверлеем
- **Тестируемость**: физика и логика конфига тестируются pytest на маке без девайса; устройство-зависимое — вручную по чек-листу
- **Деплой**: только rsync/ssh на deck@192.168.50.76; изменения в /usr/share слетают при обновлении SteamOS (повтор патча задокументирован)

<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->

## Technology Stack

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| `@decky/api` | `^1.1.3` (latest published) | Frontend↔backend RPC (`call`, `callable`, `addEventListener`), `definePlugin`, `toaster`, `routerHook` | The current, actively maintained runtime API. Replaces `decky-frontend-lib`'s `ServerAPI`. Requires `plugin.json` `"api_version": 1` and `package.json` `"type": "module"` to activate — Decky Loader's `PluginWrapper` reads `package.json.type === "module"` to select the new `ESMODULE_V1` load path instead of the legacy `LEGACY_EVAL_IIFE` path (verified in `plugin.py`). |
| `@decky/ui` | `^4.11.0` (devDependency; latest release `4.11.4`, published ~13 days before this research date — active cadence) | React component library for the QAM panel: `PanelSection`, `PanelSectionRow`, `ToggleField`, `SliderField`, `DropdownItem`, `ButtonItem`, `staticClasses`, `Navigation` | Per the official migration guide: "`@decky/ui` contains all the react components and similar from DFL, largely unchanged." It's the direct successor of `decky-frontend-lib`'s component layer, same maintainers, same import shapes — just a renamed package plus `ServerAPI` removed. |
| `@decky/rollup` | `^1.0.2` (devDependency) | Preconfigured Rollup preset (`rollup-preset-decky`) — replaces hand-rolled `rollup-plugin-typescript2` / `@rollup/plugin-commonjs` / `@rollup/plugin-node-resolve` configs | Current template's entire `rollup.config.js` is `import deckyPlugin from "@decky/rollup"; export default deckyPlugin({})`. Ships with the new-API migration (Sept 2024+) specifically so plugin authors stop hand-maintaining Rollup boilerplate. |
| `rollup` | `^4.53.3` | Bundler underneath `@decky/rollup` | Pinned transitively by the template; no reason to override. |
| `typescript` | `^5.6.2` | Frontend type-checking / TSX compile | Current template pin. |
| `decky` (Python module) | bundled with Decky Loader (import as `decky`, alias `decky_plugin` kept for back-compat) | Backend runtime: `Plugin` class lifecycle, `decky.logger`, `decky.emit()`, `DECKY_*` path constants, `migrate_*` helpers | This is not an installable pip package — it's injected into `sys.modules` by the loader at plugin-process start (`sandboxed_plugin.py`: `from .imports import decky`). No `pip install` step, no `requirements.txt` needed for a stdlib-only backend (matches this project's existing daemon constraint of "no pip/compiler on immutable SteamOS"). |

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `react-icons` | `^5.3.0` | Icon for the plugin's QAM entry (`FaShip` etc. in template) | Any plugin needing a sidebar icon; Steam's own React/react-icons instance is provided at runtime — do not bundle your own React. |
| `tslib` | `^2.7.0` | TypeScript helper runtime for the compiled output | Standard TS interop dep, pulled in automatically; no action needed beyond declaring it. |
| `@types/react` / `@types/react-dom` | `19.1.1` (exact, not `^`) | Type defs matching Steam's actual injected React 19 runtime | Dev-only; pinned exact by the template because a mismatched major would silently produce wrong JSX types. Do **not** install `react`/`react-dom` themselves as runtime deps — Steam's client injects them; the template's `pnpm.peerDependencyRules.ignoreMissing: ["react","react-dom"]` exists specifically to stop pnpm from complaining about this. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| pnpm **v9** (pinned) | Package manager for the frontend workspace | Template README explicitly warns: "install pnpm v9 to prevent issues with CI during plugin submission." This project isn't submitting to the store, but pin to v9 anyway — it's what the template's lockfile format assumes and what `@decky/rollup` is tested against. Node.js ≥ v16.14 required. |
| Rollup CLI (`pnpm run build` / `pnpm run watch`) | Frontend build | `build` → `rollup -c` (one-shot, for deploy); `watch` → `rollup -c -w` (local iteration against a mounted/synced plugin dir, not applicable to this project's rsync-based deploy flow but useful during development on the Mac). |
| No Docker / no cross-compiler needed | — | Decky's official docs mention Docker only for plugins with **compiled** backends (Go/Rust/etc.) that the `decky` CLI cross-builds. This project's backend is pure-stdlib Python (`main.py` only) — build is frontend-only (`pnpm install && pnpm run build`), then rsync the whole `plugin/` dir to the device, matching the existing `deploy.sh` pattern for the daemon. |

## Installation

# In plugin/ (frontend workspace)

# Core runtime deps

# Dev/build deps

# Supporting

# Build for deploy

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|--------------------------|
| `@decky/api` + `@decky/ui` (`api_version: 1`) | `decky-frontend-lib` (legacy `ServerAPI`, `api_version` absent/0) | Only if maintaining a pre-existing plugin that hasn't migrated yet. Decky Loader does keep the legacy `LEGACY_EVAL_IIFE` load path working for backwards compat ("Migration is totally optional... backwards compatibility is intended to be kept for as long as we can" — official guide), but there is no reason to start a **new** plugin in 2026 on the old API: less ergonomic (`callPluginMethod` returns a wrapped `{success, result}` instead of throwing/returning directly), and the npm package `decky-frontend-lib` has had no release since 2024-03-09 (~2 years stale) despite the GitHub repo not being formally archived. |
| `@decky/rollup` preset | Hand-written `rollup.config.js` with `@rollup/plugin-typescript` + `@rollup/plugin-commonjs` + `@rollup/plugin-node-resolve` | Only if you need Rollup options the preset doesn't expose — even then, prefer passing overrides into `deckyPlugin({...})` (it accepts extra Rollup options) rather than replacing it outright. |
| `"root"` in `plugin.json` `flags` (backend runs setuid/setgid as the effective/root user) | Non-root plugin process that shells out to `sudo systemctl ...` | Non-root would need an interactive sudo password or a NOPASSWD sudoers rule for `systemctl`/`kill -s HUP` on `frickpad.service` — exactly the friction this milestone is trying to avoid ("настраивается с самого девайса без SSH"). Decky's `root` flag is the sanctioned mechanism for exactly this case (verified: `sandboxed_plugin.py` calls `setuid(EFFECTIVE_USER if "root" in self.flags else HOST_USER)` before running the plugin's Python process). |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|--------------|
| `decky-frontend-lib` (npm) | Superseded package, last publish 2024-03-09; `ServerAPI` model is more verbose and returns a `{success, result}` wrapper you must unwrap manually; no `api_version: 1` support | `@decky/api` (`call`/`callable`) + `@decky/ui` (components), with `"api_version": 1` |
| `"flags": ["_root"]` (as literally shipped in the current `decky-plugin-template`'s example `plugin.json`) | The `_root` string does **not** match — verified directly in `decky-loader` source (`plugin.py:53`, `sandboxed_plugin.py:72-76`): the check is exactly `"root" in self.flags`. `"_root"` is either a template placeholder/typo or an intentional "disabled by default" convention, but either way it will **not** grant root execution. | `"flags": ["root"]` (drop the leading underscore) — this is the flag this milestone's spec depends on for `systemctl`/`kill -s HUP` access. |
| `pip install` / `venv` / `requirements.txt` for the plugin backend | SteamOS 3.8 root filesystem is immutable, no compiler, matches the exact constraint already validated for the daemon in this project | stdlib only; vendor pure-Python deps into `py_modules/` if ever unavoidable |
| Manual React/React-DOM as runtime dependencies | Steam's client injects its own React 19 instance at runtime; bundling your own causes duplicate-React / hook errors inside the overlay | `pnpm.peerDependencyRules.ignoreMissing: ["react","react-dom"]` in `package.json`, `@types/react`/`@types/react-dom` as dev-only type defs |
| npm/yarn for the plugin frontend | Template, CI, and store submission tooling standardize on pnpm v9 lockfile format; mixed lockfiles cause submission/CI friction (not this project's concern since it stays out of the store per "Out of Scope", but pnpm is still what `@decky/rollup`/template tooling assumes) | pnpm v9 |

## Stack Patterns by Variant

- Use `callable<Args, Return>("method_name")` from `@decky/api` for each backend method (`get_state`, `toggle_service`, `save_config`), not raw `call()` calls scattered through the UI — `callable` gives you a typed function once, matching the design's slider-debounce → `save_config` pattern.
- Use `toaster.toast({ title, body })` (from `@decky/api`) to surface backend error strings, exactly as the design spec requires ("Ошибки возвращаются фронтенду строкой (показ через toast)").
- Skip `addEventListener`/`decky.emit()` push-events entirely — the design has no live backend→frontend push requirement (state is read via polling/on-toggle `get_state()` calls, not events). Don't add the events plumbing speculatively.
- `routerHook.addRoute(...)` + `Navigation.Navigate(...)` are available in `@decky/api`/`@decky/ui` but the template ships them commented out — leave commented/unused for a single-panel plugin like this one.

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|------------------|-------|
| `@decky/api@^1.1.3` + `@decky/ui@^4.11.0` (`api_version: 1`, `package.json.type: "module"`) | Decky Loader `>= 3.0` | Official migration guide: "The new API is only supported in decky 3.0 and later." Device runs **v3.2.8-pre1** (released 2026-07-25) — comfortably satisfies this; that release is a re-roll of v3.2.2 to purge remnants of an upstream Axios supply-chain incident, not a breaking API change, so behavior matches v3.2.7/v3.2.6 for plugin-dev purposes. |
| `plugin.json` `"api_version"` field | `package.json` `"type": "module"` field | These two must be set **together**. `plugin.json` without `api_version` (or `api_version: 0`) defaults to the legacy `LEGACY_EVAL_IIFE` load type regardless of what's in `package.json`; setting only one and not the other produces a plugin that silently runs on the wrong API surface. |
| `@rollup/rollup-linux-x64-musl@^4.53.3` (present in template's `devDependencies`) | Building on macOS | This is a Rollup platform-native binary package (like `esbuild`'s per-platform packages) — it declares its own `os`/`cpu` fields and pnpm auto-skips installing it on a non-matching platform (macOS). Rollup's own `optionalDependencies` will instead pull the matching `@rollup/rollup-darwin-arm64`/`-x64` binary. No action needed; this project's build happens on the Mac per the existing daemon deploy pattern, and this does not block that. |
| `"root"` flag in `plugin.json.flags` | Backend `systemctl`/`kill -s HUP` calls against `frickpad.service` | Required — without it the plugin backend process runs as the unprivileged `deck` user (`HOST_USER`), which cannot manage a root-owned systemd unit without a password prompt Decky has no way to surface. |

## Sources

- `SteamDeckHomebrew/decky-plugin-template` — raw `plugin.json`, `package.json`, `main.py`, `rollup.config.js`, `README.md` fetched directly (2026-07-30) — HIGH confidence, primary source
- `SteamDeckHomebrew/decky-loader` — raw `backend/decky_loader/plugin/plugin.py` and `backend/decky_loader/plugin/sandboxed_plugin.py` fetched directly — HIGH confidence, verified the `"root" in self.flags` check and the `api_version`/`package.json.type` load-type detection in actual source, not docs paraphrase
- https://wiki.deckbrew.xyz/en/plugin-dev/new-api-migration — official migration guide (fetched full body via reader proxy) — HIGH confidence, primary source for the `@decky/api`/`@decky/ui` split rationale and `api_version: 1` requirement
- https://www.npmjs.com/package/@decky/ui and https://www.npmjs.com/package/@decky/api — version/publish-date lookups — HIGH confidence
- https://www.npmjs.com/package/decky-frontend-lib — confirms last publish 2024-03-09 (staleness claim) — HIGH confidence
- https://github.com/SteamDeckHomebrew/decky-loader/releases — confirms v3.2.8-pre1 published 2026-07-25, changelog note (Axios supply-chain re-roll) — HIGH confidence

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:

- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
