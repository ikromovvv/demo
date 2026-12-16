import { FlatList, Pressable, RefreshControl, Text, View } from "react-native";
import { score, show } from "../logic";
import { c, Load, s, useApp } from "../ui";

export function Matches({ open }: { open: (id: number) => void }) {
  const { api, t } = useApp();
  return (
    <Load get={api.matches} deps={[api]}>
      {(data, reload) => (
        <FlatList data={data.results} keyExtractor={(m) => String(m.id)} contentContainerStyle={s.pad}
          refreshControl={<RefreshControl refreshing={false} onRefresh={reload} tintColor={c.primary} />}
          ListEmptyComponent={<Text style={s.muted}>{t("noMatches")}</Text>}
          renderItem={({ item: m }) => {
            const sc = score(m.teams, m.mine?.steamid);
            return (
              <Pressable accessibilityRole="button" onPress={() => open(m.id)} style={({ pressed }) => [s.card, pressed && { opacity: 0.7 }]}>
                <View style={s.row}>
                  <Text style={s.bold}>{m.map_name}</Text>
                  {sc && <Text style={[s.bold, sc.won === true && { color: c.good }, sc.won === false && { color: c.bad }]}>{sc.mine} : {sc.theirs}</Text>}
                </View>
                <View style={s.row}>
                  <Text style={s.muted}>{new Date(m.played_at ?? m.created_at).toLocaleDateString()}</Text>
                  {m.mine && <Text style={s.muted}>{m.mine.kills}/{m.mine.deaths}/{m.mine.assists} · {show(m.mine.rating, 2)}</Text>}
                </View>
              </Pressable>
            );
          }} />
      )}
    </Load>
  );
}
