import { ScrollView, Text, View } from "react-native";
import { adr, board, score, show } from "../logic";
import { Button, c, Load, s, useApp } from "../ui";

export function Match({ id, back }: { id: number; back: () => void }) {
  const { api, t } = useApp();
  return (
    <Load get={() => api.match(id)} deps={[api, id]}>
      {(m) => {
        const mine = m.mine?.steamid;
        const sc = score(m.teams, mine);
        const own = m.highlights.filter((h) => h.steamid === mine);
        return (
          <ScrollView contentContainerStyle={s.pad}>
            <Button quiet title={`← ${t("back")}`} onPress={back} />
            <Text style={s.title}>{m.map_name}{sc ? `  ${sc.mine} : ${sc.theirs}` : ""}</Text>
            {sc && sc.won !== null && <Text style={{ color: sc.won ? c.good : c.bad, fontWeight: "700" }}>{t(sc.won ? "win" : "loss")}</Text>}
            {board(m.teams, m.players).map(({ team, rows }) => (
              <View key={team.name} style={s.card}>
                <View style={s.row}>
                  <Text style={[s.bold, { flex: 1 }]} numberOfLines={1}>{team.name}</Text>
                  {["K", "D", "A", "ADR"].map((h) => <Text key={h} style={[s.num, { color: c.muted }]}>{h}</Text>)}
                </View>
                {rows.map((p) => (
                  <View key={p.steamid} style={s.row}>
                    <Text style={[s.text, { flex: 1 }, p.steamid === mine && { color: c.primary, fontWeight: "700" }]} numberOfLines={1}>{p.name}</Text>
                    <Text style={s.num}>{p.kills}</Text><Text style={s.num}>{p.deaths}</Text><Text style={s.num}>{p.assists}</Text><Text style={s.num}>{show(adr(p))}</Text>
                  </View>
                ))}
              </View>
            ))}
            {own.length > 0 && (
              <View style={s.card}>
                <Text style={s.bold}>{t("highlights")}</Text>
                {own.map((h, i) => <Text key={i} style={s.text}>{t("round", { n: h.round_number })} · {h.label}</Text>)}
              </View>
            )}
          </ScrollView>
        );
      }}
    </Load>
  );
}
