# Phase 4: Distribution - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-07-30
**Phase:** 4-distribution
**Areas discussed:** Daemon install experience, Uninstall semantics, First-run defaults & hardware, Release packaging & automation, Cosmetics (user-added)

---

## Daemon install experience

| Option | Description | Selected |
|--------|-------------|----------|
| Explicit button | Panel detects missing daemon, shows Install button + explanation | ✓ |
| Auto on first load | Silent root install on first plugin load | |
| Auto with confirmation | Modal on first load | |

| Option | Description | Selected |
|--------|-------------|----------|
| Install view only | Status + Install button + hint; controls hidden pre-install | ✓ |
| Disabled controls | Full panel grayed out with install button on top | |

| Option | Description | Selected |
|--------|-------------|----------|
| Bundled in plugin ZIP | Daemon ships inside the plugin package; offline install | ✓ |
| Download from GitHub | Backend fetches daemon at install time | |

| Option | Description | Selected |
|--------|-------------|----------|
| Everything incl. InputPlumber | Daemon + unit + KDE profile + InputPlumber patch, with post-update re-block detection | ✓ |
| Patch behind its own button | Separate "Fix touchpad" button for the patch | |
| Patch in docs | Manual SSH step | |

**User's choice:** Explicit button; install-only view; bundled payload; full bootstrap including InputPlumber.
**Notes:** User's UX bar: "user just gets zip, uses Decky, points to zip and that's it... okay maybe enter sudo password at some point". Clarified that the root-flagged backend needs no password at all. Initial recommendation was to keep the InputPlumber patch in docs; reversed after the user asked what that means for users — on Legion Go 2 the patch is mandatory (stock config blocks the raw touchpad; without it the daemon sees zero events), and SteamOS updates revert it, so it must be automated with re-block detection.

---

## Uninstall semantics

| Option | Description | Selected |
|--------|-------------|----------|
| Keep no-op + panel button | Decky hook never touches daemon; Advanced-section button is the way out | ✓ |
| Hook removes daemon | One-step cleanup, risky on plugin updates | |
| Hook stops, button removes | Middle ground | |

| Option | Description | Selected |
|--------|-------------|----------|
| Keep config | Leave config.json for future reinstalls | |
| Full wipe | Remove everything including tuning | ✓ |

| Option | Description | Selected |
|--------|-------------|----------|
| Leave system tweaks | InputPlumber patch + KDE entry stay (inert without daemon) | ✓ |
| Revert both | Restore blocked state + delete kcminputrc entry | |

**User's choice:** No-op hook + button; full wipe; leave tweaks.
**Notes:** Full wipe was chosen over the recommended keep-config — uninstall means a genuinely clean exit.

---

## First-run defaults & hardware

| Option | Description | Selected |
|--------|-------------|----------|
| Legion tuning | Ship device/config.legion-go-2.json values as defaults | ✓ |
| Neutral example defaults | Conservative config.example.json values | |

| Option | Description | Selected |
|--------|-------------|----------|
| Smarter heuristic | Prefer Touchpad-named/pointer devices, deprioritize touchscreens | ✓ |
| Keep first-match + docs | No code change | |
| Panel device picker | New dropdown feature | |

| Option | Description | Selected |
|--------|-------------|----------|
| Legion Go 2 first | Verified-device positioning; others best-effort via device_filter | ✓ |
| Generic SteamOS handhelds | Wider claim, unverified | |

**User's choice:** Legion tuning; smarter heuristic; Legion-first positioning.

---

## Release packaging & automation

| Option | Description | Selected |
|--------|-------------|----------|
| Local script + gh | make-release.sh + gh release create | |
| GitHub Actions on tag | CI builds and attaches ZIP on vX.Y.Z tag push | ✓ |
| Script now, CI later | Deferred CI | |

| Option | Description | Selected |
|--------|-------------|----------|
| Clean semver for releases | Tagged builds report X.Y.Z; dev builds keep +sha | ✓ |
| Keep sha stamps everywhere | No scheme change | |

| Option | Description | Selected |
|--------|-------------|----------|
| Single ZIP only | One artifact: plugin with bundled daemon | ✓ |
| ZIP + daemon tarball | Extra standalone daemon archive | |

**User's choice:** GitHub Actions (against the local-script recommendation); clean semver; single ZIP.

---

## Cosmetics (user-added)

Directives given directly by the user (no options presented):
- `custom1` preset label is "Migrated" on the device — must be "Custom 1" (fix migration code + live config)
- Decky-displayed name must be exactly **FrickPad** (plugin.json name is what the list shows; currently lowercase "frickpad")
- Find an icon reflecting a mouse cursor (currently FaWind)

---

## Claude's Discretion

- Exact cursor icon pick from react-icons
- Button/toast/hint copy
- Heuristic implementation details (name-match vs INPUT_PROP), Legion compatibility preserved
- GitHub Actions workflow internals
- Payload location inside the plugin dir
- INSTALL.md structure and tone

## Deferred Ideas

- Update path / update-available indicator for sideloaded installs
- Panel device picker writing device_filter
- Decky store submission (tier 3)
