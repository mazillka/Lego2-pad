# Phase 4 on-device verification checklist

Everything Phase 4 claims that the Mac toolchain structurally cannot reach: whether
Decky's real loader actually accepts `frickpad.zip` and shows the plugin as `FrickPad`,
whether the one-press install truly asks for no password and leaves every on-device
effect it claims, whether a SteamOS-reverted InputPlumber block is genuinely detected and
repaired by a single tap, and whether the whole "zip → Decky → one button" journey holds
up starting from nothing but the Releases page. Thirteen checks below; work through them
in order on the real device.

**Why these exist as a device checklist, not more pytest:** `pytest`/`tsc`/`rollup` prove
`package-release.sh` produces a structurally correct archive, that `install_daemon`'s
Python logic runs its steps in the right order against fakes, and that the panel compiles
— none of that proves Decky Loader's real "Install from ZIP/URL" path accepts the archive,
that `systemctl`/`kwriteconfig6` actually succeed under decky-loader's own root-flagged
subprocess environment (still sparsely documented per Phase 2's own research), or that a
real SteamOS update's InputPlumber rewrite is genuinely detected and repaired. Phases 1
through 3 each ended with exactly this kind of checklist for exactly this reason, and all
three are still open in STATE.md's Deferred Verification table; this is the fourth.

**Device:** `deck@192.168.50.76` (matches `deploy-plugin.sh`'s default `GLIDE_HOST`;
substitute your own IP if it has changed — check with `ip -4 addr show wlan0 | grep inet`
per `setup.md` §1 if unsure).

**Deploy first, every time before starting check 1** — this uses the dev rsync path
(`deploy-plugin.sh`), which is the correct way to get *this phase's committed code* onto
the device fast, even though checks 1 and 13 additionally exercise the real release ZIP
sideload path separately:

    GLIDE_HOST=deck@192.168.50.76 ./deploy-plugin.sh

**Expected verdict:** the script must print `DEPLOYED == BUILT (<version>)` and exit 0 —
this is the DEPLOYED-vs-BUILT staleness verdict (D-22, RESEARCH.md Common Pitfall 5). A
stale CEF-cached frontend bundle can make a missing Install button look like a working
panel; do not start check 1 until this verdict is clean. If it reports `STALE:
BUILT=... DEPLOYED=...` or `Deployed version: NOT FOUND`, resolve that first (see
`deploy-plugin.sh`'s own troubleshooting output) — nothing below is trustworthy until
this passes.

**Follow the daemon's log throughout** (run in a second terminal for the whole session):

    ssh -t deck@192.168.50.76 'journalctl -u frickpad -f'

**Follow `plugin_loader`'s log** in a third terminal — needed for check 1's real sideload
and useful any time a step misbehaves:

    ssh -t deck@192.168.50.76 'sudo journalctl -u plugin_loader -f'

**Note on directory names:** the dev rsync path (`deploy-plugin.sh`) always targets
`~/homebrew/plugins/frickpad/` (lowercase, hardcoded in the script, unrelated to
`plugin.json`'s display name). A real sideload of `frickpad.zip` through Decky's
"Install from ZIP/URL" instead creates `~/homebrew/plugins/FrickPad/` (capital F/P,
because the zip's internal top-level folder is named `FrickPad` — D-58, RESEARCH.md
Summary point 1). Check 1 below is the only check that exercises the real sideload path
and therefore the only one where `FrickPad/` (capitalized) is the correct directory to
inspect; every other check assumes the dev rsync deploy above and uses `frickpad/`
(lowercase).

---

## Check 1 — Sideload the real artifact via Install from ZIP/URL

On the Mac, build the real release archive and verify its checksum:

    ./package-release.sh
    shasum -a 256 -c release/frickpad.zip.sha256

Get `release/frickpad.zip` onto the device (e.g. `scp release/frickpad.zip
deck@192.168.50.76:`), then on the device open Decky Loader's settings → Developer →
**Install from ZIP/URL**, and point it at the file.

**Expected:** the install completes with no error in Decky's own UI, and the plugin list
shows an entry reading exactly `FrickPad` (capital F, capital P) with a mouse-cursor
icon. Confirm the on-disk result over SSH:

    ssh deck@192.168.50.76 'ls ~/homebrew/plugins/FrickPad/plugin.json ~/homebrew/plugins/FrickPad/dist/index.js ~/homebrew/plugins/FrickPad/defaults/daemon/frickpad.service'

All three paths must exist.

**What a failure means:** a silent no-op (nothing happens, no plugin appears) points at
the ZIP's folder depth being wrong — re-run `package-release.sh`'s own self-verify step
(it already asserts a single `plugin.json` at zip-path depth 1; if that passed but the
device still rejects it, capture the `plugin_loader` log around the install attempt). A
plugin list entry reading `frickpad` (lowercase) instead of `FrickPad` means
`plugin.json`'s `name` field regressed — check `plugin/plugin.json` directly. A missing
`defaults/daemon/frickpad.service` path means the release archive is missing the vendored
payload — re-run `package-release.sh` and check its own self-verify output for the exact
missing entry.

## Check 2 — Pre-install view

With no `~/frickpad` present on the device (a genuinely fresh install, or after running
**Uninstall daemon** — see check 9), open the QAM panel and find FrickPad.

**Expected:** the panel shows exactly the install-only view: a status line reading
`Daemon not installed · v<version>`, a single **Install daemon** button, and the hint text
underneath it. None of the tuning controls (Preset dropdown, sliders, Desktop/Game Mode
dropdowns, Show advanced) are visible.

**What a failure means:** any tuning control visible in this state means the panel's
`state?.installed === false` branch in `plugin/src/index.tsx` isn't gating correctly, or
`get_state`'s `installed` field is wrong — check `daemon_dir()`'s resolved path
(`/home/deck/frickpad` by default) actually doesn't exist yet.

## Check 3 — Sentinel config survives install

Before installing, pre-create a recognisable `config.json` by hand:

    ssh deck@192.168.50.76 'mkdir -p ~/frickpad && echo "{\"version\":2,\"active_preset\":\"custom1\",\"presets\":{\"custom1\":{\"label\":\"SENTINEL-DO-NOT-OVERWRITE\",\"flick_threshold\":9999,\"friction\":9999,\"speed_scale\":9999,\"curve\":0.5,\"stop_speed\":99,\"max_speed\":9999,\"tap_click_in_gamescope\":false}}}" > ~/frickpad/config.json'
    ssh deck@192.168.50.76 'md5sum ~/frickpad/config.json'

Note the checksum, then press **Install daemon** in the panel.

**Expected:** after install completes, re-run the checksum command — it reports the exact
same hash. The file is byte-identical; `install_daemon` never touched it.

**What a failure means:** a changed hash means `_seed_default_config`'s existence check
regressed — it must only write `config.default.json` when `config.json` is absent. This is
the on-device proof of the never-clobber rule (04-01-SUMMARY.md's D2 coverage entry).

## Check 4 — One-press install, no password, and every on-device effect

With `~/frickpad` removed again (`ssh deck@192.168.50.76 'rm -rf ~/frickpad'` — or via a
prior **Uninstall daemon**, check 9), open the panel and press **Install daemon** exactly
once.

**Expected, in order:**

1. No password prompt appears anywhere on the device or in any terminal — the whole
   journey requires zero sudo interaction (D-48).
2. A result toast appears (`Daemon installed and running`, or a warnings summary if a
   best-effort step like the KDE profile failed).
3. The panel transitions from the install-only view to the full control view.

Then confirm each effect over SSH:

    ssh deck@192.168.50.76 'ls -la ~/frickpad; stat -c "%U:%G" ~/frickpad/config.json'
    ssh deck@192.168.50.76 'systemctl is-enabled frickpad; systemctl is-active frickpad'
    ssh deck@192.168.50.76 'cat /etc/systemd/system/frickpad.service'
    ssh deck@192.168.50.76 'kreadconfig6 --file kcminputrc --group Libinput --group 26471 --group 26471 --group "frickpad virtual mouse" --key PointerAccelerationProfile'
    ssh deck@192.168.50.76 'grep -A2 "^  - id: touchpad" /usr/share/inputplumber/devices/50-legion_go_2.yaml || echo "no blocked touchpad entry"'

**Expected:** `~/frickpad` exists and `config.json` is owned `deck:deck`; the unit is
`enabled`/`active`; the unit file at `/etc/systemd/system/frickpad.service` matches
`device/frickpad.service`; the `kcminputrc` read returns `1`; the InputPlumber grep finds
no blocked touchpad entry (i.e. the patch applied). Finally, flick the touchpad — inertia
works.

**What a failure means:** a password prompt at any point is a full failure of D-48 and
should be reported plainly, naming which step triggered it. A missing or wrong effect
narrows to the specific `install_daemon` step that owns it — `_copy_payload_package` /
`_seed_default_config` (daemon files, config), `_install_unit` + `daemon-reload` +
`enable --now` (unit), `_write_kde_flat_profile` (kcminputrc — best-effort, check the
returned `warnings` array first), or `_run_inputplumber_patch` (InputPlumber — also
best-effort).

## Check 5 — Fresh-default physics, no migration line

Immediately after check 4's fresh install (no sentinel config involved), read the config
and the daemon's first-boot log:

    ssh deck@192.168.50.76 'cat ~/frickpad/config.json'
    ssh deck@192.168.50.76 'journalctl -u frickpad --no-pager | head -30'

**Expected:** `active_preset` is `custom1`, `presets.custom1.label` reads `Custom 1` (not
`Migrated`), and the tuned values match the Legion-tuned defaults (`flick_threshold:
2500.0`, `friction: 3.0`, `speed_scale: 0.85`, `curve: 1.0`). The startup log contains no
migration or backup line (no `.v1.bak`, no "migrating" text) — a fresh install boots
straight into a v2 document, never through the v1→v2 migration path.

**What a failure means:** a migration line in the log, or a `custom1` label reading
anything other than `Custom 1`, means `plugin/defaults/daemon/config.default.json`
regressed back toward the raw v1 fixture shape (RESEARCH.md Pitfall 2) — check
`build-payload.sh`'s handling of that file didn't change and the checked-in file itself
still matches the synthesized v2 shape.

## Check 6 — Device selection with an empty `device_filter`

With the daemon running and `device_filter` left at its default empty string (the fresh
install's config never sets it), read the daemon's startup log:

    ssh deck@192.168.50.76 'journalctl -u frickpad --no-pager | grep "using "'

**Expected:** the line reads `using <path> (<name>)` and `<name>` names the Legion Go 2's
physical touchpad (something containing "Touchpad"), not a touchscreen or digitizer
device.

**What a failure means:** the daemon binding to the wrong device (a touchscreen, or no
device at all) means `touchpad_preference`'s ranking in `src/frickpad/evdev.py` isn't
actually winning against the Legion Go 2's real device name set on real hardware, despite
passing the Mac-side unit tests against a fixture name — this is exactly the device-only
fact 04-04-SUMMARY.md's D4 coverage entry defers here.

## Check 7 — Blocked-touchpad detection and one-tap repair

Restore the stock (blocked) InputPlumber file from the backup the patch script keeps
beside itself, then restart InputPlumber to make the block active again:

    ssh deck@192.168.50.76 'sudo cp /usr/share/inputplumber/devices/50-legion_go_2.yaml.orig /usr/share/inputplumber/devices/50-legion_go_2.yaml'
    ssh deck@192.168.50.76 'sudo systemctl restart inputplumber'

Reopen the QAM panel.

**Expected:** the **Touchpad blocked by InputPlumber** banner appears at the top of the
panel (above the status line/Install button, or above the toggle in the full view) with a
**Fix touchpad** button and its hint text. Flicking the touchpad at this point produces no
glide (the daemon sees no events). Tap **Fix touchpad** once.

**Expected after the tap:** a result toast (`Touchpad unblocked`), the banner disappears
on the next panel refresh, and flicking the touchpad immediately produces inertia again —
all without SSH beyond the deliberate re-break above.

**What a failure means:** the banner not appearing after the deliberate re-break means
`_check_touchpad_blocked`'s `--check` call isn't correctly detecting the restored stock
file on real hardware — re-run `sudo python3 ~/homebrew/plugins/frickpad/defaults/daemon/patch-inputplumber.py --check` by hand and compare its printed verdict (`blocked`) against
what the panel shows. The banner persisting after a successful-looking Fix touchpad tap
means the write path's own regex isn't matching the real on-device file the same way it
matches the Mac-side fixtures.

## Check 8 — The live preset label (D-59)

Read the active preset's label both in the panel (the Preset dropdown's currently
selected option text) and directly in the config file:

    ssh deck@192.168.50.76 'cat ~/frickpad/config.json | python3 -c "import json,sys; d=json.load(sys.stdin); print(d[\"presets\"].get(\"custom1\",{}).get(\"label\"))"'

**Expected:** the label reads `Custom 1`. If this device previously carried tuning across
from an earlier phase's migration (i.e. this specific device still shows the pre-fix
`Migrated` label from before 04-04's daemon-side fix landed), correct it with **either**:

- the uninstall/reinstall cycle (check 9, then check 4) — this regenerates `config.json`
  from the fixed defaults and loses any custom tuning, or
- a targeted one-line edit that preserves existing tuning:

  ```bash
  ssh deck@192.168.50.76 'python3 -c "
  import json
  p = \"/home/deck/frickpad/config.json\"
  d = json.load(open(p))
  d[\"presets\"][\"custom1\"][\"label\"] = \"Custom 1\"
  json.dump(d, open(p, \"w\"), indent=2)
  "'
  ssh deck@192.168.50.76 'sudo systemctl kill -s HUP frickpad'
  ```

**What a failure means:** if the label still reads `Migrated` after either fix and a
reload, the daemon's `install_sighup_reload` path isn't picking up the on-disk edit — check
the journal for a `SIGHUP reload rejected` line naming the reason.

## Check 9 — Uninstall daemon is a full wipe

With the daemon installed (from check 4), open **Show advanced** and press
**Uninstall daemon**.

**Expected:** a result toast (`Daemon removed`). Confirm over SSH:

    ssh deck@192.168.50.76 'test -f /etc/systemd/system/frickpad.service && echo STILL-PRESENT || echo gone'
    ssh deck@192.168.50.76 'test -d ~/frickpad && echo STILL-PRESENT || echo gone'
    ssh deck@192.168.50.76 'systemctl is-active frickpad; systemctl is-enabled frickpad'
    ssh deck@192.168.50.76 'kreadconfig6 --file kcminputrc --group Libinput --group 26471 --group 26471 --group "frickpad virtual mouse" --key PointerAccelerationProfile'
    ssh deck@192.168.50.76 'grep -A2 "^  - id: touchpad" /usr/share/inputplumber/devices/50-legion_go_2.yaml || echo "no blocked touchpad entry"'

**Expected:** both the unit file and `~/frickpad` (including `config.json`) report
`gone`; the service is `inactive`/`disabled`. The `kcminputrc` entry still returns `1`
(untouched, D-51) and the InputPlumber file still shows no blocked entry (also untouched,
D-51) — the wipe removes only what D-50 says it removes, nothing more.

**What a failure means:** `~/frickpad` or the unit file surviving means
`uninstall_daemon`'s `shutil.rmtree(daemon_dir())` / `os.remove(unit_file_path())` calls
didn't fire or failed silently — check the returned `warnings` array. The `kcminputrc` or
InputPlumber state having changed would be a direct violation of D-51 and a serious
regression — flag it loudly.

## Check 10 — Removing the plugin is harmless (D-49)

Reinstall the daemon (repeat check 4), confirm it's running, then remove the **plugin
itself** through Decky's normal plugin-removal action (not Uninstall daemon — the actual
Decky "uninstall this plugin" entry).

**Expected:** after the plugin is gone from Decky's list, the daemon is still `active` and
`~/frickpad` (including `config.json`) is fully intact:

    ssh deck@192.168.50.76 'systemctl is-active frickpad'
    ssh deck@192.168.50.76 'ls ~/frickpad/config.json'

Flick the touchpad — inertia still works with the plugin gone entirely.

**What a failure means:** the daemon stopping or `~/frickpad` disappearing when the plugin
is removed is a direct violation of this project's central architectural promise
("инерция не должна умирать вместе с оверлеем") — `Plugin._uninstall` must remain the
documented no-op; check it hasn't grown a reference to `daemon_dir()`, `UNIT`, or
`_command_runner`.

## Check 11 — Version reporting

With a dev deploy in place (from the top-of-file `deploy-plugin.sh` run), read the
panel's status line (`Running · v<version>` / `Stopped · v<version>`) and compare against
`plugin/version.txt` on the Mac — they must match exactly (the `0.1.0+sha[-dirty...]`
dev scheme).

Then, separately, build a release archive with the clean-semver override and confirm it
reports a bare `X.Y.Z` with no `+sha` suffix:

    FRICKPAD_RELEASE_VERSION=9.9.9 node plugin/scripts/stamp-version.mjs
    cat plugin/version.txt

**Expected:** the dev-deploy panel version matches `plugin/version.txt`'s dev-scheme
string exactly; the release-override run produces exactly `9.9.9` with no `+` suffix
anywhere in `version.txt` or `src/version.ts`.

**What a failure means:** a dev-deploy mismatch is the same stale-bundle symptom
`deploy-plugin.sh`'s own DEPLOYED-vs-BUILT check exists to catch — re-run the deploy
staleness check at the top of this file. A release build carrying a `+sha` suffix despite
the override means `stamp-version.mjs`'s regex gate regressed — re-run
`./deploy-plugin.sh` afterward to restore the dev version before continuing this
checklist (the override above mutates `plugin/version.txt` on disk).

## Check 12 — KDE flat profile at next login

With the daemon installed and running (its virtual mouse device therefore existing), log
out of Desktop mode and back in.

**Expected:** System Settings → Mouse & Touchpad → Mouse → **frickpad virtual mouse** →
Pointer acceleration profile shows **Flat**.

**What a failure means:** a profile other than Flat after a real login (not just a
`qdbus6` live-reconfigure, which `install_daemon` deliberately does not attempt — D-46
notes the root-flagged backend has no session bus) means the `kcminputrc` write from check
4 didn't actually land in the group path KWin reads at login — re-check the exact group
path (`Libinput / 26471 / 26471 / frickpad virtual mouse`) against what `kreadconfig6`
reported in check 4.

## Check 13 — The whole promise, cold

Wipe both the plugin and the daemon completely:

    ssh deck@192.168.50.76 'rm -rf ~/homebrew/plugins/FrickPad ~/homebrew/plugins/frickpad ~/frickpad'
    ssh -t deck@192.168.50.76 'sudo systemctl restart plugin_loader'

Then, using **only the device** (no terminal on the device, no SSH, no Mac keyboard —
this is the check that stands in for a stranger who has never seen this repo), starting
from the GitHub Releases page:

1. Download `frickpad.zip` and `frickpad.zip.sha256`.
2. Verify the checksum (if the device offers a way to do this without a terminal, use it;
   otherwise note that this specific sub-step is not achievable purely on-device today and
   record it as a documentation gap, not a failure of the install flow itself).
3. Sideload through Decky's Install from ZIP/URL.
4. Press **Install daemon**.
5. Flick the touchpad.

**Expected:** the touchpad glides at the end of step 5, and no terminal or password was
used anywhere in steps 1 through 5.

**What a failure means:** any point requiring a terminal or password is a failure of this
phase's core promise and should be recorded precisely — which step, what was needed, and
whether `INSTALL.md` already warns about it or is silently wrong.

---

## What to record where

Record the pass/fail outcome of every check in the Results table below. Any failure
should be added to `.planning/STATE.md`'s Deferred Verification / Blockers table
alongside the still-open Phase 1–3 checklists, naming the specific check and the code
path implicated (per that check's own failure-diagnosis paragraph above) rather than a
bare "failed" — a future session picking this up needs the same narrowing this file
already did. If check 13's checksum sub-step (2) cannot be done purely on-device, record
that as a known documentation gap in `INSTALL.md` rather than as a defect in the install
mechanism itself, since the two are different kinds of finding.

## Results

| # | Check | Pass/Fail | Notes |
|---|-------|-----------|-------|
| 1 | Sideload the real artifact via Install from ZIP/URL | Pass | Decky accepted zip; entry reads FrickPad, cursor icon; all 3 paths on disk |
| 2 | Pre-install view | Pass | Install-only view clean, no tuning controls |
| 3 | Sentinel config survives install | N/A | Not executable as written: pre-creating ~/frickpad flips installed=true and hides the Install button (checklist sequencing defect). Never-clobber rule covered by unit tests + structurally unreachable via UI |
| 4 | One-press install, no password, every on-device effect | Pass | Zero password prompts; all effects landed; unit byte-identical to repo; flick works |
| 5 | Fresh-default physics, no migration line | Pass | Custom 1 label, tuned defaults (2500/3.0/0.85/1.0), no migration line |
| 6 | Device selection with an empty device_filter | Pass | Empty device_filter; heuristic bound 'Legion Controller Touchpad' (event14) |
| 7 | Blocked-touchpad detection and one-tap repair | Pass | Re-broken file detected (banner), dead flick confirmed, one tap repaired; .orig backup created |
| 8 | The live preset label (D-59) | Pass | Label Custom 1 after regenerate route (uninstall/reinstall cycle) |
| 9 | Uninstall daemon is a full wipe | Pass | Full wipe (unit+dir gone, service inactive); kcminputrc and InputPlumber untouched (D-51) |
| 10 | Removing the plugin is harmless (D-49) | Pass | Daemon active and config intact with plugin removed via Decky; re-sideload fine |
| 11 | Version reporting | Pass | Dev half matched; v1.0.0 tag-push build reports bare 1.0.0 on device (D-56) |
| 12 | KDE flat profile at next login | Pass | Pointer acceleration profile = Flat after Desktop login; glide works in Desktop |
| 13 | The whole promise, cold | Pass | Releases page -> download -> sideload -> Install -> flick; zero terminal, zero password. Checksum sub-step: documentation-gap note (no terminal-free path on device) |

*Executed 2026-07-31 against build 0.1.0+6bf3473; final after v1.0.0 release (2026-07-31): 12 pass, 1 N/A (checklist defect), 0 fail. CI fix f76dd0e (stamp before typecheck) was required to cut the release.*
