import { Pressable, Text, View } from "react-native";
import { notifKey } from "../i18n";
import { Button, c, Page, s, useApp } from "../ui";

const LIVE = ["notifications"] as const;

export function Alerts() {
  const { api, t, openMatch, regional } = useApp();
  return (
    <Page get={api.notifications} deps={[api]} live={LIVE} every={() => 60_000}>
      {(d, reload) => (
        <>
          <View style={s.row}><Text style={s.h1}>{t("alerts")}</Text>{d.unread > 0 && <Button quiet title={t("readAll")} onPress={() => { api.readAll().then(reload).catch(() => {}); }} />}</View>
          {d.results.length === 0 && <Text style={s.muted}>{t("noAlerts")}</Text>}
          {d.results.map((n) => {
            const match = /^\/matches\/(\d+)$/.exec(n.url ?? "");
            return (
              <Pressable key={n.id} disabled={!match} onPress={() => match && openMatch(Number(match[1]))} style={[s.card, !n.read && { borderColor: c.primary }]}>
                <Text style={s.text}>{t(notifKey(n.kind))}</Text>
                <Text style={s.muted}>{regional.dateTime(n.created_at)}</Text>
              </Pressable>
            );
          })}
        </>
      )}
    </Page>
  );
}
