import { useEffect, useState } from "react";
import { callable, toaster, definePlugin } from "@decky/api";
import { PanelSection, PanelSectionRow, ButtonItem, ToggleField, staticClasses } from "@decky/ui";
import { FaWind } from "react-icons/fa";

import { VERSION } from "./version";

type ServiceState = { active: boolean; enabled: boolean; pid: number };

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
    const result = await getState();
    // D-13 guarantees get_state resolves rather than throws, so there is
    // no try/catch here -- branch on result.ok instead.
    if (!result.ok) {
      toaster.toast({ title: "ggglide", body: result.error ?? "get_state failed" });
      return;
    }
    setState(result);
  }

  async function onToggleService(next: boolean) {
    const result = await toggleService(next);
    if (!result.ok) {
      toaster.toast({ title: "ggglide", body: result.error ?? "toggle failed" });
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
    const result = await saveConfig(state.config);
    if (!result.ok) {
      toaster.toast({ title: "ggglide", body: result.error ?? "save failed" });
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
