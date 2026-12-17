/* Match pieces shared by the dashboard, the list and the match page. */
import { ChevronRight } from "lucide-react-native";
import { Pressable, StyleSheet, Text, View } from "react-native";
import type { MatchListItem } from "./api";
import { mapLabel, score, show } from "./logic";
import { c, F, MapBackdrop, s, Tag, useApp } from "./ui";

const CHIP: Record<string, [string, string]> = { ace: ["ACE", c.warning], "4k": ["4K", c.primary], clutch: ["CLUTCH", c.cyan], "3k": ["3K", c.primary] };

export function teamName(name: string, t: ReturnType<typeof useApp>["t"]): string {
  return name.startsWith("team_") ? t("team", { name: name.slice(5) }) : name;
}

export function MatchRow({ m, onPress }: { m: MatchListItem; onPress: () => void }) {
  const { regional } = useApp();
  const sc = score(m.teams, m.mine?.steamid);
  const color = sc?.won === true ? c.success : sc?.won === false ? c.error : c.muted;
  const chips = Object.entries(m.top_highlights ?? {}).filter(([k, n]) => n > 0 && CHIP[k]).slice(0, 2);
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => [p.row, pressed && { backgroundColor: c.elevated }]}>
      <View style={[p.stripe, { backgroundColor: sc?.won == null ? c.line : color }]} />
      <View style={p.thumb}><MapBackdrop map={m.map_name} /></View>
      <View style={{ flex: 1, gap: 4 }}>
        <Text numberOfLines={1} style={[s.bold, { fontSize: 16 }]}>{mapLabel(m.map_name)}</Text>
        <Text numberOfLines={1} style={s.muted}>
          {regional.time(m.played_at ?? m.created_at)}{m.mine ? `  ·  ${m.mine.kills}/${m.mine.deaths}/${m.mine.assists}` : ""}
        </Text>
        {(m.demo?.source === "faceit" || chips.length > 0) && (
          <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
            {m.demo?.source === "faceit" && <Tag label="FACEIT" color={c.primary} />}
            {chips.map(([k, n]) => <Tag key={k} label={`${CHIP[k][0]}×${n}`} color={CHIP[k][1]} />)}
          </View>
        )}
      </View>
      <View style={{ alignItems: "flex-end", gap: 5, minWidth: 64 }}>
        {sc && <Text numberOfLines={1} style={[s.mono, { color, fontFamily: F.monoB, fontSize: 18 }]}>{sc.mine}–{sc.theirs}</Text>}
        {m.mine?.rating != null && (
          <View style={{ width: 64, gap: 3 }}>
            <Text style={[s.mono, { color: c.muted, fontSize: 11, textAlign: "right" }]}>{show(m.mine.rating, 2)}</Text>
            <View style={p.track}><View style={[p.fill, { width: `${Math.min(100, (m.mine.rating / 2) * 100)}%` }]} /></View>
          </View>
        )}
      </View>
      <ChevronRight size={16} color={c.muted} />
    </Pressable>
  );
}

/** The big score banner of the match page and the dashboard. */
export function Hero({ m }: { m: MatchListItem }) {
  const { t } = useApp();
  const sc = score(m.teams, m.mine?.steamid);
  const mineIndex = m.teams.findIndex((x) => !!m.mine && x.players.includes(m.mine.steamid));
  const [mine, theirs] = mineIndex === 1 ? [m.teams[1], m.teams[0]] : [m.teams[0], m.teams[1]];
  const known = mineIndex >= 0;
  return (
    <View style={p.hero}>
      <MapBackdrop map={m.map_name} />
      <View style={{ padding: 16, gap: 14 }}>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
          <Text style={[p.chip, { color: c.ink, fontFamily: F.b }]}>{mapLabel(m.map_name).toUpperCase()}</Text>
          <Text style={p.chip}>{t("rounds", { n: m.rounds_played })}</Text>
          <Text style={[p.chip, m.verification === "verified" && { color: c.success }]}>{t(m.verification)}</Text>
        </View>
        {sc && mine && theirs && (
          <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
            <View style={{ flex: 1, alignItems: "flex-end", gap: 4 }}>
              {known && <Tag label={t("you").toUpperCase()} color={c.cyan} />}
              <Text style={p.team} numberOfLines={2}>{teamName(mine.name, t)}</Text>
            </View>
            <View style={{ flexDirection: "row", alignItems: "baseline", gap: 8 }}>
              <Text style={[p.big, { color: sc.won === true ? c.success : sc.won === false ? c.error : c.ink }]}>{sc.mine}</Text>
              <Text style={s.muted}>{t("vs")}</Text>
              <Text style={p.big}>{sc.theirs}</Text>
            </View>
            <View style={{ flex: 1, gap: 4, alignItems: "flex-start" }}>
              {known && <Tag label={t("opponent").toUpperCase()} color={c.muted} />}
              <Text style={[p.team, { textAlign: "left" }]} numberOfLines={2}>{teamName(theirs.name, t)}</Text>
            </View>
          </View>
        )}
        {sc && sc.won !== null && <View style={{ alignItems: "center" }}><Tag label={t(sc.won ? "win" : "loss").toUpperCase()} color={sc.won ? c.success : c.error} /></View>}
      </View>
    </View>
  );
}

export const p = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 12, paddingRight: 10, paddingLeft: 14, borderBottomWidth: 1, borderColor: c.line },
  stripe: { position: "absolute", left: 0, top: 0, bottom: 0, width: 4 },
  thumb: { width: 42, height: 42, borderRadius: 12, overflow: "hidden", borderWidth: 1, borderColor: c.line },
  track: { height: 4, borderRadius: 2, backgroundColor: c.line, overflow: "hidden" },
  fill: { height: 4, backgroundColor: c.primary },
  list: { backgroundColor: c.surface, borderRadius: 16, borderWidth: 1, borderColor: c.line, overflow: "hidden" },
  hero: { borderRadius: 24, borderWidth: 1, borderColor: c.line, overflow: "hidden" },
  chip: { backgroundColor: "rgba(0,0,0,0.4)", color: c.muted, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4, fontSize: 11, fontFamily: F.s, overflow: "hidden" },
  team: { color: c.ink, fontSize: 14, fontFamily: F.x, textAlign: "right" },
  big: { color: c.ink, fontSize: 40, fontFamily: F.monoB },
});
