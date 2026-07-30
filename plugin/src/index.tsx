import { useEffect, useRef, useState } from "react";
import { callable, toaster, definePlugin } from "@decky/api";
import { PanelSection, PanelSectionRow, ToggleField, SliderField, DropdownItem, ButtonItem, staticClasses } from "@decky/ui";
import { FaMousePointer } from "react-icons/fa";

import { VERSION } from "./version";
import {
  BOUNDS,
  STEPS,
  PRESET_IDS,
  DEFAULT_PRESET,
  createDocDebouncer,
  createSequenceGuard,
  physicsControlsDisabled,
  readPresetField,
  withPresetField,
  withActivePreset,
  withCopyToSlot,
  presetOptions,
  customSlotOptions,
  presetLabel,
  quantizeToStep,
  modeOptions,
  withModePreset,
  readModePreset,
  type ConfigDoc,
  type PresetId,
  type CustomPresetId,
  type PhysicsField,
  type ModeChoice,
} from "./panel-helpers";

// `error` is present when the underlying `systemctl show` call itself
// failed (rc != 0) -- get_state still resolves with ok:true in that
// case (D-13), so this field is the only signal distinguishing "query
// failed" from a genuinely inactive service (WR-05).
type ServiceState = { active: boolean; enabled: boolean; pid: number; error?: string };

type State = {
  ok: boolean;
  // Filesystem presence of the daemon dir (D-11/D-44) -- absent (undefined)
  // only while state itself is still null (pre-first-fetch); once a
  // successful get_state() has resolved this is always a real boolean.
  installed?: boolean;
  version?: string;
  service?: ServiceState;
  config?: ConfigDoc;
  error?: string;
  // D-47: computed independently of `installed` -- the InputPlumber block
  // exists whether or not a daemon is present, so this can be true in
  // either panel view.
  touchpad_blocked?: boolean;
};

// Shared shape for the mutating verbs -- all resolve rather than throw
// (D-13), so the frontend always branches on `.ok`. `warnings` carries
// install_daemon's best-effort step failures (e.g. the KDE flat-profile
// step on a non-KDE host) alongside an overall ok:true.
type Result = { ok: boolean; error?: string; warnings?: string[] };

// The strings below must match plugin/main.py's `async def` method names
// character-for-character -- decky-loader dispatches by name, and a
// mismatch surfaces only as a runtime error on the device.
const getState = callable<[], State>("get_state");
const toggleService = callable<[on: boolean], Result>("toggle_service");
const saveConfig = callable<[config: Record<string, unknown>], Result>("save_config");
// install_daemon takes no arguments; resolves once the daemon has been
// copied, seeded, enabled and the (best-effort) KDE profile written (D-46).
const installDaemon = callable<[], Result>("install_daemon");
// uninstall_daemon takes no arguments; a full wipe -- unit stop+disable,
// unit file removed, ~/frickpad/ (including config.json) removed (D-50).
const uninstallDaemon = callable<[], Result>("uninstall_daemon");
// fix_touchpad takes no arguments; re-runs the InputPlumber unblock patch
// (D-47) -- the same script install_daemon's final step invokes.
const fixTouchpad = callable<[], Result>("fix_touchpad");

function Content() {
  const [state, setState] = useState<State | null>(null);
  // True once the first refresh() call (mount or otherwise) has settled,
  // success or failure -- distinguishes "Loading…" from "Backend
  // unreachable" (D-29, FRT-01).
  const [initialFetchDone, setInitialFetchDone] = useState(false);
  // Plain local reveal state (D-39) -- never written into the config
  // document, never persisted anywhere. Content() genuinely unmounts on
  // every QAM close, so this initializer alone delivers "collapsed on
  // every fresh open" for free; there is nothing else to implement.
  const [showAdvanced, setShowAdvanced] = useState(false);

  // The newest locally-edited document, or null when nothing is pending
  // (i.e. the panel should read from state.config). Every builder call
  // takes its base document from currentDoc(), never from a stale
  // closure copy, so an edit made while a save is in flight is not lost.
  const pendingConfig = useRef<ConfigDoc | null>(null);

  const sequenceRef = useRef<ReturnType<typeof createSequenceGuard> | null>(null);
  if (sequenceRef.current === null) {
    sequenceRef.current = createSequenceGuard();
  }

  const debouncerRef = useRef<ReturnType<typeof createDocDebouncer<ConfigDoc>> | null>(null);
  if (debouncerRef.current === null) {
    debouncerRef.current = createDocDebouncer(300, doSave);
  }

  function currentDoc(): ConfigDoc | undefined {
    return pendingConfig.current ?? state?.config;
  }

  // active_preset comes straight from get_state()'s raw json.load of
  // config.json (no read-time validation -- validate_structural only
  // runs on the save_config write path), so a hand-edited config.json
  // with an unknown active_preset value must not be trusted via an
  // unchecked cast (WR-02): validate membership the same way
  // readPresetField/presetLabel already defend against read-time
  // corruption, falling back to null (== physicsControlsDisabled) rather
  // than silently enabling the sliders for a preset id that isn't real.
  // Computed once per render, here (hoisted above the handlers below), so
  // every mutation handler can reuse this single validated value instead
  // of each recomputing its own unvalidated raw cast (WR-04).
  const doc = currentDoc();
  const rawActivePreset = doc?.active_preset;
  const activePreset: PresetId | null =
    typeof rawActivePreset === "string" && (PRESET_IDS as readonly string[]).includes(rawActivePreset)
      ? (rawActivePreset as PresetId)
      : null;

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Flush-on-unmount (RESEARCH Pattern 2 / Pitfall 1): the QAM's
  // Content() genuinely unmounts on close. The pending write must be
  // fired here, not cancelled, or a nudge made inside the 300ms settle
  // window would silently never reach the daemon.
  useEffect(() => {
    return () => {
      debouncerRef.current?.flushNow();
    };
  }, []);

  async function refresh() {
    const token = sequenceRef.current!.begin();
    // D-13 guarantees get_state's own business logic resolves rather
    // than throws -- but the @decky/api transport itself (WS RPC
    // disconnect, plugin not yet loaded, decky-loader restart mid-call)
    // can still reject the promise, so the transport call is still
    // wrapped in try/catch.
    try {
      const result = await getState();
      if (!sequenceRef.current!.isLatest(token)) {
        // A newer refresh has already started -- this response is
        // stale and must never repaint over a newer one (FRT-01
        // concurrency edge).
        return;
      }
      if (!result.ok) {
        toaster.toast({ title: "FrickPad", body: result.error ?? "get_state failed" });
        setInitialFetchDone(true);
        return;
      }
      setState(result);
      // WR-01: don't clear a newer, not-yet-saved edit's local reflection
      // just because an older refresh() round trip finally resolved.
      // Sequence: edit A saves -> its refresh() is in flight -> user
      // drags again (edit B, a fresh debounce timer independent of A's
      // refresh()) -> A's refresh() resolves here. Without this guard,
      // pendingConfig.current (== B) would be nulled and currentDoc()
      // would fall back to state.config (== A), visibly snapping the
      // slider backward until B's own timer fires and its refresh()
      // completes. The debouncer's own pending() accessor is the source
      // of truth for "is there a newer edit still queued" -- B itself was
      // never at risk of being lost (the debouncer's pendingDoc closure
      // holds it independently), only its local display was.
      if (!debouncerRef.current?.pending()) {
        pendingConfig.current = null;
      }
      setInitialFetchDone(true);
    } catch (e) {
      if (!sequenceRef.current!.isLatest(token)) {
        return;
      }
      toaster.toast({ title: "FrickPad", body: `get_state RPC failed: ${String(e)}` });
      setInitialFetchDone(true);
    }
  }

  async function onToggleService(next: boolean) {
    try {
      const result = await toggleService(next);
      if (!result.ok) {
        toaster.toast({ title: "FrickPad", body: result.error ?? "toggle failed" });
      }
    } catch (e) {
      toaster.toast({ title: "FrickPad", body: `toggle_service RPC failed: ${String(e)}` });
    }
    // Never set the displayed value from the requested value -- always
    // re-read real state, so a failed toggle visibly snaps back instead
    // of lying (BCK-02).
    await refresh();
  }

  // D-43: the owner acts once (one press) and sees a result toast -- unlike
  // every other mutation handler in this file, this one also toasts on
  // success, since a silent success would leave the install-only view
  // apparently unchanged until the trailing refresh() resolves.
  async function onInstallDaemon() {
    try {
      const result = await installDaemon();
      if (!result.ok) {
        toaster.toast({ title: "FrickPad", body: result.error ?? "install failed" });
      } else {
        const body =
          result.warnings && result.warnings.length > 0
            ? result.warnings.join(" ")
            : "Daemon installed and running";
        toaster.toast({ title: "FrickPad", body });
      }
    } catch (e) {
      toaster.toast({ title: "FrickPad", body: `install_daemon RPC failed: ${String(e)}` });
    }
    // Never optimistic about the outcome -- the panel's transition to the
    // full control view comes from the backend's own next get_state()
    // truth (BCK-02), same as every other mutation here.
    await refresh();
  }

  // Same shape as onInstallDaemon -- a deliberate, destructive action (D-50)
  // gets the same "acts once, sees a result toast" treatment as install.
  async function onUninstallDaemon() {
    try {
      const result = await uninstallDaemon();
      if (!result.ok) {
        toaster.toast({ title: "FrickPad", body: result.error ?? "uninstall failed" });
      } else {
        toaster.toast({ title: "FrickPad", body: "Daemon removed" });
      }
    } catch (e) {
      toaster.toast({ title: "FrickPad", body: `uninstall_daemon RPC failed: ${String(e)}` });
    }
    await refresh();
  }

  // Same shape as onInstallDaemon/onUninstallDaemon -- a deliberate,
  // one-tap repair action (D-47) gets its own result toast, unlike the
  // silent-on-success mutation handlers below.
  async function onFixTouchpad() {
    try {
      const result = await fixTouchpad();
      if (!result.ok) {
        toaster.toast({ title: "FrickPad", body: result.error ?? "fix failed" });
      } else {
        toaster.toast({ title: "FrickPad", body: "Touchpad unblocked" });
      }
    } catch (e) {
      toaster.toast({ title: "FrickPad", body: `fix_touchpad RPC failed: ${String(e)}` });
    }
    await refresh();
  }

  async function doSave(doc: ConfigDoc) {
    // D-32: silent on success -- a successful debounced slider save
    // produces no toast, only a failure does. Toast spam during a
    // tuning session would break the flick/feel/nudge/flick-again loop.
    try {
      const result = await saveConfig(doc);
      if (!result.ok) {
        toaster.toast({ title: "FrickPad", body: result.error ?? "save failed" });
      }
    } catch (e) {
      toaster.toast({ title: "FrickPad", body: `save_config RPC failed: ${String(e)}` });
    }
    await refresh();
  }

  // Generalized over any of the four physics fields -- the Friction
  // slider's original handler, widened to a field parameter so all four
  // sliders share one function instead of four near-duplicates.
  function onPhysicsFieldChange(field: PhysicsField, value: number) {
    const doc = currentDoc();
    // Reuses the validated module-scope activePreset (WR-04) rather than
    // recomputing an unchecked cast of doc.active_preset here -- the
    // slider is disabled in this state (D-33/D-42), but guard here too
    // since onChange can theoretically still fire.
    if (!doc || activePreset === "default" || activePreset === null) {
      return;
    }
    const quantized = quantizeToStep(value, STEPS[field]);
    const nextDoc = withPresetField(doc, activePreset, field, quantized);
    pendingConfig.current = nextDoc;
    // Reflect locally so the thumb tracks the finger -- never optimistic
    // about the SAVE outcome (that's still governed by refresh() after
    // doSave), only about what the control itself displays mid-drag.
    setState((s) => (s ? { ...s, config: nextDoc } : s));
    debouncerRef.current!.schedule(nextDoc);
  }

  // Same debounce group as the physics sliders (D-40): the boolean field
  // gets no special-case timing, it resets the one shared timer exactly
  // like a slider drag does. No quantization step -- there is nothing to
  // snap for a boolean.
  function onTapClickChange(value: boolean) {
    const doc = currentDoc();
    // Reuses the validated module-scope activePreset (WR-04) instead of
    // recomputing an unchecked cast of doc.active_preset here.
    if (!doc || activePreset === "default" || activePreset === null) {
      return;
    }
    const nextDoc = withPresetField(doc, activePreset, "tap_click_in_gamescope", value);
    pendingConfig.current = nextDoc;
    setState((s) => (s ? { ...s, config: nextDoc } : s));
    debouncerRef.current!.schedule(nextDoc);
  }

  // Shared immediate (undebounced) save path for the preset and
  // copy-to-slot dropdowns (D-35/D-36 -- a discrete tap is a completed
  // intent, not a drag in progress). Flush-and-merge: the pending
  // debounced document (if any) is taken as the base and its timer is
  // cancelled first, so a dropdown tap made during a slider settle
  // merges both changes into ONE write instead of racing two separate
  // saves (FRT-03 concurrency edge). Follows the same mutation-handler
  // shape as every other RPC call: try/catch, toast on failure, always
  // refresh() after.
  async function saveImmediate(buildNext: (doc: ConfigDoc) => ConfigDoc): Promise<Result | undefined> {
    const base = pendingConfig.current ?? currentDoc();
    debouncerRef.current!.cancel();
    if (!base) {
      return undefined;
    }
    const nextDoc = buildNext(base);
    pendingConfig.current = nextDoc;
    setState((s) => (s ? { ...s, config: nextDoc } : s));
    let result: Result;
    try {
      result = await saveConfig(nextDoc);
      if (!result.ok) {
        toaster.toast({ title: "FrickPad", body: result.error ?? "save failed" });
      }
    } catch (e) {
      result = { ok: false };
      toaster.toast({ title: "FrickPad", body: `save_config RPC failed: ${String(e)}` });
    }
    await refresh();
    return result;
  }

  async function onSelectPreset(id: PresetId) {
    // Silent on success like every other mutation (D-32) -- selecting a
    // preset has an immediately visible effect (the sliders snap to the
    // new values), so no confirmation toast is needed.
    await saveImmediate((doc) => withActivePreset(doc, id));
  }

  async function onCopyToSlot(to: CustomPresetId) {
    const doc = currentDoc();
    if (!doc) {
      return;
    }
    // Reuses the validated module-scope activePreset (WR-04) instead of
    // an unchecked cast of doc.active_preset -- this handler has no
    // disabled-prop first line of defense (unlike the sliders above), so
    // it is the only guard against copying from a corrupted preset id.
    const from = activePreset ?? "default";
    // The target slot's own stored label survives the copy (D-37) -- read
    // it before the save so the toast can name the slot the owner
    // actually chose, not whatever the daemon's re-read happens to settle
    // to a tick later.
    const label = presetLabel(doc, to);
    const result = await saveImmediate((d) => withCopyToSlot(d, from, to));
    if (result?.ok) {
      // The one deliberate success toast in the panel (D-36) -- a copy
      // has no other visible effect, so silence here would look like
      // nothing happened.
      toaster.toast({ title: "FrickPad", body: `Copied to ${label}` });
    }
  }

  // Same immediate flush-and-merge path as onSelectPreset/onCopyToSlot --
  // a mode assignment is a completed intent, not a drag in progress
  // (D-38), so it saves with no debounce.
  async function onModeChange(mode: "desktop" | "gamescope", choice: ModeChoice) {
    await saveImmediate((doc) => withModePreset(doc, mode, choice));
  }

  const version = state?.version;
  // A safe stand-in ConfigDoc for the dropdown option builders when
  // nothing has loaded yet (state === null) -- presetOptions/
  // customSlotOptions already fall back to SLOT_LABELS for an absent
  // `presets` key, so this still renders all four/three options rather
  // than an empty list while loading.
  const displayDoc: ConfigDoc = doc ?? { version: 2, active_preset: "default" };
  function fieldValue(field: PhysicsField): number {
    return doc ? readPresetField(doc, activePreset ?? "default", field) : DEFAULT_PRESET[field];
  }
  // Boolean counterpart to fieldValue -- same fallback semantics (immutable
  // id or nothing loaded yet resolves to DEFAULT_PRESET's own value).
  function tapClickValue(): boolean {
    const presetId = activePreset ?? "default";
    if (!doc || presetId === "default") {
      return DEFAULT_PRESET.tap_click_in_gamescope;
    }
    const slot = doc.presets?.[presetId];
    const value = slot?.tap_click_in_gamescope;
    return typeof value === "boolean" ? value : DEFAULT_PRESET.tap_click_in_gamescope;
  }

  // D-47: shared fragment for both views -- a blocked touchpad means
  // inertia is silently dead, so it renders above every other row
  // including the Install button/status line. Gated on a strict ===
  // true check (like `installed === false` above) so neither the
  // pre-first-fetch `state === null` nor an absent field renders it.
  const touchpadBanner = state?.touchpad_blocked === true && (
    <>
      <PanelSectionRow>
        <div>Touchpad blocked by InputPlumber</div>
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={onFixTouchpad}>
          Fix touchpad
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <div>A SteamOS update re-applied the block. This re-runs the unblock patch.</div>
      </PanelSectionRow>
    </>
  );

  // D-44: install-only view. Rendered instead of the full control panel
  // whenever the backend reports no daemon on disk -- exactly three rows
  // (status line, Install button, hint), no sliders, no dropdowns, no
  // Advanced toggle. `state?.installed === false` (rather than a falsy
  // check) deliberately excludes both `state === null` (still loading)
  // and `installed === undefined` (an unreachable backend never reported
  // ok:true at all) -- neither of those should show the install prompt.
  if (state?.installed === false) {
    return (
      <PanelSection title="FrickPad">
        {touchpadBanner}
        <PanelSectionRow>
          <div>Daemon not installed · v{version}</div>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onInstallDaemon}>
            Install daemon
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <div>
            Installs the FrickPad daemon, enables its service, and frees the touchpad. No
            password needed.
          </div>
        </PanelSectionRow>
      </PanelSection>
    );
  }

  return (
    <PanelSection title="FrickPad">
      {touchpadBanner}
      <PanelSectionRow>
        <ToggleField
          label="Inertia"
          checked={state?.service?.active ?? false}
          disabled={state === null}
          onChange={onToggleService}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <div>
          {state === null
            ? initialFetchDone
              ? "Backend unreachable"
              : "Loading…"
            : state.service?.active
              ? `Running · v${version}`
              : `Stopped · v${version}`}
        </div>
      </PanelSectionRow>
      {state?.service?.error && (
        <PanelSectionRow>
          <div>Status unavailable: {state.service.error}</div>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <DropdownItem
          label="Preset"
          description="Which preset's physics the sliders below are tuning"
          rgOptions={presetOptions(displayDoc)}
          selectedOption={activePreset ?? "default"}
          onChange={(option) => onSelectPreset(option.data)}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <DropdownItem
          label="Copy current values to…"
          rgOptions={customSlotOptions(displayDoc)}
          selectedOption={null}
          onChange={(option) => onCopyToSlot(option.data)}
        />
      </PanelSectionRow>
      {physicsControlsDisabled(activePreset) && (
        <PanelSectionRow>
          <div>Select a custom preset to tune</div>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <SliderField
          label="Flick threshold"
          description="Minimum swipe speed that counts as a flick"
          min={BOUNDS.flick_threshold[0]}
          max={BOUNDS.flick_threshold[1]}
          step={STEPS.flick_threshold}
          showValue
          editableValue
          value={fieldValue("flick_threshold")}
          disabled={physicsControlsDisabled(activePreset)}
          onChange={(v) => onPhysicsFieldChange("flick_threshold", v)}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <SliderField
          label="Friction"
          description="How fast the glide slows down — higher stops sooner"
          min={BOUNDS.friction[0]}
          max={BOUNDS.friction[1]}
          step={STEPS.friction}
          showValue
          editableValue
          value={fieldValue("friction")}
          disabled={physicsControlsDisabled(activePreset)}
          onChange={(v) => onPhysicsFieldChange("friction", v)}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <SliderField
          label="Speed"
          description="How far a flick throws the cursor"
          min={BOUNDS.speed_scale[0]}
          max={BOUNDS.speed_scale[1]}
          step={STEPS.speed_scale}
          showValue
          editableValue
          value={fieldValue("speed_scale")}
          disabled={physicsControlsDisabled(activePreset)}
          onChange={(v) => onPhysicsFieldChange("speed_scale", v)}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <SliderField
          label="Curve"
          description="0 = steady slowdown, 1 = front-loaded slowdown"
          min={BOUNDS.curve[0]}
          max={BOUNDS.curve[1]}
          step={STEPS.curve}
          showValue
          editableValue
          value={fieldValue("curve")}
          disabled={physicsControlsDisabled(activePreset)}
          onChange={(v) => onPhysicsFieldChange("curve", v)}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <DropdownItem
          label="Desktop"
          rgOptions={modeOptions(displayDoc)}
          selectedOption={readModePreset(displayDoc, "desktop")}
          onChange={(option) => onModeChange("desktop", option.data)}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <DropdownItem
          label="Game Mode"
          rgOptions={modeOptions(displayDoc)}
          selectedOption={readModePreset(displayDoc, "gamescope")}
          onChange={(option) => onModeChange("gamescope", option.data)}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField label="Show advanced" checked={showAdvanced} onChange={setShowAdvanced} />
      </PanelSectionRow>
      {showAdvanced && (
        <>
          <PanelSectionRow>
            <SliderField
              label="Stop speed"
              description="Glide is considered finished below this speed"
              min={BOUNDS.stop_speed[0]}
              max={BOUNDS.stop_speed[1]}
              step={STEPS.stop_speed}
              showValue
              editableValue
              value={fieldValue("stop_speed")}
              disabled={physicsControlsDisabled(activePreset)}
              onChange={(v) => onPhysicsFieldChange("stop_speed", v)}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <SliderField
              label="Max speed"
              description="Caps how fast a flick can throw the cursor"
              min={BOUNDS.max_speed[0]}
              max={BOUNDS.max_speed[1]}
              step={STEPS.max_speed}
              showValue
              editableValue
              value={fieldValue("max_speed")}
              disabled={physicsControlsDisabled(activePreset)}
              onChange={(v) => onPhysicsFieldChange("max_speed", v)}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <ToggleField
              label="Tap to click (Game Mode)"
              description="Synthesizes a left click on tap while in Game Mode — desktop tap-to-click is handled by KDE"
              checked={tapClickValue()}
              disabled={physicsControlsDisabled(activePreset)}
              onChange={onTapClickChange}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              description="Stops the service and removes ~/frickpad including your saved tuning."
              onClick={onUninstallDaemon}
            >
              Uninstall daemon
            </ButtonItem>
          </PanelSectionRow>
        </>
      )}
      {version !== undefined && version !== VERSION && (
        <PanelSectionRow>
          <div>
            Stale frontend bundle: UI v{VERSION} ≠ backend v{version}
          </div>
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}

export default definePlugin(() => {
  return {
    name: "FrickPad",
    titleView: <div className={staticClasses.Title}>FrickPad</div>,
    content: <Content />,
    icon: <FaMousePointer />,
  };
});
