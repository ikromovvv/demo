import { useLayoutEffect, useMemo, useState } from "react";
import { ActivityIndicator, Text, View } from "react-native";
import { Button, c, s, useApp } from "../ui";
import { connectedAppDate, connectedScopeLabel, createConnectedApps, type ConnectedAppsSnapshot } from "./connectedAppsState";

export function ConnectedAppsPanel({ refreshKey }: { refreshKey: object }) {
  const { api, t, regional } = useApp();
  const token = api.token;
  const scope = useMemo(() => ({ api, token }), [api, token]);
  type Panel = ReturnType<typeof createConnectedApps>;
  const [data, setData] = useState<{ scope: typeof scope; panel: Panel; snapshot: ConnectedAppsSnapshot | null } | null>(null);
  const [selection, setSelection] = useState<{ panel: Panel; id: number } | null>(null);
  const current = data?.scope === scope && api.isCurrentToken(token) ? data : null;
  const panel = current?.panel;
  const snapshot = current?.snapshot;

  useLayoutEffect(() => {
    if (!api.isCurrentToken(scope.token)) return;
    const instance = createConnectedApps(api, (snapshot) => setData({ scope, panel: instance, snapshot }));
    setData({ scope, panel: instance, snapshot: null });
    setSelection(null);
    return instance.close;
  }, [scope, api]);

  useLayoutEffect(() => { panel?.refresh(); }, [panel, refreshKey]);

  return (
    <View style={s.card}>
      <Text accessibilityRole="header" style={s.bold}>{t("apps")}</Text>
      {snapshot?.loadFailed && (
        <>
          <Text accessibilityRole="alert" style={s.error}>{t("appsLoadFailed")}</Text>
          <Button title={t("retry")} quiet disabled={snapshot.pending !== null} onPress={() => panel?.refresh()} />
        </>
      )}
      {snapshot?.revokeFailed && <Text accessibilityRole="alert" style={s.error}>{t("appsRevokeFailed")}</Text>}
      {!snapshot?.apps && !snapshot?.loadFailed && <ActivityIndicator color={c.primary} accessibilityLabel={t("appsLoading")} />}
      {snapshot?.apps?.length === 0 && !snapshot.loadFailed && <Text style={s.muted}>{t("noApps")}</Text>}
      {snapshot?.apps?.map((app) => {
        const name = app.name || t("appsUnnamed");
        const since = connectedAppDate(app.since);
        const lastUsed = connectedAppDate(app.last_used_at);
        const pending = snapshot.pending === app.app_id;
        const selected = selection?.panel === panel && selection?.id === app.app_id;
        const scopes = app.scopes?.map((scope) => connectedScopeLabel(scope, t)).join(" · ");
        return (
          <View key={app.app_id} style={{ gap: 6, borderTopWidth: 1, borderTopColor: c.line, paddingTop: 8 }}>
            <Text style={s.bold}>{name}</Text>
            <Text style={s.muted}>{t("appsDeveloper", { name: app.developer || t("appsUnknown") })}</Text>
            <Text style={s.text}>{t("appsScopes", { scopes: scopes || t("appsUnknown") })}</Text>
            <Text style={s.muted}>{t("appsSince", { date: since ? regional.dateTime(since) : t("appsUnknown") })}</Text>
            <Text style={s.muted}>{t("appsLastUsed", {
              date: lastUsed ? regional.dateTime(lastUsed) : t(app.last_used_at === null ? "appsNever" : "appsUnknown"),
            })}</Text>
            {selected ? (
              <>
                <Text accessibilityLiveRegion="polite" style={s.text}>{t("appsConfirm", { name })}</Text>
                <View style={[s.row, { flexWrap: "wrap" }]}>
                  <Button title={t("cancel")} quiet onPress={() => setSelection(null)} />
                  <Button title={t("disconnect")} disabled={snapshot.pending !== null} onPress={() => {
                    setSelection(null);
                    void panel?.revoke(app.app_id);
                  }} />
                </View>
              </>
            ) : (
              <Button title={t(pending ? "devDisconnecting" : "disconnect")} quiet disabled={snapshot.pending !== null}
                onPress={() => { if (panel) setSelection({ panel, id: app.app_id }); }} />
            )}
          </View>
        );
      })}
    </View>
  );
}
