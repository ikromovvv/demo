"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useI18n } from "./i18n";
import { deviceTimeZone, regionalFormats, regionalPreferences, type RegionalPreferences } from "./regional";

const RegionalContext = createContext<RegionalPreferences | null>(null);

export function RegionalProvider({ profile, children }: { profile: Partial<RegionalPreferences> | null; children: ReactNode }) {
  const { timezone, timezone_auto, region, hour_cycle } = profile ?? {};
  const preferences = useMemo(
    () => regionalPreferences({ timezone, timezone_auto, region, hour_cycle }),
    [timezone, timezone_auto, region, hour_cycle],
  );
  return <RegionalContext.Provider value={preferences}>{children}</RegionalContext.Provider>;
}

export function useRegionalFormats() {
  const { lang } = useI18n();
  const preferences = useContext(RegionalContext);
  const [systemZone, setSystemZone] = useState("UTC");
  const automaticZone = preferences?.timezone_auto ?? true;
  useEffect(() => {
    if (automaticZone) setSystemZone(deviceTimeZone());
  }, [automaticZone]);
  return useMemo(() => regionalFormats(lang, preferences ?? regionalPreferences(), systemZone), [lang, preferences, systemZone]);
}
