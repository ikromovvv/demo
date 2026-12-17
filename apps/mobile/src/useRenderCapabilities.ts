import { useEffect, useMemo, useState } from "react";
import { logoMarkAvailable } from "./logoMark";
import { brandingAvailable } from "./branding";
import type { Api } from "./api";
import { availableUhdSurcharge, hudPaletteAvailable, localizedHudAvailable } from "./logic";

export function useRenderCapabilities(api: Api, enabled = true) {
  const token = api.token;
  const scope = useMemo(() => ({ api, token, enabled }), [api, enabled, token]);
  const [snapshot, setSnapshot] = useState<{ scope: typeof scope; surcharge: number | null; localizedHud: boolean; hudPalette: boolean; branding: boolean; logoMark: boolean }>();
  useEffect(() => {
    const { api, token, enabled } = scope;
    if (!enabled || !api.isCurrentToken(token)) return;
    const controller = new AbortController();
    api.renderCapabilities(controller.signal).catch(() => null).then((response) => {
      if (api.isCurrentToken(token, controller.signal)) setSnapshot({
        scope, surcharge: availableUhdSurcharge(response), localizedHud: localizedHudAvailable(response),
        hudPalette: hudPaletteAvailable(response), branding: brandingAvailable(response), logoMark: logoMarkAvailable(response),
      });
    });
    return () => controller.abort();
  }, [scope]);

  if (enabled && snapshot?.scope === scope && api.isCurrentToken(token)) return snapshot;
  return { surcharge: null, localizedHud: false, hudPalette: false, branding: false, logoMark: false };
}
