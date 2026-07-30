import { useEffect, useState } from "react";
import { callable, toaster, definePlugin } from "@decky/api";
import { PanelSection, PanelSectionRow, ButtonItem, ToggleField, staticClasses } from "@decky/ui";
import { FaWind } from "react-icons/fa";

import { VERSION } from "./version";

// `error` is present when the underlying `systemctl show` call itself
// failed (rc != 0) -- get_state still resolves with ok:true in that
// case (D-13), so this field is the only signal distinguishing "query
// failed" from a genuinely inactive service (WR-05).
type ServiceState = { active: boolean; enabled: boolean; pid: number; error?: string };

type State = {
  ok: boolean;
  version?: string;
  service?: ServiceState;
  config?: Record<string, unknown>;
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

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function refresh() {
    // D-13 guarantees get_state's own business logic resolves rather
    // than throws -- but the @decky/api transport itself (WS RPC
    // disconnect, plugin not yet loaded, decky-loader restart mid-call)
    // can still reject the promise, so the transport call is still
    // wrapped in try/catch.
    try {
      const result = await getState();
      if (!result.ok) {
        toaster.toast({ title: "ggglide", body: result.error ?? "get_state failed" });
        return;
      }
      if (result.service?.error) {
        toaster.toast({ title: "ggglide", body: `service query failed: ${result.service.error}` });
      }
      setState(result);
    } catch (e) {
      toaster.toast({ title: "ggglide", body: `get_state RPC failed: ${String(e)}` });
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

  async function onSaveConfig() {
    if (!state?.config) {
      return;
    }
    // Sends the whole document straight back unchanged -- the point of
    // this smoke control is proving D-17's whole-document round trip
    // works before Phase 3 puts real sliders on it.
    try {
      const result = await saveConfig(state.config);
      if (!result.ok) {
        toaster.toast({ title: "ggglide", body: result.error ?? "save failed" });
      }
    } catch (e) {
      toaster.toast({ title: "ggglide", body: `save_config RPC failed: ${String(e)}` });
    }
    await refresh();
  }

  return (
    <PanelSection title="ggglide">
      <PanelSectionRow>
        <div>frontend build: {VERSION}</div>
      </PanelSectionRow>
      <PanelSectionRow>
        <div>backend version: {state?.version ?? "-"}</div>
      </PanelSectionRow>
      <PanelSectionRow>
        <div>
          service: {state?.service ? `active=${state.service.active} enabled=${state.service.enabled} pid=${state.service.pid}` : "-"}
        </div>
      </PanelSectionRow>
      {state?.service?.error && (
        <PanelSectionRow>
          <div>service query failed: {state.service.error}</div>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={refresh}>
          Refresh state
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField
          label="ggglide service"
          checked={state?.service?.active ?? false}
          onChange={onToggleService}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={onSaveConfig} disabled={!state?.config}>
          Save config (smoke test)
        </ButtonItem>
      </PanelSectionRow>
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
