# Installing FrickPad on Legion Go 2

FrickPad gives the Legion Go 2's touchpad cursor inertia "like a MacBook trackpad": flick
your finger and the cursor keeps gliding with smooth deceleration; touch the pad again and
it stops instantly. It's a systemd daemon (pure Python, no dependencies) plus a Decky
Loader panel for tuning it from the Quick Access Menu — no SSH required. The daemon runs
on its own; closing the overlay never stops inertia, because the daemon is not part of
Decky's process at all — it's an independent systemd service that the plugin only talks to.

The original idea and physics come from [IOrot's `ggglide`](https://github.com/IOrot/ggglide),
an AutoHotkey project for Windows. FrickPad is an original Python/Linux port of that idea.

## Supported hardware

FrickPad is built and verified on the **Legion Go 2 running SteamOS**. That's the only
hardware it's tested against.

Other devices with a raw multitouch touchpad may work through the `device_filter` setting
(see [Other hardware](#other-hardware) below) — this is unsupported, but welcome. Don't read
this as a compatibility claim; it's an invitation to try, not a promise it will work.

## Requirements

- A Legion Go 2 with SteamOS and [Decky Loader](https://decky.xyz/) installed.
- Decky Loader's **Developer Mode** enabled — this is what exposes the "Install from
  ZIP/URL" entry in Decky's settings. (Decky Loader → gear icon → Developer → toggle
  Developer Mode on.)

Nothing else. No terminal, no SSH, no build tools, no sudo password.

## Install

1. Go to the [Releases page](https://github.com/xinkiex/Lego2-pad/releases) and download
   both `frickpad.zip` and `frickpad.zip.sha256` from the latest release.

2. Verify the checksum before installing it. The archive is about to run as a
   root-flagged Decky plugin, so confirming it's the file that was actually published is
   worth ten seconds. From the folder you downloaded both files into (works on macOS and
   Linux; the checksum file itself is generated from the repo root, so run this from the
   same folder both files landed in):

   ```bash
   shasum -a 256 -c frickpad.zip.sha256
   ```

   You should see `frickpad.zip: OK`. If it doesn't say `OK`, stop — do not install the
   archive, and re-download it.

3. On the Legion Go 2, open Decky Loader's settings, go to **Developer**, and use
   **Install from ZIP/URL**. Point it at the `frickpad.zip` file you downloaded (or its
   direct Releases URL).

4. Open the Quick Access Menu, find **FrickPad** in the plugin list, and press
   **Install daemon** once.

No password will be asked at any point — the plugin's backend already runs privileged
(Decky's `root` flag), so every step below happens without a sudo prompt.

## What Install daemon does to your machine

A one-button install of a privileged daemon shouldn't be a black box. Pressing
**Install daemon** does exactly five things:

1. Copies the daemon's files into `~/frickpad` on the device.
2. Writes a default config tuned for the Legion Go 2 (only if `~/frickpad/config.json`
   doesn't already exist — a re-press never overwrites your saved tuning).
3. Installs and enables `frickpad.service` (a systemd unit), so the daemon starts now and
   on every future boot.
4. Sets the KDE flat pointer-acceleration profile for the daemon's virtual mouse device.
5. Removes InputPlumber's block on the raw touchpad, so the daemon can actually see
   touchpad events.

The KDE profile (step 4) takes effect at your **next Desktop-mode login**, not
immediately — SteamOS's root-flagged backend has no session bus to trigger a live KWin
reconfigure. This matters: without the flat profile, libinput applies its own
acceleration curve on top of the daemon's own physics, and flicks stop feeling
repeatable. If your first flick after install feels inconsistent, log out and back into
Desktop mode once.

## Tuning

Once installed, the panel switches from the install-only view to the full control panel:

- **Inertia** toggle — starts/stops the daemon's systemd service.
- **Preset** dropdown and four physics sliders (Flick threshold, Friction, Speed, Curve)
  — tune how a flick feels for the currently selected custom preset.
- **Copy current values to…** — saves the sliders' current values into a preset slot.
- **Desktop** / **Game Mode** dropdowns — assign which preset applies automatically in
  each mode.
- **Show advanced** — Stop speed, Max speed, tap-to-click (Game Mode), and the
  **Uninstall daemon** button.

This is an install guide, not a manual — the panel's labels and descriptions are meant to
be self-explanatory once you're tuning live.

## After a SteamOS update

This is the recurring failure mode every Legion Go 2 owner will eventually hit: SteamOS
updates rewrite `/usr/share` and silently restore InputPlumber's block on the raw
touchpad. The daemon keeps running the whole time — nothing crashes, nothing looks
wrong in `systemctl status` — but the touchpad simply stops producing events the daemon
can see, so flicks do nothing.

The panel detects this on its own and shows a **Fix touchpad** banner at the top of both
panel views. Tap it once; it re-runs the same unblock step from install and the touchpad
works again immediately.

If your panel won't open for some reason, the manual fallback is the same script the
button runs, invoked over SSH against the staged copy the plugin already has on disk:

```bash
ssh deck@<device-ip> 'sudo python3 ~/homebrew/plugins/FrickPad/defaults/daemon/patch-inputplumber.py'
```

## Other hardware

`device_filter` is a `config.json` field holding a plain substring matched
case-sensitively against candidate input devices' names. When it's non-empty, the daemon
only considers devices whose name contains that substring — an absolute manual override.
The panel has no dedicated control for it (there's no device picker in this release), so
setting it means editing `~/frickpad/config.json` directly and toggling **Inertia** off
and back on in the panel (or restarting the service) to pick it up.

Set it when the daemon picked the wrong device, or found none at all. To find the right
name for your hardware, either:

- read the daemon's own log (`journalctl -u frickpad`) for its startup line, which reads
  `using <path> (<name>)` and names exactly the device it selected, or
- run the diagnostics module directly: `sudo PYTHONPATH=. python3 -m frickpad.diag` from
  inside `~/frickpad`, which lists every candidate input device it can see.

Leave `device_filter` empty (the default) to let the daemon's automatic preference pick —
it already prefers devices whose name looks like a touchpad and deprioritizes
touchscreens.

## Uninstall

There are two different actions here, deliberately:

- **Removing the plugin** through Decky (the normal "uninstall this plugin" action) is
  harmless to the daemon — the daemon keeps running and all your saved tuning stays
  exactly as it was. FrickPad's plugin backend intentionally does nothing on this hook;
  the daemon's uptime is never coupled to whether the plugin is installed.
- **Uninstall daemon**, the button in the panel's **Show advanced** section, is the
  intentional way out. It's a full wipe: it stops and disables the service, removes the
  unit file, and deletes `~/frickpad` including `config.json` — so a later reinstall
  starts completely fresh, from defaults.

Uninstall daemon deliberately leaves two things behind, on purpose:

- The KDE `kcminputrc` profile entry — inert without the daemon's virtual mouse device to
  key off of, so leaving it costs nothing.
- The InputPlumber unblock patch — harmless on its own, and SteamOS updates revert it
  anyway (see [After a SteamOS update](#after-a-steamos-update) above).

## Updating

Sideloaded Decky plugins do not auto-update, and FrickPad has no update-check feature. To
update: download the new `frickpad.zip` from the Releases page and install it through
Decky's "Install from ZIP/URL" the same way you did the first time — this replaces the
plugin. Afterward, press **Install daemon** again to refresh the daemon's files; an
existing `config.json` is never overwritten, so your saved tuning survives the update
untouched.

## Troubleshooting

- **The service says active but nothing moves.** Press **Fix touchpad** first — this is
  by far the most common failure on this hardware, and it's almost always the InputPlumber
  block being (re-)applied, not a daemon problem.
- **The panel says the backend is unreachable.** Check Decky's own plugin log for
  FrickPad under `~/homebrew/logs/` on the device (the exact filename matches the
  on-disk plugin folder name).
- **Inertia feels wrong or unrepeatable.** This is almost always the KDE flat
  pointer-acceleration profile — remember it only takes effect at your *next* Desktop
  login (see [What Install daemon does to your machine](#what-install-daemon-does-to-your-machine)).
- **The touchpad vibrates, or feels laggy, in Desktop mode.** This isn't FrickPad — Steam's
  own Desktop controller layout owns the touchpad's haptics in Desktop mode. Go to Steam
  → Settings → Controller → Desktop Layout → Edit, and remove the touchpad bindings (or
  use an empty template).
- **Where the daemon's own log lives.** `journalctl -u frickpad` on the device.
