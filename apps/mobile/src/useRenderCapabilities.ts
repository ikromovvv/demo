import { useEffect, useMemo, useState } from "react";
import type { Api } from "./api";
import { availableUhdSurcharge } from "./logic";

export function useRenderCapabilities(api: Api, enabled = true) {
  const token = api.token;
  const scope = useMemo(() => ({ api, token, enabled }), [api, enabled, token]);
  const [snapshot, setSnapshot] = useState<{ scope: typeof scope; surcharge: number | null }>();
  useEffect(() => {
    const { api, token, enabled } = scope;
    if (!enabled || !api.isCurrentToken(token)) return;
    const controller = new AbortController();
    api.renderCapabilities(controller.signal).then(availableUhdSurcharge, () => null).then((surcharge) => {
      if (api.isCurrentToken(token, controller.signal)) setSnapshot({ scope, surcharge });
    });
    return () => controller.abort();
  }, [scope]);

  if (enabled && snapshot?.scope === scope && api.isCurrentToken(token)) return snapshot.surcharge;
  return null;
}
