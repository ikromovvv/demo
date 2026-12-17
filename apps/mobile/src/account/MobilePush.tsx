import Constants, { ExecutionEnvironment } from "expo-constants";
import { useEffect, useRef, useState } from "react";
import { Linking, Platform, Text, View } from "react-native";
import { ApiError } from "../api";
import { MOBILE_PUSH_CHANNEL, MOBILE_PUSH_PATH, prepareNativePush, pushProjectId, pushStatus, type PushStatus } from "../mobilePush";
import { Button, s, useApp } from "../ui";
import type { Key } from "../i18n";

function errorLabel(error: unknown): Key {
  if (error instanceof ApiError) {
    if (error.code === "device_limit") return "pushDeviceLimit";
    if (error.code === "push_off" || [403, 404, 405].includes(error.status)) return "pushUnavailable";
  }
  return "pushFailed";
}

export function MobilePush() {
  const { api, t } = useApp();
  const native = (Platform.OS === "android" || Platform.OS === "ios")
    && Constants.executionEnvironment !== ExecutionEnvironment.StoreClient;
  const projectId = pushProjectId(Constants.easConfig?.projectId, Constants.expoConfig?.extra?.eas?.projectId);
  const token = api.token;
  const [status, setStatus] = useState<PushStatus | null>(null);
  const [error, setError] = useState<Key | null>(null);
  const [loading, setLoading] = useState(native);
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const session = useRef<AbortController | null>(null);
  const pending = useRef(false);

  useEffect(() => {
    if (!native || !token) return;
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && api.token === token;
    session.current = controller;
    pending.current = false;
    setBusy(false);
    setStatus(null);
    setError(null);
    setLoading(true);
    api.call<unknown>(MOBILE_PUSH_PATH, undefined, "GET", controller.signal)
      .then((result) => { if (current()) setStatus(pushStatus(result)); })
      .catch((failure) => { if (current()) setError(errorLabel(failure)); })
      .finally(() => { if (current()) setLoading(false); });
    return () => controller.abort();
  }, [api, token, native, attempt]);

  async function change(enable: boolean) {
    const controller = session.current;
    if (!controller || pending.current || !status || (enable && (!status.enabled || !projectId))) return;
    const current = () => !controller.signal.aborted && api.token === token && !!token;
    if (!current()) return;
    pending.current = true;
    setBusy(true);
    setError(null);
    try {
      let body: { token: string } | undefined;
      if (enable && projectId) {
        const notifications = await import("expo-notifications");
        const result = await prepareNativePush({
          setupChannel: async () => {
            if (Platform.OS === "android") {
              await notifications.setNotificationChannelAsync(MOBILE_PUSH_CHANNEL, {
                name: "DemoLens", importance: notifications.AndroidImportance.DEFAULT,
              });
            }
          },
          readPermission: notifications.getPermissionsAsync,
          askPermission: notifications.requestPermissionsAsync,
          getToken: async () => (await notifications.getExpoPushTokenAsync({ projectId })).data,
          provisionalIos: notifications.IosAuthorizationStatus.PROVISIONAL,
          isCurrent: current,
        });
        if (result.state === "cancelled") return;
        if (result.state === "denied") {
          setError(result.canAskAgain ? "pushDenied" : "pushSystemDenied");
          return;
        }
        body = { token: result.token };
      }
      if (!current()) return;
      const result = await api.call<unknown>(MOBILE_PUSH_PATH, body, enable ? "POST" : "DELETE", controller.signal);
      if (current()) setStatus(pushStatus(result));
    } catch (failure) {
      if (current()) setError(errorLabel(failure));
    } finally {
      if (current()) {
        pending.current = false;
        setBusy(false);
      }
    }
  }

  const message = !native ? "pushUnsupported" : loading ? "pushLoading"
    : error ?? (!status?.enabled ? "pushUnavailable"
      : status.subscribed ? "pushOn" : !projectId ? "pushUnconfigured" : "pushOff");

  return (
    <View style={{ gap: 6 }}>
      <Text style={s.bold}>{t("pushTitle")}</Text>
      <Text style={s.muted} accessibilityLiveRegion="polite">{t(busy ? "pushLoading" : message)}</Text>
      {status?.subscribed
        ? <Button quiet title={t("pushDisable")} disabled={busy} onPress={() => void change(false)} />
        : status?.enabled && projectId && <Button quiet title={t("pushEnable")} disabled={busy} onPress={() => void change(true)} />}
      {error === "pushSystemDenied" && (
        <Button quiet title={t("pushOpenSettings")} onPress={() => {
          void Linking.openSettings().catch(() => setError("pushFailed"));
        }} />
      )}
      {!status && !loading && error === "pushFailed" && (
        <Button quiet title={t("retry")} onPress={() => setAttempt((value) => value + 1)} />
      )}
    </View>
  );
}
