import { useState } from "react";
import { callable, toaster, definePlugin } from "@decky/api";
import { PanelSection, PanelSectionRow, ButtonItem, staticClasses } from "@decky/ui";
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

// The string below must match plugin/main.py's `async def get_state`
// method name character-for-character -- decky-loader dispatches by
// name, and a mismatch surfaces only as a runtime error on the device.
const getState = callable<[], State>("get_state");

function Content() {
  const [state, setState] = useState<State | null>(null);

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
