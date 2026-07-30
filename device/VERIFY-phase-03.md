# Phase 3 on-device verification checklist

Everything in this phase that the Mac toolchain structurally cannot reach: the real
feel of a flick after a slider nudge, `@decky/ui`'s actual gamepad/D-pad traversal of a
wide-range slider, whether an unmount-time flush genuinely reaches the daemon before
the QAM's transport tears down, and a real `ModeWatcher` transition picking up an
assignment with the overlay closed. Fourteen checks below; work through them in order
on the real device after deploying this phase's plugin code.

**Why these exist as a device checklist, not more pytest:** `tsc`/`node --test` prove
the debounce coalesces to one scheduled call and the documents are well-formed; they
cannot prove a flick feels different, that Steam's on-screen keyboard opens for
`editableValue`, or that closing the overlay mid-drag still lets an in-flight
`save_config` promise reach the daemon rather than being torn down with the QAM's own
transport (RESEARCH.md Open Question 1). Every ROADMAP Phase 3 success criterion below
is phrased from the owner's seat — "feels the change on the next flick", "switching
modes then picks up the assigned preset" — and a green Mac toolchain proves the
mechanism, not the experience. Phases 1 and 2 both ended with a checklist for exactly
this reason and both are still open in STATE.md's Deferred Verification table; this is
the third.

**Device:** `deck@192.168.50.76` (matches `deploy-plugin.sh`'s default `GLIDE_HOST`;
substitute your own IP if it has changed — check with `ip -4 addr show wlan0 | grep
inet` per `setup.md` §1 if unsure).

**Deploy first, every time before starting check 1:**

    GLIDE_HOST=deck@192.168.50.76 ./deploy-plugin.sh

**Follow the daemon's log throughout** (run in a second terminal for the whole
session):

    ssh -t deck@192.168.50.76 'journalctl -u frickpad -f'

A reload line in this log is the primary instrument for most checks below — it is the
only place "one settle produced one write" (rather than a storm, or two racing writes)
is observable end to end. A third terminal following `plugin_loader`'s log is useful
if any deploy step misbehaves:

    ssh -t deck@192.168.50.76 'sudo journalctl -u plugin_loader -f'

---

## Check 1 — Status row and toggle report the real state, including a reboot

Open the QAM panel and read the `Inertia` toggle and the status row. Compare against:

    ssh deck@192.168.50.76 'systemctl is-active frickpad; systemctl is-enabled frickpad'

Then stop the service by hand, outside the QAM:

    ssh deck@192.168.50.76 'sudo systemctl stop frickpad'

Close and reopen the QAM panel (or use its refresh path) without touching the toggle.

**Expected:** the panel's toggle and status row (`Running · v{version}` /
`Stopped · v{version}`) match the SSH output exactly at every step, including
immediately after the hand-stop — no cached "still active" value shown on the next
open. Toggle the service back on from the panel, reboot the device, and confirm the
toggle's on/off state after reboot matches whatever it was left at before the reboot
(on survives, off survives — same pattern as Phase 2 Check 5).

**What a failure means:** a panel still showing "active"/`Running` after the real
hand-stop means `get_state` is reporting a cached value rather than reading fresh
every call — check `Plugin.get_state` isn't storing `service` on `self` anywhere
(same class of bug as Phase 2 Check 3, now observed through the finished panel rather
than the smoke panel). A toggle state that does not survive the reboot means
`toggle_service` issued only one of the `stop`/`disable` (or `start`/`enable`) pair.

## Check 2 — Toggle idempotency and rapid-toggle concurrency (FRT-01)

With the service **on**, tap the `Inertia` toggle to the "on" position again (i.e.
toggle it toward the state it is already in — some remotes expose this as tapping the
same switch twice quickly, or the panel may not even let you re-select the same
value; if the UI genuinely cannot re-select the same state, note that and move on).
Then, with the service in a known state, tap the toggle off-on-off-on as fast as you
can (aim for at least four taps within two seconds), then stop tapping and wait a
couple of seconds.

**Expected:** a toggle-to-the-same-state is harmless — no error toast, no crash, no
change in the daemon log. After the rapid-tap burst settles, `systemctl is-active
frickpad` and the panel's own status row agree on the same final state (whichever the
last tap requested) — the two rapid toggles do not leave the daemon and the panel
disagreeing, and the panel does not show a stale intermediate result from an
out-of-order response.

**What a failure means:** a crash or error toast on a same-state toggle points at
`toggle_service` not handling a repeated `start`/`start` (or `stop`/`stop`) pair
gracefully. A panel and daemon that disagree after the rapid-tap burst means either
`toggle_service`'s calls raced on the backend's `asyncio.Lock` in an order the panel
didn't account for, or `refresh()`'s sequence guard let a stale `get_state` response
repaint over a newer one — check the panel was rebuilt from this phase's code (not a
stale bundle) via the deploy staleness check below.

## Check 3 — Single settle, single write (FRT-02, criterion 2)

Drag one slider (Friction is fine), let go, and watch the daemon log for exactly one
reload line about 300ms later. Then, inside one continuous window under 300ms, drag
all four main sliders (Flick threshold, Friction, Speed, Curve) one after another —
nudge each briefly and move to the next before releasing your finger from the pad —
and confirm still exactly one reload line, not four.

**Expected:** the journal shows exactly one `config reloaded via SIGHUP` (or
equivalent reload) line per settle window, and the values that landed reflect the
*last* thing you touched inside that window — an edit made to an earlier slider while
the timer from a later slider is still pending is not lost, it is carried forward into
the one write that eventually fires (this also settles the FRT-02 concurrency edge:
an edit during an in-flight save is not dropped).

**What a failure means:** more than one reload line for a single continuous drag
means the debounce timer is being reset per-slider instead of shared across the whole
document — check `createDocDebouncer` is instantiated once (`grep -c
'createDocDebouncer(' plugin/src/index.tsx` should already show `1` on the Mac; a
device-observed storm despite that count means the reload path itself, not the
debounce, is misbehaving).

## Check 4 — Boundary and precision (FRT-02, criterion 2)

Drag Friction to its minimum (`0.5`) and confirm it holds there — the slider should
not let you push it lower or wrap around. Repeat at its maximum (`10.0`). Do the same
for Flick threshold (100–5000), Speed (0.01–2.0, via the `editableValue` on-screen
keyboard entry as well as the D-pad), Curve (0.0–1.0), and — with `Show advanced`
open — Stop speed (1–200) and Max speed (500–20000). After each boundary drag, read
back the saved value:

    ssh deck@192.168.50.76 'cat /home/deck/frickpad/config.json'

**Expected:** both endpoints of every field's range are reachable and accepted by the
daemon (no `SIGHUP reload rejected` line in the journal), and the number stored in
`config.json` for the field you moved is bit-for-bit the same number the slider
displayed at the moment you let go — no silent rounding or truncation between the
panel and the saved document.

**What a failure means:** a value that clamps short of an endpoint means the
`SliderField`'s `min`/`max` props have drifted from `BOUNDS` (check the cross-language
sync test still passes on the Mac — this would be a device-only symptom of a Mac-side
regression, not a new device bug). A saved number that differs from the displayed
number means `quantizeToStep` and the daemon's own float handling disagree at the
edge — flag the exact field and values seen.

## Check 5 — Re-settling the same values still writes once (FRT-02 idempotency)

With no pending edit (wait a few seconds after the last save so the debounce has
fully flushed), nudge a slider by one step and immediately nudge it back to its exact
previous value, then let go and wait for the settle.

**Expected:** exactly one reload line appears in the journal, and `config.json`'s
value for that field is unchanged from before the nudge — reproducing the last-saved
document still produces one write, not zero and not an error.

**What a failure means:** no reload line at all would mean the panel deduplicated the
call client-side in a way that could also suppress a genuinely-changed value if the
timing lined up wrong — flag for review even though the on-disk result is correct in
this specific case.

## Check 6 — The flick actually changes on the next flick (FRT-02, criterion 2)

Move Friction or Speed to a value clearly different from its current one, let the
settle complete (watch for the reload line), then flick the touchpad immediately —
no restart, no re-deploy, nothing else in between.

**Expected:** the very next flick feels different in the direction you'd expect
(higher friction = shorter glide, higher speed = the cursor travels further for the
same swipe) — see Phase 1's Check 4 for the curve-feel baseline this builds on; this
check is specifically "does a *panel-driven* save reach the same live physics path
Phase 1 already proved reacts to a hand-edited `config.json` + SIGHUP."

**What a failure means:** no felt change despite a reload line in the log means the
daemon accepted the write but something in the panel→backend→daemon chain lost the
specific field (check `config.json` directly to see whether the new value actually
landed, narrowing the fault to the daemon's reload application vs. the save path
itself).

## Check 7 — QAM close mid-drag (RESEARCH Open Question 1; FRT-02 concurrency)

Nudge a slider (any main slider is fine) and, within 300ms of releasing your finger
— before the debounce settle would normally fire — close the QAM overlay entirely
(not just navigate away from the panel; actually close the Quick Access Menu).
Reopen it within a few seconds and read the slider's value; also check the journal
for a reload line timestamped around the close.

**Expected:** the value you set persists — the panel shows it on reopen, and
`config.json` on the device holds it — and the journal shows a reload line even
though the QAM was already closed when it should have fired. This is the phase's
one genuinely unresolved open question: does `Content()`'s unmount-cleanup
`flushNow()` call actually reach the daemon after the overlay tears down its own
transport, or does the in-flight `save_config` promise get cut off along with it.

**What a failure means:** if the value did NOT persist (reverted to whatever it was
before the nudge), the unmount flush is not reaching the transport — this is a
device-side finding about Decky Loader's own WS RPC lifecycle, not a bug in this
phase's Mac-verified debounce code (`flushNow()`'s call is proven to fire
synchronously in the unmount-cleanup by `panel-helpers.test.ts`; what's unproven is
whether the *promise it starts* survives past that point on the real transport). If
this fails, record it plainly — do not attempt a Mac-side fix; the mitigation (if
needed) is a research question for a follow-up phase, not an auto-fix here.

## Check 8 — Gamepad ergonomics (RESEARCH Pitfall 2 / Assumption A2) — observation, not pass/fail

Using the physical controller (not touch/mouse), traverse the Speed slider
(`min={0.01}`, `max={2.0}`, `step` derived from `BOUNDS`) and the Max speed slider
(`min={500}`, `max={20000}`, `step={100}`, inside `Show advanced`) with the analog
stick and with the D-pad. Also try Speed's `editableValue` entry point (it is the
only slider with `editableValue` set) and confirm whether it opens Steam's on-screen
keyboard as expected.

**Expected:** this check has no fixed pass/fail bar — record what you actually
observe: how many D-pad presses it takes to cross the Speed slider's full range,
whether that feels reasonable for a ~200-step range, and whether `editableValue`
opens the on-screen keyboard and accepts a typed number within bounds. If traversal
feels too coarse or too fine, note the observed step count so a future plan can
decide whether `minimumDpadGranularity` needs tuning.

**What a failure means:** N/A as a pass/fail — but if the on-screen keyboard does
NOT open for the Speed slider's `editableValue`, that is a real defect to record
(the String Inventory and UI-SPEC assume it works per the installed `@decky/ui`
type declarations) and should be filed as a follow-up item, not silently ignored.

## Check 9 — Preset selection and copy-to-slot, including idempotency and concurrency (FRT-03, criterion 3)

Select a non-active custom preset from the `Preset` dropdown and confirm the four
main sliders (and, with `Show advanced` open, the two Advanced sliders and the
tap-click toggle) snap to that preset's stored values immediately, with no 300ms
delay. Then re-select the already-active preset (tap the same option again).
Separately, nudge a main slider and — before its 300ms settle fires — tap the
`Copy current values to…` dropdown to copy into a custom slot.

**Expected:** preset selection is instant and undebounced (values change the moment
you release the dropdown, no wait). Re-selecting the already-active preset produces
no error, no toast, and the journal shows either no reload line or a harmless
no-op write (config.json unchanged). Copying into a slot toasts `Copied to
{slot label}` (the slot's own stored label, e.g. `Copied to Custom 2`), and the
slot's label itself is unchanged by the copy. The dropdown-tap-during-a-pending-
slider-settle case produces exactly ONE reload line carrying both the slider's new
value and the copy — not two racing writes.

**What a failure means:** a slider value that changes only after ~300ms following a
preset selection means the panel used the debounced path instead of the immediate
`saveImmediate` flush-and-merge helper for the dropdown. Two reload lines for the
tap-during-settle case means the flush-and-merge (`saveImmediate` cancelling the
pending debounce timer and taking its document as its own base) isn't actually
happening on the device the way it's proven to on the Mac — check the deployed
bundle isn't stale (see the deploy staleness check below) before treating this as a
real regression.

## Check 10 — Immutable preset disables the controls (FRT-03, criterion 3)

Select the built-in `default` preset from the `Preset` dropdown.

**Expected:** all four main sliders (and, if `Show advanced` is open, the two
Advanced sliders and the tap-click toggle) go visibly disabled, and the
`Select a custom preset to tune` hint row appears above them — the controls are
grayed out and inert, not merely producing a refusal toast if you try to drag them.

**What a failure means:** a slider that still responds (rather than being disabled)
when `default` is active means `physicsControlsDisabled(activePreset)` isn't being
applied to every control's `disabled` prop on the deployed build, or a stale bundle
is running (check deploy staleness below) rather than this phase's actual code.

## Check 11 — Mode assignment, the null opt-out, and auto-switching with the overlay closed (FRT-04, criterion 4)

From the `Desktop` and `Game Mode` dropdowns, assign two different custom presets
whose `friction` or `flick_threshold` values are visibly different from each other,
then set one of them (say, `Game Mode`) to `None`. Read the on-disk document:

    ssh deck@192.168.50.76 'cat /home/deck/frickpad/config.json'

Then close the QAM entirely and physically drop the device into Game Mode, then back
to the desktop, with the overlay closed throughout.

**Expected:** `mode_presets.gamescope` in the JSON is a real `null` token (not the
string `"none"`) for the slot you opted out of, and the other slot holds the chosen
preset id as a string. On the desktop/Game Mode transition with the overlay closed,
the feel changes on its own within a few seconds (`ModeWatcher` polls every 2.0s, so
up to ~2s delay is expected, not a failure) for whichever mode has a real assignment;
the journal shows a `mode -> gamescope, applying preset ...` (or `desktop`) line —
same mechanism Phase 1's Check 5 already proved, now driven by a value the panel
itself wrote instead of a hand-edited file.

**What a failure means:** a `"none"` string instead of a real JSON `null` means
`withModePreset`'s null-mapping isn't reaching the actual save on the device (this
would be surprising given the Mac-side structural-proxy tests, and should be treated
as a possible stale-bundle symptom first). No feel change or no journal line on a
transition where a real (non-null) preset is assigned means auto-switching itself
regressed — re-run Phase 1's Check 5 diagnostic (confirm `grab_in_gamescope` is
still `false`).

## Check 12 — Advanced block: collapsed on open, idempotent reveal, and coalesced writes (FRT-05, criterion 5)

Close the QAM fully and reopen it — confirm `Show advanced` is collapsed (off) on
this fresh open, even if you left it expanded last session. Toggle `Show advanced`
on and off a few times with nothing else changing. Then, with `Show advanced` open,
nudge a main slider (e.g. Friction) and, inside the same 300ms window, flip the
`Tap to click (Game Mode)` toggle.

**Expected:** `Show advanced` is collapsed on every fresh QAM open with no
exception, and toggling it (in either direction, any number of times) produces zero
journal reload lines and zero changes to `config.json` — it is purely a local
render switch, never written anywhere. The combined slider-nudge-plus-tap-click-flip
inside one window produces exactly ONE reload line carrying both changes, not two.

**What a failure means:** `Show advanced` starting expanded on a fresh open means
Decky Loader is NOT actually unmounting `Content()` on QAM close the way
`PluginView.tsx`'s source (RESEARCH.md) predicts — this would be a significant,
surprising finding worth flagging loudly, since the entire "collapsed on every open"
claim rests on that unmount. A reload line firing merely from toggling `Show
advanced` means some code path is treating the reveal as a document mutation, which
it must never be. Two reload lines for the combined case means the tap-click toggle
isn't sharing the one debouncer instance the way the Mac-side `grep -c
'createDocDebouncer('` count (still `1`) implies it should.

## Check 13 — Refused save and error surfacing (FRT-06, criterion 5)

Force a failure the backend will actually reject: hand-edit `config.json` on the
device to corrupt something the backend's `validate_structural`/default-preset
guard rejects (e.g. via SSH, temporarily set `active_preset` to a slot id that
doesn't exist, or attempt — from the panel if reachable, or a raw `save_config` call
— to write into the immutable `default` preset's fields). Alternatively, temporarily
rename/disable the daemon's unit (`sudo systemctl disable --now frickpad` and attempt
a save while it's down, if a save-while-stopped path is reachable) to force a
transport/backend-level failure.

**Expected:** a visible toast appears carrying the backend's own returned string (or
the transport exception string, `` `{verb} RPC failed: ${String(e)}` ``) rather than
the save silently appearing to succeed — and every control in the panel snaps back
to the daemon's real values on the next `refresh()` rather than continuing to display
whatever was locally typed/dragged. Restore the config/service to a working state
before continuing.

**What a failure means:** a save that appears to succeed (no toast, but the bad
value sticks or the controls keep showing the rejected value) means either the
refusal isn't actually being triggered from this path, or the panel isn't calling
`toaster.toast(...)` on `{ok: false}`, or `refresh()` isn't being awaited after the
failed mutation the way every mutation handler in `plugin/src/index.tsx` is written
to do. This is the phase's one prohibited outcome per the plan's `must_haves`: a
refused save must never look like a success.

## Check 14 — Deploy staleness (DPL-02 carried forward)

Run the deploy command, then read the panel's own stale-bundle row (it appears only
when `state.version` disagrees with the panel's own compiled `VERSION`):

    GLIDE_HOST=deck@192.168.50.76 ./deploy-plugin.sh

**Expected:** the script itself reports `DEPLOYED == BUILT (<version>)` with exit
code 0 (same as Phase 2 Check 1), and the panel shows no `Stale frontend bundle: UI
v... ≠ backend v...` row. Then, without redeploying, imagine (or actually cause, if
convenient) a mismatch — the row's exact text should read `Stale frontend bundle: UI
v{VERSION} ≠ backend v{version}` when it does appear.

**What a failure means:** a `STALE` verdict from the script, or the panel's own row
appearing right after a clean deploy, means `plugin_loader` served a cached bundle —
re-run Phase 2 Check 1's diagnostic (confirm the restart command actually ran with
the sudo password, not silently skipped).

---

## Note on `/usr/share` patches

This phase touches only `plugin/` — no `/usr/share` InputPlumber patch is affected by
anything in this checklist. If a prior phase's patch needs re-applying for unrelated
reasons, `device/patch-inputplumber.py` remains idempotent per `setup.md` §8; nothing
here changes that.

## Edge assumptions settled by each check

The phase carries twelve unresolved edge assumptions (recorded in plans 03-01
through 03-03's `must_haves.flagged_assumptions`); this table is the map from each
assumption to the check that settles it, so a partially-run checklist still shows at
a glance what remains open:

| # | Requirement | Edge category | Assumption | Settled by |
|---|-------------|---------------|------------|------------|
| 1 | FRT-01 | idempotency | Toggling to the state already in is a harmless no-op | Check 2 |
| 2 | FRT-01 | concurrency | Two rapid toggles serialize; panel shows only the newest real state | Check 2 |
| 3 | FRT-02 | boundary | Both BOUNDS endpoints are reachable and accepted | Check 4 |
| 4 | FRT-02 | precision | The saved number equals the displayed number | Check 4 |
| 5 | FRT-02 | idempotency | A settle reproducing the last-saved document still writes once | Check 5 |
| 6 | FRT-02 | concurrency | An edit made during an in-flight save is not lost | Check 3 (multi-slider window) and Check 7 (close mid-drag) |
| 7 | FRT-03 | idempotency | Re-selecting the active preset is harmless | Check 9 |
| 8 | FRT-03 | concurrency | A dropdown tap during a slider settle produces ONE reload, not two | Check 9 |
| 9 | FRT-04 | unclassified | The opt-out lands on disk as JSON null and the daemon honors it | Check 11 |
| 10 | FRT-05 | idempotency | Advanced reveal toggling causes no writes | Check 12 |
| 11 | FRT-05 | concurrency | An Advanced change coalesces with a pending main-slider settle | Check 12 |
| 12 | FRT-06 | unclassified | Every failure path produces a toast carrying the backend's own string | Check 13 |

RESEARCH Open Questions: Open Question 1 (unmount-flush reaching the daemon after
the QAM closes) is settled by Check 7. Open Question 2 (`useQuickAccessVisible`) was
resolved at research time as "not needed" and has no device check here by design.
The gamepad-traversal question (RESEARCH Pitfall 2 / Assumption A2) is an observation
recorded by Check 8, not a pass/fail assumption.

## Results

| # | Check | Pass/Fail | Notes |
|---|-------|-----------|-------|
| 1 | Status row and toggle report the real state, including a reboot | | |
| 2 | Toggle idempotency and rapid-toggle concurrency | | |
| 3 | Single settle, single write (one slider, then four in one window) | | |
| 4 | Boundary and precision at every field's BOUNDS endpoints | | |
| 5 | Re-settling the same values still writes once | | |
| 6 | The flick actually changes on the next flick | | |
| 7 | QAM close mid-drag (RESEARCH Open Question 1) | | |
| 8 | Gamepad ergonomics (observation, no pass/fail bar) | | |
| 9 | Preset selection and copy-to-slot, idempotency and concurrency | | |
| 10 | Immutable preset disables the controls | | |
| 11 | Mode assignment, null opt-out, auto-switching with overlay closed | | |
| 12 | Advanced block: collapsed on open, idempotent reveal, coalesced writes | | |
| 13 | Refused save and error surfacing | | |
| 14 | Deploy staleness (DPL-02) | | |
