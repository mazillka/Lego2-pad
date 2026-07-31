# Milestones

## v1.0 MVP (Shipped: 2026-07-31)

**Phases completed:** 4 phases, 18 plans, 36 tasks

**Delivered:** A stranger can install FrickPad on a Legion Go 2 with zero terminal and zero password — GitHub Release v1.0.0 → Decky sideload → one Install press → macbook-style touchpad inertia, tunable live from the QAM. Verified cold on real hardware.

**Stats:** 189 commits, 146 files, +30,350 lines, 2 days (2026-07-30 → 2026-07-31). Release: https://github.com/xinkiex/Lego2-pad/releases/tag/v1.0.0

**Known deferred items:** 1 (documented N/A — see STATE.md Deferred Items)

**Key accomplishments:**

- Lock-free `ConfigHolder` + SIGHUP handler hot-swaps `AppConfig`/`Preset` in-process (no restart, in-flight glide untouched), and `glide_steps()` gains a distance-preserving linear<->exponential `curve` blend, proven end-to-end with a real signal delivered to the test process.
- `DEFAULT_PRESET`/`PRESET_IDS`/`BOUNDS` module constants give the config v2 schema its preset semantics: an immutable built-in `default` the loader never reads from disk, three always-present labelled custom slots, and a validation layer that rejects a corrupt or out-of-range config whole while quietly tolerating an incomplete or over-specified one — with a non-raising startup path so a bad file can't crash-restart-loop the systemd service.
- `migrate_v1_to_v2()` upgrades the device's flat config on load — backup written first via a same-directory `tempfile.mkstemp` + `os.replace`, tuned physics land in `custom1` labelled "Migrated" with `curve=1.0`, and the real `device/config.legion-go-2.json` snapshot survives the upgrade byte-identically in a regression test.
- `ModeWatcher` thread applies each mode's assigned preset on every desktop<->gamescope transition (started unconditionally, so it works with `grab_in_gamescope` false, the device's default), `read_loop` now rebuilds `TouchTracker` from a fresh config snapshot once per iteration but only when idle so a reload never disturbs a gesture in flight, and `device/VERIFY-phase-01.md` gives the owner a six-check on-device procedure for everything only real hardware can prove.
- Both root-context config write paths (daemon migration, plugin save_config) now preserve an existing file's mode/ownership and derive a new file's ownership from its parent directory, closing gap G-01-5 with a stdlib-only, unprivileged-testable helper duplicated deliberately across the two non-importable trees.
- End-to-end `get_state` tracer slice -- root-flagged Decky plugin reads real systemd state and config.json through async, timed-out, absolute-path subprocess calls, plus a one-command deploy loop with a mechanized DEPLOYED-vs-BUILT staleness verdict
- Root-flagged toggle_service (start+enable / stop+disable, paired for reboot survival) and save_config (whole-document structural validation, atomic write, SIGHUP reload) added to the get_state tracer slice, with a shared asyncio.Lock and a QAM smoke panel exercising all three verbs
- Twenty-way concurrency and hung-subprocess pytest coverage proving BCK-05 under load, a source-and-filesystem-verified no-op `Plugin._uninstall`, and a 9-check on-device verification checklist covering every Phase 2 roadmap success criterion
- Real status/toggle + one live-tuned Friction slider through a shared 300ms per-document debounce into save_config, proven by 19 automated node:test cases including a cross-language drift guard against src/ggglide/glide.py.
- All four physics sliders and the preset/copy-to-slot dropdowns wired through panel-helpers.ts's new preset-domain builders (withActivePreset, withCopyToSlot, presetOptions, customSlotOptions, presetLabel), with a shared saveImmediate flush-and-merge helper preventing dropdown-vs-slider write races.
- Desktop/Game Mode preset-assignment dropdowns with a real null-on-disk opt-out, plus a collapsed Advanced block (Stop speed, Max speed, Tap-click) folded into the same shared 300ms debounce as the main sliders -- the panel is now feature-complete against FRT-01..06.
- A 14-check `device/VERIFY-phase-03.md` covering every FRT criterion, both RESEARCH Open Questions, and all twelve unresolved edge assumptions, plus a fresh sweep confirming all 30 String Inventory literals, all four toolchain gates green, and zero drift in the daemon/backend/lockfile across the whole phase.
- One-press "Install daemon" bootstrap (copy payload, seed config, install+enable unit, best-effort KDE profile) plus a symmetric "Uninstall daemon" full wipe, both behind the shared lock in plugin/main.py, with a vendored plugin/defaults/daemon/ payload and an install-only QAM view gated on get_state's new `installed` field.
- `--check` dry-run mode on the InputPlumber patch script shared by install and repair, a `touchpad_blocked` field and one-tap `fix_touchpad` verb in the plugin backend, a shared Fix-touchpad banner in both panel views, and the mouse-cursor plugin icon.
- One-command sideload ZIP (`package-release.sh`), FrickPad display name, and a tag-push GitHub Actions release pipeline with clean-semver stamping
- `touchpad_preference()` name-ranking in evdev.py reorders `find_touchpad`'s candidates (touchpad-named wins, touchscreen/digitizer/stylus-named loses, `is_touchpad` stays the sole hard gate) and `migrate_v1_to_v2` now labels the migrated slot "Custom 1" instead of the old one-off "Migrated" string.
- INSTALL.md (English end-user install guide, download-to-gliding-cursor with no SSH/build tools/password) and device/VERIFY-phase-04.md (thirteen-check on-device verification checklist, fourth in the series), plus a one-line setup.md pointer.

---
