import { ScrollView, Text, View } from "react-native";
import type { Agg } from "../api";
import { show } from "../logic";
import { Load, s, useApp } from "../ui";

const line = (a: Agg) => `K/D ${show(a.kd, 2)} · ADR ${show(a.adr)} · Rating ${show(a.rating, 2)} · KAST ${show(a.kast_pct)}% · HS ${show(a.hs_pct)}%`;

export function Analytics() {
  const { api, t } = useApp();
  return (
    <Load get={api.analytics} deps={[api]}>
      {(d) => !d.available ? <View style={s.center}><Text style={s.muted}>{t("noData")}</Text></View> : (
        <ScrollView contentContainerStyle={s.pad}>
          <View style={s.card}>
            <Text style={s.bold}>{t("career")} · {d.career.matches}</Text>
            <Text style={s.text}>{line(d.career)}</Text>
          </View>
          <Text style={s.bold}>{t("maps")}</Text>
          {d.maps.map((m) => (
            <View key={m.map} style={s.card}>
              <View style={s.row}><Text style={s.bold}>{m.map}</Text><Text style={s.muted}>{m.matches} · {show(m.win_rate)}% {t("winRate")}</Text></View>
              <Text style={s.muted}>{line(m)}</Text>
            </View>
          ))}
        </ScrollView>
      )}
    </Load>
  );
}
