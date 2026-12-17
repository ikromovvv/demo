import { useCallback, useEffect, useMemo, useState } from "react";
import { ActivityIndicator, Text, View } from "react-native";
import { createDevicePanel, deviceOnline, nextDeviceExpiry, type LinkedDevice, type DeviceSnapshot } from "../devicePanel";
import { Button, c, s, Tag, useApp, useScreenRefresh } from "../ui";

const DEVICE_EVENTS = ["devices"] as const;

export function DevicePanel() {
  const { api, t, regional } = useApp();
  const token = api.token;
  const scope = useMemo(() => ({ api, token }), [api, token]);
  type Panel = ReturnType<typeof createDevicePanel>;
  const [data, setData] = useState<{ scope: typeof scope; snapshot: DeviceSnapshot | null; panel: Panel } | null>(null);
  const [selection, setSelection] = useState<{ panel: Panel; id: number } | null>(null);
  const [now, setNow] = useState(Date.now);
  const current = data?.scope === scope && api.isCurrentToken(token) ? data : null;
  const panel = current?.panel;
  const snapshot = current?.snapshot;
  const devices = snapshot?.devices;
  const selectedId = selection?.panel === panel ? selection?.id : null;

  useEffect(() => {
    if (!api.isCurrentToken(scope.token)) return;
    const instance = createDevicePanel(api, (snapshot) => {
      setNow(Date.now());
      setData({ scope, panel: instance, snapshot });
    });
    setData({ scope, panel: instance, snapshot: null });
    instance.refresh();
    return instance.close;
  }, [scope, api]);

  const refresh = useCallback(() => {
    setNow(Date.now());
    panel?.refresh();
  }, [panel]);

  const expiry = devices ? nextDeviceExpiry(devices, now) : null;
  useScreenRefresh(api, DEVICE_EVENTS, refresh, expiry === null ? 60_000 : 25_000);
  useEffect(() => {
    if (expiry === null) return;
    const timer = setTimeout(() => setNow(Date.now()), Math.max(0, expiry - Date.now()));
    return () => clearTimeout(timer);
  }, [expiry]);

  function labelLastSeen(device: LinkedDevice) {
    if (device.last_seen === null) return t("devNever");
    const date = new Date(device.last_seen);
    if (!Number.isFinite(date.getTime())) return t("devNever");
    return t("devLastSeen", { date: regional.dateTime(date) });
  }

  return (
    <View style={s.card}>
      <Text accessibilityRole="header" style={s.bold}>{t("devTitle")}</Text>
      {snapshot?.loadFailed && (
        <>
          <Text accessibilityLiveRegion="polite" style={s.muted}>{t("devLoadFailed")}</Text>
          <Button title={t("retry")} quiet onPress={refresh} />
        </>
      )}
      {snapshot?.revokeFailed && <Text accessibilityLiveRegion="polite" style={s.error}>{t("devRevokeFailed")}</Text>}
      {!devices && !snapshot?.loadFailed && <ActivityIndicator color={c.primary} accessibilityLabel={t("devLoading")} />}
      {devices?.length === 0 && <Text style={s.muted}>{t("devEmpty")}</Text>}
      {devices?.map((device) => {
        const online = !snapshot?.loadFailed && deviceOnline(device, now);
        const name = device.name || t("devUnnamed");
        const details = [device.os, device.version, labelLastSeen(device)].filter(Boolean).join(" · ");
        return (
          <View key={device.id} style={{ gap: 8 }}>
            <View style={s.row}>
              <View style={{ flex: 1 }}>
                <Text style={s.text}>{name}</Text>
                <Text style={s.muted}>{details}</Text>
              </View>
              <Tag label={t(online ? "devOnline" : snapshot?.loadFailed ? "devStatusUnknown" : "devOffline")} color={online ? c.success : c.muted} />
            </View>
            {selectedId === device.id ? (
              <>
                <Text accessibilityLiveRegion="polite" style={s.text}>{t("devConfirm", { name })}</Text>
                <View style={s.row}>
                  <Button title={t("cancel")} quiet onPress={() => setSelection(null)} />
                  <Button title={t("disconnect")} onPress={() => {
                    setSelection(null);
                    void panel?.revoke(device.id);
                  }} />
                </View>
              </>
            ) : (
              <Button title={t(snapshot?.pending === device.id ? "devDisconnecting" : "disconnect")} quiet
                disabled={snapshot?.pending != null}
                onPress={() => { if (panel) setSelection({ panel, id: device.id }); }} />
            )}
          </View>
        );
      })}
    </View>
  );
}
