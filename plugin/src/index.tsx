import { useEffect, useRef, useState } from "react";
import { callable, toaster, definePlugin } from "@decky/api";
import { PanelSection, PanelSectionRow, ToggleField, SliderField, staticClasses } from "@decky/ui";
import { FaWind } from "react-icons/fa";

import { VERSION } from "./version";
import {
  BOUNDS,
  STEPS,
  DEFAULT_PRESET,
  createDocDebouncer,
  createSequenceGuard,
  physicsControlsDisabled,
  readPresetField,
  withPresetField,
  quantizeToStep,
  type ConfigDoc,
  type PresetId,
} from "./panel-helpers";

// `error` is present when the underlying `systemctl show` call itself
// failed (rc != 0) -- get_state still resolves with ok:true in that
// case (D-13), so this field is the only signal distinguishing "query
// failed" from a genuinely inactive service (WR-05).
type ServiceState = { active: boolean; enabled: boolean; pid: number; error?: string };

type State = {
  ok: boolean;
  version?: string;
  service?: ServiceState;
  config?: ConfigDoc;
  error?: string;
};

// Shared shape for the two mutating verbs -- both resolve rather than
// throw (D-13), so the frontend always branches on `.ok`.
type Result = { ok: boolean; error?: string };

// The strings below must match plugin/main.py's `async def` method names
// character-for-character -- decky-loader dispatches by name, and a
// mismatch surfaces only as a runtime error on the device.
const getState = callable<[], State>("get_state");
const toggleService = callable<[on: boolean], Result>("toggle_service");
const saveConfig = callable<[config: Record<string, unknown>], Result>("save_config");

function Content() {
  const [state, setState] = useState<State | null>(null);
  // True once the first refresh() call (mount or otherwise) has settled,
  // success or failure -- distinguishes "Loading…" from "Backend
  // unreachable" (D-29, FRT-01).
  const [initialFetchDone, setInitialFetchDone] = useState(false);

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
    debouncerRef.current = createDocDebouncer<ConfigDoc>(300, doSave);
  }

  function currentDoc(): ConfigDoc | undefined {
    return pendingConfig.current ?? state?.config;
  }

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
        toaster.toast({ title: "ggglide", body: result.error ?? "get_state failed" });
        setInitialFetchDone(true);
        return;
      }
      setState(result);
      pendingConfig.current = null;
      setInitialFetchDone(true);
    } catch (e) {
      if (!sequenceRef.current!.isLatest(token)) {
        return;
      }
      toaster.toast({ title: "ggglide", body: `get_state RPC failed: ${String(e)}` });
      setInitialFetchDone(true);
    }
  }

  async function onToggleService(next: boolean) {
    try {
      const result = await toggleService(next);
      if (!result.ok) {
        toaster.toast({ title: "ggglide", body: result.error ?? "toggle failed" });
      }
    } catch (e) {
      toaster.toast({ title: "ggglide", body: `toggle_service RPC failed: ${String(e)}` });
    }
    // Never set the displayed value from the requested value -- always
    // re-read real state, so a failed toggle visibly snaps back instead
    // of lying (BCK-02).
    await refresh();
  }

  async function doSave(doc: ConfigDoc) {
    // D-32: silent on success -- a successful debounced slider save
    // produces no toast, only a failure does. Toast spam during a
    // tuning session would break the flick/feel/nudge/flick-again loop.
    try {
      const result = await saveConfig(doc);
      if (!result.ok) {
        toaster.toast({ title: "ggglide", body: result.error ?? "save failed" });
      }
    } catch (e) {
      toaster.toast({ title: "ggglide", body: `save_config RPC failed: ${String(e)}` });
    }
    await refresh();
  }

  function onFrictionChange(value: number) {
    const doc = currentDoc();
    const activePreset = doc?.active_preset ?? null;
    if (!doc || activePreset === "default" || activePreset === null) {
      // The immutable preset never accepts a physics write -- the
      // slider is disabled in this state (D-33/D-42), but guard here
      // too since onChange can theoretically still fire.
      return;
    }
    const quantized = quantizeToStep(value, STEPS.friction);
    const nextDoc = withPresetField(doc, activePreset, "friction", quantized);
    pendingConfig.current = nextDoc;
    // Reflect locally so the thumb tracks the finger -- never optimistic
    // about the SAVE outcome (that's still governed by refresh() after
    // doSave), only about what the control itself displays mid-drag.
    setState((s) => (s ? { ...s, config: nextDoc } : s));
    debouncerRef.current!.schedule(nextDoc);
  }

  const doc = currentDoc();
  const activePreset: PresetId | null = (doc?.active_preset as PresetId | undefined) ?? null;
  const version = state?.version;
  const frictionValue = doc
    ? readPresetField(doc, activePreset ?? "default", "friction")
    : DEFAULT_PRESET.friction;

  return (
    <PanelSection title="ggglide">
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
        <SliderField
          label="Friction"
          description="How fast the glide slows down — higher stops sooner"
          min={BOUNDS.friction[0]}
          max={BOUNDS.friction[1]}
          step={STEPS.friction}
          showValue
          value={frictionValue}
          disabled={physicsControlsDisabled(activePreset)}
          onChange={onFrictionChange}
        />
      </PanelSectionRow>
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
    name: "ggglide",
    titleView: <div className={staticClasses.Title}>ggglide</div>,
    content: <Content />,
    icon: <FaWind />,
  };
});
