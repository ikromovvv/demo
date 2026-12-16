import { Text, View } from "react-native";
import { show } from "../logic";
import { p } from "../parts";
import { c, F, Glow, Page, s, Tag, useApp } from "../ui";

export function Leaderboard() {
  const { api, t } = useApp();
  return (
    <Page get={api.leaderboard} deps={[api]}>
      {(d) => (
        <>
          <Text style={s.h1}>{t("leaderboard")}</Text>
          <Text style={s.muted}>{t("lbRule", { n: d.min_matches })}</Text>
          {d.me && (
            <Glow>
              <Text style={s.bold}>{t("lbYou")}</Text>
              <Text style={s.muted}>{t("lbCounted", { n: d.me.matches })}</Text>
              {d.me.needs > 0 && <Text style={[s.muted, { color: c.warning }]}>{t("lbNeeds", { n: d.me.needs })}</Text>}
            </Glow>
          )}
          <View style={p.list}>
            {d.results.length === 0 && <Text style={[s.muted, { padding: 16, textAlign: "center" }]}>{t("lbEmpty")}</Text>}
            {d.results.map((r) => (
              <View key={r.user} style={[p.row, r.me && { backgroundColor: "rgba(133,92,255,0.12)" }]}>
                <Text style={[s.mono, { width: 26, color: c.muted }]}>{r.rank}</Text>
                <View style={{ flex: 1, gap: 2 }}>
                  <View style={{ flexDirection: "row", gap: 6, alignItems: "center" }}><Text style={s.bold} numberOfLines={1}>{r.user}</Text>{r.me && <Tag label={t("you").toUpperCase()} color={c.cyan} />}</View>
                  <Text style={[s.mono, { color: c.muted, fontSize: 11 }]}>K/D {show(r.kd, 2)} · ADR {show(r.adr, 1)} · {r.matches}</Text>
                </View>
                <Text style={[s.mono, { fontFamily: F.monoB, fontSize: 16 }]}>{show(r.rating, 2)}</Text>
              </View>
            ))}
          </View>
        </>
      )}
    </Page>
  );
}
