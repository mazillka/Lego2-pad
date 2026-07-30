# Phase 2 on-device verification checklist

Everything in this phase that pytest on the Mac structurally cannot reach: a real
deploy through `plugin_loader`, a root-flagged backend actually invoking
`/usr/bin/systemctl` under decky-loader's own process environment, and real Quick
Access Menu interaction. Nine checks below; work through them in order on the real
device after deploying this phase's plugin code.

**Why these exist as a device checklist, not more pytest:** the root-flag subprocess
environment on Decky Loader v3.2.8-pre1 is sparsely documented and can fail in ways
that do not reproduce over plain SSH (RESEARCH.md Pitfall 2, loader issues #756/#392)
— a `systemctl` call that works from a shell proves nothing about the same call
invoked from the deployed root backend. Every verb in `plugin/main.py` is fully
covered by `tests/test_plugin_backend.py` on the Mac (180 tests); what's left is
proving those same verbs behave the same way once decky-loader is the one calling
them.

**Device:** `deck@192.168.50.76` (matches `deploy-plugin.sh`'s default `GLIDE_HOST`;
substitute your own IP if it has changed — check with `ip -4 addr show wlan0 | grep
inet` per `setup.md` §1 if unsure).

**Deploy first, every time before starting check 1:**

    GLIDE_HOST=deck@192.168.50.76 ./deploy-plugin.sh

**Follow the daemon's log throughout** (run in a second terminal for the whole
session):

    ssh -t deck@192.168.50.76 'journalctl -u frickpad -f'

A third terminal following `plugin_loader`'s log is useful for checks 1 and 8:

    ssh -t deck@192.168.50.76 'sudo journalctl -u plugin_loader -f'

---

## Check 1 — Deploy loop and staleness

Run the deploy command above.

**Expected:** a sudo prompt appears for the `plugin_loader` restart (via `ssh -t ...
sudo systemctl restart plugin_loader`), the script prints `Deployed to
deck@192.168.50.76:~/homebrew/plugins/frickpad/`, a `Built version:` line, a `Deployed
version:` line, and finally `DEPLOYED == BUILT (<version>)` with exit code 0. `frickpad`
appears in the QAM's plugin list.

Then change any file under `plugin/src/` (a one-character comment edit is enough),
re-run the deploy command, and expect the reported `Built version:`/`Deployed
version:` pair to report a *different* string than the previous run.

**What a failure means:** `Deployed version: NOT FOUND` means none of the four
candidate log commands (or the `FRICKPAD_LOG_CMD` override, if set) found a `version=`
token — the real `plugin_loader` log sink is still unconfirmed (RESEARCH.md Open
Question #1); note which candidate (if any) worked once you find it, so
`FRICKPAD_LOG_CMD` can be set going forward. A `STALE: BUILT=... DEPLOYED=...` verdict,
or a second deploy reporting the *same* version after a real `src/` edit, means
`plugin_loader` served a cached bundle or never actually reloaded — check the restart
command actually ran (it needs the sudo password) rather than silently failing.

## Check 2 — `get_state` reports the real main PID

Open the QAM panel and read the PID it shows (via `get_state`'s `service.pid` field,
surfaced by the smoke panel). Compare against:

    ssh deck@192.168.50.76 'systemctl show -p MainPID frickpad'

**Expected:** the two numbers match exactly.

**What a failure means:** a mismatch (or a `pid: 0` from the panel while SSH reports a
real PID) means `get_state`'s root-flagged `systemctl show` call is failing silently
under decky-loader's process environment — this is exactly Pitfall 2's failure mode,
invisible over SSH. Check the plugin_loader log for a stderr line from the `systemctl`
subprocess.

## Check 3 — `get_state` is not optimistic

    ssh deck@192.168.50.76 'sudo systemctl stop frickpad'

Then re-read state from the panel (close and reopen it, or use its refresh action) —
do not restart the service first.

**Expected:** the panel shows the service as inactive on the very next read, with no
cached "still active" value shown in between.

**What a failure means:** a panel still showing "active" after the real stop means
`get_state` is caching a previous result somewhere, violating BCK-02's "read fresh
every call" contract — check `Plugin.get_state` isn't storing `service` on `self`
anywhere. Restart the service afterward (`sudo systemctl start frickpad`) before
continuing to the next check.

## Check 4 — Toggling off kills inertia and toggling on restores it

Flick the touchpad to confirm inertia is currently working. From the QAM panel,
toggle the service off. Flick again.

**Expected:** after toggling off, a flick produces no glide at all (cursor stops the
instant you lift your finger, same as if the daemon weren't running). Toggle back on
from the panel, flick again: inertia is back.

**What a failure means:** inertia persisting after toggling off means `toggle_service`
issued `stop` but the process didn't actually exit (check `MainPID` via Check 2's SSH
command — if unchanged, the stop never took), or the touchpad grab survived the stop
somehow. Inertia not returning after toggling on means `start`/`enable` failed
silently — check the panel's own error surface and the plugin_loader log.

## Check 5 — The toggle survives a reboot

With the service left **off** from Check 4, reboot the device (from the Steam power
menu, or `ssh deck@192.168.50.76 'sudo reboot'`). After it comes back up:

    ssh deck@192.168.50.76 'systemctl is-enabled frickpad; systemctl is-active frickpad'

**Expected:** both report the off state (`disabled` / `inactive`) — the daemon did not
come back on its own. Then toggle it back **on** from the QAM panel and reboot again;
expect both to report `enabled` / `active` this time.

**What a failure means:** the service coming back active after being left off means
`toggle_service(False)` issued `stop` without `disable` (or the pair executed out of
order) — re-check `plugin/main.py`'s `toggle_service` issues `stop` then `disable` (or
`start` then `enable`) as an ordered pair, never just one.

## Check 6 — A save applies to the next flick roughly a second later, with no restart

From the QAM panel, save a config with a visibly different `friction` value for the
active preset (e.g. double it). Flick the touchpad within a couple of seconds of
saving.

**Expected:** the journal (second terminal) shows a `config reloaded via SIGHUP` line
within about a second of the save, and the very next flick's glide length visibly
matches the new friction — no service restart, no PID change.

**What a failure means:** no `SIGHUP` line in the journal means `save_config`'s
`systemctl kill -s HUP` call didn't reach the process — check Check 2's PID command
still returns the same PID as before the save (if it changed, the daemon restarted
instead of reloading, which is Check 7's failure mode bleeding into this one). No
change in flick behavior despite a reload line means the daemon rejected the reload —
check the daemon's journal for a `SIGHUP reload rejected, keeping current config`
line naming the bad field.

## Check 7 — A save does not restart the service

Read `MainPID` before and after the save from Check 6:

    ssh deck@192.168.50.76 'systemctl show -p MainPID frickpad'
    # ... perform the save from the QAM panel ...
    ssh deck@192.168.50.76 'systemctl show -p MainPID frickpad'

**Expected:** the two `MainPID=<n>` lines report the exact same PID — identical PID is
the pass condition, exactly as in Phase 1's check 1.

**What a failure means:** a changed PID means `save_config`'s reload path somehow
triggered a restart instead of a `SIGHUP`-driven in-place reload — the daemon dropped
whatever glide was in flight and briefly released/re-acquired the touchpad grab. Check
`plugin/main.py`'s `save_config` issues `systemctl kill -s HUP`, never `systemctl
restart`.

## Check 8 — Hammering does not freeze anything

From the QAM panel, toggle the service rapidly perhaps fifteen times in a row (as
fast as you can tap), then immediately fire off several saves in a row (edit a value
slightly and hit save repeatedly). While this is happening and immediately after,
confirm the Quick Access Menu itself still responds (opens/closes normally) and that
at least one other installed Decky plugin's panel still opens and its own controls
still respond.

**Expected:** the QAM and every other installed plugin remain fully responsive
throughout and afterward. `get_state` read afterward reports a coherent, non-corrupt
`service`/`config` (no stuck "loading" spinner, no thrown error toast from a raised
exception).

**What a failure means:** a freeze affecting *other* plugins, not just frickpad, points
at the shared decky-loader event loop being blocked — this is the actual mechanism
BCK-05 exists to prevent (T-02-04-02), and `tests/test_plugin_backend.py`'s
twenty-interleaved-calls and never-returning-runner tests are what proved this on the
Mac; a failure here despite those tests passing would mean the device's real
`systemctl` behaves in some way the fakes didn't model (e.g., genuinely hanging past
`SUBPROCESS_TIMEOUT` in a way `asyncio.wait_for` doesn't catch) and is a Rule 1 bug
against `plugin/main.py`, not against the tests.

## Check 9 — A refused save surfaces as a toast

From the QAM panel, attempt to save a document whose `presets.default` has been
altered (e.g. change the default preset's `friction` in the panel's held state before
saving, if the smoke panel exposes that, or send a document with a modified `default`
preset).

**Expected:** a visible toast appears carrying the refusal text (something like "the
'default' preset cannot be modified") rather than the save appearing to succeed
silently. `config.json` on the device is unchanged (re-check with `ssh
deck@192.168.50.76 'cat /home/deck/frickpad/config.json'` if in doubt).

**What a failure means:** the save appearing to succeed (or failing with no visible
toast) means either `default_preset_violation` isn't being triggered from the panel's
actual save path, or the frontend isn't wired to `toaster.toast(...)` on a `{ok:
false}` result — this is D-18/FRT-03's precondition and matters ahead of Phase 3's UI
work, which assumes the backend refusal already surfaces visibly.

---

## Note on `/usr/share` patches

If any check above requires re-applying the InputPlumber patch
(`device/patch-inputplumber.py`), remember that changes under `/usr/share` do not
survive a SteamOS update — the patch script is idempotent and documented in
`setup.md` §8 specifically so it can be re-run after an update, not just once.

## Results

| # | Check | Pass/Fail | Notes |
|---|-------|-----------|-------|
| 1 | Deploy loop and staleness (rebuild reports a new version) | | |
| 2 | `get_state` reports the real main PID | | |
| 3 | `get_state` is not optimistic (a hand-stopped service shows inactive) | | |
| 4 | Toggling off kills inertia, toggling on restores it | | |
| 5 | The toggle survives a reboot | | |
| 6 | A save applies to the next flick roughly a second later, no restart | | |
| 7 | A save does not restart the service (PID unchanged) | | |
| 8 | Hammering the verbs does not freeze the QAM or other plugins | | |
| 9 | A refused save (tampered `default` preset) surfaces as a toast | | |
