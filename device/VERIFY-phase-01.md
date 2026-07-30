# Phase 1 on-device verification checklist

Everything in this phase that pytest on the mac cannot reach: real SIGHUP
delivery to the real systemd unit, a real touchpad grab, and real gamescope
mode transitions. Six checks below; work through them in order on the real
device after deploying this phase's code.

**Device:** `deck@192.168.50.76` (matches `deploy.sh`'s `GLIDE_HOST`; substitute
your own IP if it has changed — check with `ip -4 addr show wlan0 | grep inet`
per `setup.md` §1 if unsure).

**Deploy first:**

    GLIDE_HOST=deck@192.168.50.76 ./deploy.sh

**Follow the daemon's log throughout** (run in a second terminal for the
whole session):

    ssh -t deck@192.168.50.76 'journalctl -u frickpad -f'

Restart the service once after deploying so it picks up this phase's code
before starting check 1:

    ssh deck@192.168.50.76 'sudo systemctl restart frickpad'

---

## Check 1 — Reload does not restart the service

Read the daemon's main PID, deliver `SIGHUP`, read it again:

    ssh deck@192.168.50.76 'systemctl show -p MainPID frickpad'
    ssh deck@192.168.50.76 'sudo systemctl kill -s HUP frickpad'
    ssh deck@192.168.50.76 'systemctl show -p MainPID frickpad'

**Expected:** the two `MainPID=<n>` lines report the exact same PID.

**What a failure means:** if the PID changed, `SIGHUP` was never registered as
a handler — Python's default disposition terminated the process, and
`Restart=on-failure` / `RestartSec=2` silently brought it back up. This looks
like a working reload at a glance (the config *does* change, briefly) while
actually dropping the in-flight glide, releasing and re-acquiring the
touchpad, and losing about two seconds of input around the restart gap. The
journal will show a service-start line timestamped right after the `HUP`.

## Check 2 — A new value applies to the next flick with no restart

Edit `friction` in `custom1` in `/home/deck/frickpad/config.json` to a value
clearly different from its current one (e.g. double it), deliver the signal,
and flick the touchpad:

    ssh deck@192.168.50.76 'sudo systemctl kill -s HUP frickpad'

**Expected:** the journal shows a `config reloaded via SIGHUP` line, and the
next flick's glide length visibly changes to match the new friction (higher
friction = shorter glide) — no service restart, no PID change (re-check with
Check 1's command if in doubt).

**What a failure means:** if the glide length doesn't change, the reload was
rejected — check the journal for a `SIGHUP reload rejected, keeping current
config` line naming the bad field/value, fix the edit, and retry. A rejected
reload always keeps the previous values in effect; it never partially applies.

## Check 3 — A glide in flight is not disturbed

Flick hard enough to produce a long glide, and while the cursor is still
visibly moving, deliver the signal from the second terminal:

    ssh deck@192.168.50.76 'sudo systemctl kill -s HUP frickpad'

**Expected:** the cursor continues exactly as it was moving and coasts
smoothly to a stop — no snap, no stutter, no jump.

**What a failure means:** any visible glitch at the moment the signal lands
means the tracker or the glide state got torn by the config swap — a
regression in the idle-gated rebuild or the glider's step-snapshot-under-lock
design. This is exactly what `_rebuild_tracker`'s `is_touching` gate and
`Glider.start_glide`'s lock exist to prevent.

## Check 4 — The curve dial changes decay shape without changing distance

Set `curve` to `1.0` in the active preset, reload, flick with a consistent
amount of force, and note roughly where the cursor lands. Then set `curve` to
`0.0`, reload again, and flick with comparable force:

    ssh deck@192.168.50.76 'sudo systemctl kill -s HUP frickpad'

**Expected:** the landing point is roughly the same at both settings, but the
motion feels different — `curve=1.0` loses speed quickly then trails off
slowly (front-loaded); `curve=0.0` decelerates at a steady, constant rate.

**What a failure means:** this is the one subjective check the automated
distance-preservation tests in `tests/test_physics.py` cannot settle — record
your honest impression in the notes column below, including how intermediate
values (e.g. `0.5`) feel, even if you'd call the result "pass". A hard failure
here is only a landing point that's obviously different between the two
settings (not a feel judgment).

## Check 5 — Mode switching applies the assigned preset by itself

Confirm `grab_in_gamescope` is `false` in `/home/deck/frickpad/config.json`
(the documented default for this device — auto-switching must work without
touching this setting). Set `mode_presets.desktop` and `mode_presets.gamescope`
to two different preset ids whose `flick_threshold` or `friction` values are
visibly different, reload, then switch into Game Mode and back to the
desktop.

    ssh deck@192.168.50.76 'sudo systemctl kill -s HUP frickpad'

**Expected:** within a few seconds of each transition (the `ModeWatcher`
polls every 2.0s, so a delay of up to ~2s is expected, not a failure), the
feel changes on its own — with nothing done from Decky, since this phase has
no plugin. The journal shows a `mode -> gamescope, applying preset ...` (or
`desktop`) line at each transition.

**What a failure means:** no feel change, or no journal line, on a
transition means auto-switching didn't fire — check `grab_in_gamescope` is
really `false` and that both `mode_presets` entries are non-null; a `null`
assignment is the documented opt-out, not a bug.

## Check 6 — The migration preserved the tuning

On the very first start after this phase's code lands (a fresh
`/home/deck/frickpad/config.json` still in the old flat shape), check:

    ssh deck@192.168.50.76 'cat /home/deck/frickpad/config.json'
    ssh deck@192.168.50.76 'ls -la /home/deck/frickpad/config.json.v1.bak'

**Expected:** `config.json` reports `"version": 2`, `custom1` carries the
device's prior tuning (the values previously in
`device/config.legion-go-2.json`: `flick_threshold` 2500, `friction` 3.0,
`speed_scale` 0.85), and `config.json.v1.bak` exists beside it holding the
old flat document. The touchpad should feel identical to how it felt before
the upgrade.

**What a failure means:** a `custom1` still at default values (1000/3.0/0.15)
means migration ran against an already-v2 or empty file instead of the real
prior config — check you deployed before restarting the service, not after a
config.json was already regenerated some other way. A missing `.v1.bak` means
the backup-first write never happened; do not delete the (possibly wrong)
`config.json` until this is understood.

---

## Note on `/usr/share` patches

If any check above requires re-applying the InputPlumber patch
(`device/patch-inputplumber.py`), remember that changes under `/usr/share`
do not survive a SteamOS update — the patch script is idempotent and
documented in `setup.md` §8 specifically so it can be re-run after an
update, not just once.

## Results

| # | Check | Pass/Fail | Notes |
|---|-------|-----------|-------|
| 1 | Reload does not restart the service (PID unchanged) | | |
| 2 | A new value applies to the next flick, no restart | | |
| 3 | A glide in flight is not disturbed by a reload | | |
| 4 | `curve` changes decay shape, distance stays roughly constant | | |
| 5 | Mode switching applies the assigned preset with `grab_in_gamescope` false | | |
| 6 | Migration preserved the device's tuning, `.v1.bak` present | | |
