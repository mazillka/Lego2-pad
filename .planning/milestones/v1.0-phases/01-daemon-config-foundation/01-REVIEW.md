---
phase: 01-daemon-config-foundation
reviewed: 2026-07-30T00:00:00Z
depth: standard
files_reviewed: 12
files_reviewed_list:
  - src/ggglide/glide.py
  - src/ggglide/physics.py
  - src/ggglide/tracker.py
  - tests/test_config.py
  - tests/test_glider.py
  - tests/test_migration.py
  - tests/test_modewatcher.py
  - tests/test_physics.py
  - tests/test_reload.py
  - tests/test_tracker.py
  - device/config.legion-go-2.json
  - device/VERIFY-phase-01.md
findings:
  critical: 0
  warning: 6
  info: 1
  total: 7
status: fixed
fixed_at: 2026-07-30T00:00:00Z
---

# Phase 01: Code Review Report

**Reviewed:** 2026-07-30T00:00:00Z
**Depth:** standard
**Files Reviewed:** 12
**Status:** issues_found

## Summary

Reviewed the daemon's config schema/migration (`glide.py`), the pure-math physics core (`physics.py`), the evdev state machine (`tracker.py`), the full pytest suite, and the two device-only fixtures. No security vulnerabilities, hardcoded secrets, or crash-on-startup defects were found — this is a well-tested, carefully-commented module and the lock-free `ConfigHolder` design is sound in the common case.

However, several real correctness gaps survived the test suite because they sit in input shapes and interleavings the tests don't exercise: a `"presets": null` config crashes with the wrong exception type instead of the documented clean `ValueError`; `grab_in_gamescope` is evaluated once at daemon startup and is *not* actually hot-reloadable via `SIGHUP` despite the module's docstring claiming the whole config is "hot-swapped on SIGHUP"; `AppConfig`'s default `presets` factory produces an empty dict that violates the invariant `.preset()` depends on; and `TouchTracker` never resets its cached `_x`/`_y` coordinates between gestures, which can leak a stale position into the next touch's tap-displacement calculation. None of these are exploitable security issues or guaranteed crashes (the two production call sites of `AppConfig.load()` both catch broad `Exception`), so all are filed as warnings rather than blockers — but several affect the daemon's core interaction promise (tap-to-click, live reload) and should be fixed.

## Warnings

### WR-01: `"presets": null` (and other non-dict `presets`/preset-slot values) raise TypeError instead of the documented ValueError

**File:** `src/ggglide/glide.py:292`
**Issue:** `AppConfig.load`'s docstring (lines 234-245) promises that a strict validation failure is always a `ValueError` (or `json.JSONDecodeError`), and the sibling `mode_presets` field is explicitly guarded against `None` on line 280 (`data.get("mode_presets", {}) or {}`). The `presets` field has no such guard:
```python
presets_data = dict(data.get("presets", {}))
```
If a config file contains `"presets": null` — a very plausible hand-edit mistake — `data.get("presets", {})` returns `None` (the key *is* present, so the default isn't used), and `dict(None)` raises `TypeError: 'NoneType' object is not iterable`, not `ValueError`. The same class of bug exists one level down: `slot_data = dict(presets_data.get(slot, {}))` on line 303 will raise `TypeError` for `"presets": {"custom1": 42}` and a confusing `ValueError` (wrong message) for `"presets": {"custom1": "oops"}`. Both production callers (`load_or_default`, `install_sighup_reload`'s handler) catch broad `Exception`, so the daemon won't crash — but the operator sees a raw Python traceback fragment instead of the intended `"unknown preset id(s)..."`-style message, breaking the two-severity contract the docstring advertises.
**Fix:**
```python
presets_raw = data.get("presets") or {}
if not isinstance(presets_raw, dict):
    raise ValueError(f"presets must be an object, got {type(presets_raw).__name__}")
presets_data = dict(presets_raw)
```
and similarly validate each `presets_data.get(slot, {})` is a dict before treating it as one, inside the per-slot loop starting at line 302.

**Outcome:** fixed (commit `eef889f`) — `presets` and each `presets.<slot>` value are now `isinstance(..., dict)`-checked and raise `ValueError` (not `TypeError`) otherwise; regression tests added in `tests/test_config.py`.

### WR-02: `grab_in_gamescope` is not actually hot-reloadable via SIGHUP, contradicting the module docstring

**File:** `src/ggglide/glide.py:657-669`
**Issue:** The module docstring (lines 9-10) states: "Config is a v2 preset schema ... held lock-free in a ConfigHolder and hot-swapped on SIGHUP." In practice this is only true for preset fields and the globals `ModeWatcher` reads live. `GrabWatcher` is started (or not) exactly once, based on a single snapshot taken before the daemon's main loop begins:
```python
watcher = None
if holder.get().grab_in_gamescope:
    watcher = GrabWatcher()
    watcher.start()
```
If an operator edits `grab_in_gamescope` from `false` to `true` (or vice versa) in `config.json` and sends `SIGHUP`, `holder.set(new_cfg)` swaps the config object, the journal logs `"config reloaded via SIGHUP"`, and nothing about the touchpad grab actually changes — the daemon requires a full restart for this one field to take effect, with no warning logged that the change was ignored. `GrabWatcher.run()` itself also never re-checks the live config; it just keeps toggling the grab based on `gamescope_running()` for as long as the thread exists, so even disabling the setting via reload has no effect once the watcher is already running.
**Fix:** Either (a) start `GrabWatcher` unconditionally (like `ModeWatcher` already is, per lines 661-667) and have it read `holder.get().grab_in_gamescope` on each poll to decide whether to attempt the ioctl, or (b) explicitly document in the config schema / `VERIFY-phase-01.md` that `grab_in_gamescope` requires a full daemon restart and log that fact when a reload changes it without effect:
```python
def run(self) -> None:
    while True:
        want = self._holder.get().grab_in_gamescope and gamescope_running()
        ...
```

**Outcome:** fixed (commit `7995e41`), option (a) — `GrabWatcher` now takes the `ConfigHolder`, starts unconditionally in `run_daemon` (like `ModeWatcher`), and reads `holder.get().grab_in_gamescope` live on every poll; new `tests/test_grabwatcher.py` covers the reload-flips-the-setting case directly.

### WR-03: `AppConfig()`'s default `presets` factory violates the invariant `.preset()` relies on

**File:** `src/ggglide/glide.py:216`, `src/ggglide/glide.py:225-230`
**Issue:** `AppConfig.preset()` does `return self.presets[preset_id]` for any non-`"default"` id, relying on `self.presets` always containing `"custom1"`/`"custom2"`/`"custom3"`. Every *production* code path that builds an `AppConfig` (`AppConfig.load`, `AppConfig.load_or_default`) upholds this invariant explicitly. But the dataclass's own default value does not:
```python
presets: dict = field(default_factory=dict)  # "custom1".."custom3" only
```
A bare `AppConfig()` — which a future caller (e.g. Phase 2's Decky RPC backend, per this project's roadmap) could plausibly construct as an in-memory placeholder — raises `KeyError` the moment `.preset("custom1")` (or a `ModeWatcher`/`ConfigHolder.snapshot()` call) is invoked, since `presets` is silently empty rather than populated. The comment `# "custom1".."custom3" only` documents the *shape* but nothing enforces it for this default.
**Fix:**
```python
presets: dict = field(default_factory=lambda: {
    slot: replace(DEFAULT_PRESET, label=label)
    for slot, label in _SLOT_LABELS.items()
})
```
This mirrors the same pattern already used in `AppConfig.load(None)` (lines 247-250) and `load_or_default`'s exception fallback (lines 358-362), so a bare `AppConfig()` behaves identically to the documented no-config-file default instead of being a footgun.

**Outcome:** fixed (commit `cc0521c`) — `presets` field's `default_factory` now points at a new `_default_presets()` helper seeding all three custom slots from `DEFAULT_PRESET`; regression test added.

### WR-04: `TouchTracker` never resets `_x`/`_y` (or `_slot`) between gestures, leaking stale coordinates into the next touch

**File:** `src/ggglide/tracker.py:40-41`, `src/ggglide/tracker.py:67-74`, `src/ggglide/tracker.py:96-114`
**Issue:** `_x`, `_y`, and `_slot` are instance state set only inside `_feed_abs` and never reset on `BTN_TOUCH` down:
```python
if ev.value == 1:
    self._touching = True
    self._touch_start_ts = ev.ts
    self._first_sample = None
    self._samples.clear()
    return CANCEL
```
`_first_sample`/`_samples` *are* cleared here, but `_x`/`_y` are not. If a touchpad driver ever reports the first `SYN_REPORT` of a new gesture before resending `ABS_MT_POSITION_X`/`Y` for the new contact (e.g. because the underlying MT slot's coordinate happens not to have changed, or the position update simply arrives a report later than `BTN_TOUCH`), `_feed_syn` (line 116) will use the *previous* gesture's leftover `_x`/`_y` as `_first_sample` for the new touch. Since `_first_sample` is the baseline the release-time displacement check (`tracker.py:78-80`) is computed against, this produces an inflated (or occasionally deflated) displacement that doesn't reflect the actual new gesture, most often causing a legitimate short/stationary tap to fail the `tap_max_distance` check and be silently dropped (no click emitted) instead of registering as a `Tap`.
**Fix:** Reset the cached coordinates (and the slot, for symmetry) alongside the other per-gesture state:
```python
if ev.value == 1:
    self._touching = True
    self._touch_start_ts = ev.ts
    self._first_sample = None
    self._samples.clear()
    self._x = None
    self._y = None
    return CANCEL
```

**Outcome:** fixed (commit `622edb7`) — applied exactly as suggested; `tests/test_tracker.py` gained a regression test reproducing the stale-coordinate leak, manually confirmed to fail without the fix.

### WR-05: `"version": true` is silently treated as v1 due to Python's `bool == int` equality

**File:** `src/ggglide/glide.py:264`
**Issue:**
```python
version_in = data.get("version")
if version_in is None or version_in == 1:
    data = migrate_v1_to_v2(data, path)
```
In Python, `True == 1` is `True`. A config file containing `"version": true` (a plausible JSON typo for `"version": 1`) passes `version_in == 1` and is silently routed through the v1 migration path, backing up the file and rewriting it — even though `true` was never a documented version value and should be rejected by the `elif version_in != 2: raise ValueError(...)` branch a few lines down.
**Fix:**
```python
if version_in is None or (not isinstance(version_in, bool) and version_in == 1):
    data = migrate_v1_to_v2(data, path)
elif not (isinstance(version_in, int) and not isinstance(version_in, bool)) or version_in != 2:
    raise ValueError(f"unsupported config version: {version_in!r}")
```
(or more simply, reject any non-`int`/bool `version` value up front before the equality checks).

**Outcome:** fixed (commit `50812a3`) — used the simpler "reject bool up front" variant: `isinstance(version_in, bool)` raises `ValueError` before the `== 1`/`!= 2` checks run; regression tests for both `true` and `false` added.

### WR-06: No type validation for boolean/string config fields — only numeric fields are bounds-checked

**File:** `src/ggglide/glide.py:306-311`, `src/ggglide/glide.py:330-331`
**Issue:** `_check_bounds` (line 190) only validates fields present in the `BOUNDS` table, all of which are numeric. `tap_click_in_gamescope` (a `Preset` field) and `grab_in_gamescope`/`device_filter` (global `AppConfig` fields) have no equivalent check:
```python
_check_bounds(key, value)
cleaned[key] = value
```
```python
grab_in_gamescope=data.get("grab_in_gamescope", False),
```
A config file with `"tap_click_in_gamescope": "false"` (a string) or `"grab_in_gamescope": 1` would be accepted as-is per the "strict validation, all-or-nothing" philosophy documented for D-08, but silently produces wrong runtime behavior: a non-empty string is truthy in Python, so `"tap_click_in_gamescope": "false"` would still evaluate as *enabled* at `glide.py:644` (`if (preset.tap_click_in_gamescope and ...)`), the opposite of the operator's evident intent.
**Fix:** Add an explicit boolean-type check alongside the existing bounds check, e.g.:
```python
_PRESET_BOOL_FIELDS = {"tap_click_in_gamescope"}
...
if key in _PRESET_BOOL_FIELDS and not isinstance(value, bool):
    raise ValueError(f"{key} must be a boolean: {value!r}")
_check_bounds(key, value)
```
and the same for `grab_in_gamescope` at top level before line 331.

**Outcome:** fixed (commit `0919004`) — added `_PRESET_BOOL_FIELDS`/`_GLOBAL_BOOL_FIELDS` sets and a `_check_bool` helper, wired into the preset-field loop and the top-level `grab_in_gamescope` read; regression tests cover string/int rejections and the valid-bool pass-through for both fields.

## Info

### IN-01: `ConfigHolder.set()` swaps `_cfg` and clears `_mode_preset` in two non-atomic steps

**File:** `src/ggglide/glide.py:389-391`
**Issue:** The class docstring (lines 366-375) explicitly documents the lock-free design as relying on "a single reference swap" being GIL-atomic. `set()` actually performs *two* separate attribute writes:
```python
def set(self, new: AppConfig) -> None:
    self._cfg = new
    self._mode_preset = None  # D-05: manual/mode override lasts until next reload
```
A concurrent `snapshot()` call (from the `Glider` or reader thread) landing between these two lines reads the *new* `cfg` together with the *old* (not-yet-cleared) `_mode_preset`, momentarily applying a stale mode override to the freshly-reloaded config instead of falling back to `cfg.active_preset` as D-05 intends. Because preset ids are the fixed `PRESET_IDS` set and every `AppConfig` always carries all three custom slots, this can't raise — it's a narrow, non-crashing, single-tick correctness gap, not a functional defect in the common case, so it's filed as informational rather than a warning.
**Fix:** Reorder the two writes (clear the override first, then swap the config) to make the failure mode strictly safer, or fold both into one atomic tuple swap so a partial read is impossible:
```python
def set(self, new: AppConfig) -> None:
    self._mode_preset = None
    self._cfg = new
```

**Outcome:** fixed (commit `de37056`) — applied exactly as suggested; out-of-scope Info finding fixed opportunistically as a trivially safe two-line reorder alongside the in-scope Warning fixes, no new test needed (pure ordering change, existing 126-test suite stays green).

---

_Reviewed: 2026-07-30T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
