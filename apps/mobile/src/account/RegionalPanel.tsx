import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";
import { Field, Toggle } from "../kit";
import { regionalPatch, regionalPreferences, saveRegionalPreferences, systemTimeZone, validTimeZone, type RegionalPreferences } from "../regional";
import { Button, Pills, s, useApp } from "../ui";

export function RegionalPanel() {
  const { api, me, t, setRegionalProfile } = useApp();
  const [saved, setSaved] = useState(() => regionalPreferences(me));
  const [draft, setDraft] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<"saveFailed" | "saved">();
  const request = useRef<AbortController | null>(null);
  const credential = api.token;
  useEffect(() => {
    setBusy(false);
    return () => {
      request.current?.abort();
      request.current = null;
    };
  }, [api, credential]);

  if (typeof me.timezone_auto !== "boolean") return null;

  const update = (patch: Partial<RegionalPreferences>) => {
    setDraft((previous) => ({ ...previous, ...patch }));
    setNotice(undefined);
  };
  const patch = regionalPatch(saved, draft);
  const valid = patch.timezone === undefined || patch.timezone === saved.timezone || validTimeZone(patch.timezone);
  const regionValid = !patch.region || /^[A-Z]{2}$/.test(patch.region);
  const changes = Object.keys(patch).length > 0;

  const save = async () => {
    if (request.current || !valid || !regionValid || !changes) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setNotice(undefined);
    try {
      const result = await saveRegionalPreferences(api, credential, me.id, patch, controller.signal);
      if (result && setRegionalProfile(result, credential)) {
        const preferences = regionalPreferences(result);
        setSaved(preferences);
        setDraft(preferences);
        setNotice("saved");
      }
    } catch {
      if (api.isCurrentToken(credential, controller.signal)) setNotice("saveFailed");
    } finally {
      if (request.current === controller) {
        request.current = null;
        setBusy(false);
      }
    }
  };

  return (
    <View style={s.card}>
      <Text accessibilityRole="header" style={s.bold}>{t("regionalTitle")}</Text>
      <Toggle label={t("regionalAuto")} value={draft.timezone_auto} disabled={busy} onChange={(timezone_auto) => update({ timezone_auto })} />
      {draft.timezone_auto
        ? <Text style={s.muted}>{t("regionalDetected", { zone: systemTimeZone() })}</Text>
        : <View style={{ gap: 6 }}>
            <Text style={s.muted}>{t("regionalZone")}</Text>
            <Field label={t("regionalZone")} value={draft.timezone} placeholder="Asia/Tashkent"
              editable={!busy} autoCapitalize="none" autoCorrect={false} maxLength={64}
              onChangeText={(timezone) => update({ timezone })} />
            {!valid && <Text style={s.error}>{t("regionalBadZone")}</Text>}
          </View>}
      <Text style={s.muted}>{t("regionalRegion")}</Text>
      <Field label={t("regionalRegion")} value={draft.region} placeholder="UZ" editable={!busy}
        autoCapitalize="characters" autoCorrect={false} maxLength={2} onChangeText={(region) => update({ region })} />
      {!regionValid && <Text style={s.error}>{t("regionalBadRegion")}</Text>}
      <Text style={s.muted}>{t("regionalHour")}</Text>
      <Pills value={draft.hour_cycle} onChange={(hour_cycle) => { if (!busy) update({ hour_cycle }); }} items={[
        { id: "auto", label: t("regionalSystem") }, { id: "h12", label: t("regional12") }, { id: "h23", label: t("regional24") },
      ]} />
      <Button title={t(busy ? "saving" : "regionalSave")} disabled={busy || !valid || !regionValid || !changes} onPress={() => void save()} />
      {notice && <Text accessibilityLiveRegion="polite" style={notice === "saved" ? s.muted : s.error}>{t(notice)}</Text>}
    </View>
  );
}
