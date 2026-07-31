# FrickPad

Touchpad cursor inertia for the Lenovo Legion Go 2, on SteamOS. (May work on other devices with trackpads, but not tested)

Flick your finger across the touchpad and the cursor keeps gliding, smoothly slowing down
on its own. Touch the pad again and it stops instantly. It works the same way in Desktop
mode and in Game Mode.

## Why not just use the stock touchpad?

The Legion Go 2's stock touchpad behavior is rough on a pad this small:

- The cursor stops dead the instant your finger lifts — no momentum at all, so crossing
  the screen means repeated short swipes.
- InputPlumber actively blocks the raw touchpad device, so nothing downstream even sees
  its events by default.
- There's nothing to tune — no way to make flicks feel faster, slower, or more repeatable.

FrickPad fixes all three:

- Real inertia physics — a flick keeps the cursor moving with smooth decay, not a hard stop.
- A flat pointer-acceleration profile, so the same flick feels the same every time.
- Synthesized tap-to-click in Game Mode, since the touchpad itself has no click hardware.
- Live tuning from the Quick Access Menu — no SSH, no terminal, ever.

## What's in v1.0

- A systemd daemon: pure stdlib Python (no pip dependencies), hot config reload over
  `SIGHUP`, preset slots with automatic per-mode switching between Desktop and Game Mode.
  It runs as its own independent service, not part of Decky's process, so closing the
  overlay never stops your inertia.
- A Decky plugin panel: the **Inertia** toggle; live, debounced **Flick threshold**,
  **Friction**, **Speed**, and **Curve** sliders; preset slots with
  **Copy current values to…**; the **Desktop** and **Game Mode** assignment dropdowns; and
  an advanced block with **Stop speed**, **Max speed**, and
  **Tap to click (Game Mode)**.
- One-press **Install daemon** and **Uninstall daemon** from the panel — no terminal.
- An InputPlumber unblock step with automatic re-block detection and a one-tap
  **Fix touchpad** repair after SteamOS updates.
- A release ZIP published through GitHub Releases.

## Install

Requirements: a Legion Go 2 on SteamOS with **Decky Loader** installed, and Decky's
**Developer Mode** enabled.

1. Download `frickpad.zip` from
   [the latest release](https://github.com/xinkiex/Lego2-pad/releases/latest).
2. Verify the published `frickpad.zip.sha256` checksum before installing — the archive
   runs as a root-flagged plugin, so this is worth ten seconds. See INSTALL.md for the
   exact command.
3. On the device, open Decky Loader's settings and use **Install from ZIP/URL**, pointing
   it at the downloaded file (or the direct **Releases** URL).
4. Open the Quick Access Menu, find FrickPad, and press **Install daemon** once.
5. Recommended: in Steam → Settings → Controller → Desktop Layout → Edit, set the
   trackpad binding to None. Steam reads the controller through its own channel, so a
   trackpad-as-mouse binding fights the glide — tap buzzing and doubled cursor movement.
   Do the same in any Game Mode layout that maps the trackpad to Mouse.

No password is ever requested. See [INSTALL.md](./INSTALL.md) for the full walkthrough,
including exactly what **Install daemon** changes on the machine — and note that the KDE
flat pointer profile only takes effect at your next Desktop-mode login.

## Tuning

| Control | Meaning |
|---|---|
| **Preset** | Which preset's physics the sliders below are tuning |
| **Flick threshold** | Minimum swipe speed that counts as a flick |
| **Friction** | How fast the glide slows down — higher stops sooner |
| **Speed** | How far a flick throws the cursor |
| **Curve** | 0 = steady slowdown, 1 = front-loaded slowdown |
| **Copy current values to…** | Saves the sliders' current values into a preset slot |
| **Desktop** | Which preset auto-applies in Desktop mode |
| **Game Mode** | Which preset auto-applies in Game Mode |

Behind **Show advanced**:

| Control | Meaning |
|---|---|
| **Stop speed** | Glide is considered finished below this speed |
| **Max speed** | Caps how fast a flick can throw the cursor |
| **Tap to click (Game Mode)** | Synthesizes a left click on tap while in Game Mode — desktop tap-to-click is handled by KDE |

## After a SteamOS update

SteamOS updates rewrite `/usr/share` and silently restore InputPlumber's block on the raw
touchpad. The daemon keeps running, but sees no touchpad events, so flicks do nothing.

The panel detects this and shows a **Touchpad blocked by InputPlumber** banner with a
**Fix touchpad** button. One tap re-runs the unblock and it works again. See
[INSTALL.md](./INSTALL.md) for the SSH fallback if the panel won't open.

## Updating

Sideloaded Decky plugins don't auto-update, and FrickPad has no update check. Download the
new ZIP from the same [Releases](https://github.com/xinkiex/Lego2-pad/releases/latest)
link, install it through **Install from ZIP/URL** exactly like the first time, then press
**Install daemon** again to refresh the daemon's files. An existing `config.json` is never
overwritten, so your saved tuning survives.

## Uninstall

Two different actions, deliberately:

- **Uninstall daemon**, in the panel's **Show advanced** block, is the full wipe: it stops
  and disables the service, removes the unit, and deletes `~/frickpad` including
  `config.json` — a later reinstall starts from defaults.
- Removing the plugin through Decky is harmless to the daemon — it keeps running with all
  tuning intact, because the plugin backend deliberately does nothing on that hook.

## Other hardware

FrickPad is built and verified only on the Legion Go 2 running SteamOS. Other devices with
a raw multitouch touchpad may work through the `device_filter` field in `config.json` — a
plain case-sensitive substring matched against input-device names, edited by hand (there's
no panel control for it). This is unsupported, but welcome — an invitation to try, not a
compatibility claim. See [INSTALL.md](./INSTALL.md) for details.

## Credit

The idea and the original physics come from
[IOrot's ggglide](https://github.com/IOrot/ggglide), an AutoHotkey project for Windows.
FrickPad is a from-scratch Python/Linux port of that idea — zero original code carried
over.
