import { ScrollView, Text, View } from "react-native";
import { notifKey } from "../i18n";
import { Button, c, Load, s, useApp } from "../ui";

export function Alerts() {
  const { api, t } = useApp();
  return (
    <Load get={api.notifications} deps={[api]}>
      {(d, reload) => (
        <ScrollView contentContainerStyle={s.pad}>
          {d.unread > 0 && <Button quiet title={t("readAll")} onPress={() => { api.readAll().then(reload).catch(() => {}); }} />}
          {d.results.length === 0 && <Text style={s.muted}>{t("noAlerts")}</Text>}
          {d.results.map((n) => (
            <View key={n.id} style={[s.card, !n.read && { borderColor: c.primary }]}>
              <Text style={s.text}>{t(notifKey(n.kind))}</Text>
              <Text style={s.muted}>{new Date(n.created_at).toLocaleString()}</Text>
            </View>
          ))}
        </ScrollView>
      )}
    </Load>
  );
}
