# Device migration: ggglide → FrickPad (one-time cutover)

This runbook covers the one-time device-side cutover for `deck@192.168.50.76`
from the old project name (`ggglide`) to the new one (`frickpad`/FrickPad).
It is written to be run by hand at the next deploy — nothing in the rename
task that produced this runbook executed anything over SSH. Follow the five
steps below **in order**. The order is a requirement, not a suggestion: the
rationale for each ordering decision is stated inline, not left implicit.

Prerequisite: this repo's rename has already landed (Task 1/2/3 of the
`260730-sgf` quick task) — `src/frickpad/`, `device/frickpad.service`,
`plugin/plugin.json` with `"name": "frickpad"`, and both deploy scripts
targeting the new names all exist locally before you start.

## Step 1 — Stop and remove the OLD unit first

```bash
ssh -t deck@192.168.50.76 'sudo systemctl stop ggglide'
ssh -t deck@192.168.50.76 'sudo systemctl disable ggglide'
ssh -t deck@192.168.50.76 'sudo rm -f /etc/systemd/system/ggglide.service'
ssh -t deck@192.168.50.76 'sudo systemctl daemon-reload'
```

**Why this must run before anything enables the new unit (Step 4):** both
the old and new daemon grab the same touchpad evdev node and both create a
uinput virtual mouse. Two daemons running at once do not produce a clean
error — the symptom is doubled or fighting cursor motion, which is much
harder to diagnose after the fact than a simple "service already stopped"
message now. Stopping and fully removing the old unit (not just `stop`,
also `disable` + delete the unit file + `daemon-reload`) guarantees nothing
can restart it later, e.g. on next boot.

## Step 2 — Move the daemon directory (preserve config.json)

```bash
ssh -t deck@192.168.50.76 'mv ~/ggglide ~/frickpad'
```

**Why `mv`, not a fresh `deploy.sh` run:** the hand-tuned `config.json` lives
inside `~/ggglide/` on the device, and `deploy.sh` runs without `--delete`
(see its own comment: "files renamed/removed on the mac will linger on the
device"). A fresh deploy targeting the new `~/frickpad/` destination would
leave `~/ggglide/config.json` orphaned on disk and start the daemon on
`config.example.json` defaults instead of the tuned values recorded in
`setup.md` section 8 ("Итоги живой настройки Legion Go 2"). A directory
`mv` preserves the file (and its physics tuning) exactly, in place, with
zero data loss risk.

Note: the config document itself needs no edit as part of this move — no
key inside `config.json` encodes the project name (verified against
`config.example.json` during the rename task). Only the directory it lives
in is renamed.

## Step 3 — Remove the OLD plugin and its logs

```bash
ssh -t deck@192.168.50.76 'rm -rf ~/homebrew/plugins/ggglide ~/homebrew/logs/ggglide'
```

**Why this runs before the new plugin is deployed (Step 4):** the old
plugin directory still holds a root-flagged backend (`plugin/main.py`)
whose `UNIT` constant points at `ggglide.service` — a unit that no longer
exists after Step 1. Left in place, Decky would register and display
*two* plugins side by side (the orphaned `ggglide` entry and the new
`frickpad` entry), and the stale backend's `toggle_service` calls would
fail against a unit systemd can no longer find. Removing the old plugin
and log directories here, before the new plugin lands, avoids that
dual-registration state entirely rather than requiring cleanup after.

## Step 4 — Redeploy under the new names

```bash
# 4a. Daemon sources
GLIDE_HOST=deck@192.168.50.76 ./deploy.sh

# 4b. Install and enable the new systemd unit
ssh -t deck@192.168.50.76 'sudo cp ~/frickpad/device/frickpad.service /etc/systemd/system/ && sudo systemctl enable --now frickpad'

# 4c. Decky plugin
GLIDE_HOST=deck@192.168.50.76 ./deploy-plugin.sh
```

Verify with `systemctl status frickpad` that the new unit is active before
continuing to Step 5. If `deploy-plugin.sh` reports `Deployed version: NOT
FOUND`, see its own troubleshooting output (`FRICKPAD_LOG_CMD` override) —
that failure mode is unrelated to this migration and is already handled by
the script itself.

## Step 5 — Re-apply the KDE Flat pointer-acceleration profile

**Why this step exists at all:** the uinput virtual-mouse device name
changed from `ggglide virtual mouse` to `frickpad virtual mouse` as part of
this rename (`src/frickpad/uinput.py`'s `VirtualMouse.__init__` default).
KDE's existing `kcminputrc` entry is keyed on the *old* device name string,
so once the new daemon creates a virtual mouse under the new name, the
existing Flat-acceleration setting silently no longer matches anything —
libinput falls back to its own adaptive acceleration curve, and the flick
physics stop feeling repeatable even though the daemon itself is working
correctly. This is a startlingly silent failure mode: everything appears to
work, the cursor still moves, but the tuning that made flicks feel
predictable is gone.

```bash
ssh -t deck@192.168.50.76 'kwriteconfig6 --file kcminputrc --group Libinput --group 26471 --group 26471 --group "frickpad virtual mouse" --key PointerAccelerationProfile 1'
ssh -t deck@192.168.50.76 'qdbus6 org.kde.KWin /KWin org.kde.KWin.reconfigure'
```

(`26471` = `0x6767`, the vendor/product id pair of the virtual mouse —
unchanged by the rename, only the device name string changed.)

After this step, re-run the manual checklist in `setup.md` section 6 to
confirm the flick-and-glide feel matches the pre-migration tuning.

---

## Summary of ordering rationale

| Step | Action | Must happen before |
|------|--------|---------------------|
| 1 | Stop/disable/remove old unit | Step 4 enables the new unit — prevents two daemons grabbing the same touchpad node simultaneously |
| 2 | `mv` old daemon dir to new name | Step 4's deploy — preserves `config.json` tuning instead of letting `deploy.sh`'s no-`--delete` behavior orphan it |
| 3 | Remove old plugin + log dirs | Step 4's plugin deploy — prevents Decky showing two registered plugins, one pointing at a unit that no longer exists |
| 4 | Redeploy daemon, unit, plugin under new names | Step 5 — the new uinput device name only exists once the new daemon is actually running |
| 5 | Re-apply KDE Flat pointer profile under the new device name | — (final step; confirms the full cutover with the manual checklist) |
