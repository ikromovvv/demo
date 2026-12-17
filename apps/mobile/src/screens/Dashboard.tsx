import { Crosshair, Flame, Layers, Trophy } from "lucide-react-native";
import { Text, View } from "react-native";
import { show, type PlayerNumbers } from "../logic";
import { Hero } from "../parts";
import { Profile } from "../radar";
import { Button, c, Glow, LogoMark, Page, s, Stat, useApp } from "../ui";

const LIVE = ["demos"] as const;

export function Dashboard() {
  const { api, me, t, openMatch } = useApp();
  const get = async (signal: AbortSignal) => {
    const token = api.token;
    const [{ results }, stats] = await Promise.all([api.matches(signal), api.myStats(signal).catch(() => null)]);
    if (!api.isCurrentToken(token, signal)) throw new Error("Session ended");
    const newest = [...results].sort((a, b) => +new Date(b.played_at ?? b.created_at) - +new Date(a.played_at ?? a.created_at))[0];
    return { latest: newest ? await api.match(newest.id, signal) : null, stats: stats?.available ? stats : null };
  };
  return (
    <Page get={get} deps={[api]} live={LIVE} every={() => 60_000}>
      {({ latest, stats }) => {
        const own = latest?.highlights.filter((h) => h.steamid === latest.mine?.steamid && !["entry_frag", "round_winner"].includes(h.type)) ?? [];
        return (
          <>
            <Glow>
              <View style={{ position: "absolute", right: -18, top: 6, opacity: 0.35, transform: [{ rotate: "-8deg" }] }}><LogoMark size={120} /></View>
              <Text style={[s.h1, { paddingRight: 70 }]}>{t("welcome", { name: me.faceit_nickname || me.username })} 👋</Text>
              <Text style={[s.muted, { paddingRight: 70 }]}>{t("welcomeLead")}</Text>
            </Glow>
            {!latest ? <View style={s.card}><Text style={s.muted}>{t("noMatches")}</Text></View> : (
              <>
                <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 12 }}>
                  <Stat icon={<Trophy size={20} color={c.success} />} color={c.success} value={show(stats?.avg_rating, 2)} label={t("rating")} />
                  <Stat icon={<Crosshair size={20} color={c.primary} />} color={c.primary} value={show(stats?.kd, 2)} label={t("kd")} />
                  <Stat icon={<Flame size={20} color={c.cyan} />} color={c.cyan} value={show(stats?.adr, 1)} label="ADR" />
                  <Stat icon={<Layers size={20} color={c.warning} />} color={c.warning} value={stats?.kast_pct == null ? "–" : `${show(stats.kast_pct)}%`} label="KAST" />
                </View>
                <Text style={s.h2}>{t("latest")}</Text>
                <Hero m={latest} />
                <Button title={t("full")} onPress={() => openMatch(latest.id)} />
                {(() => {
                  const numbers = latest.players as unknown as (PlayerNumbers & { steamid: string })[];
                  const player = numbers.find((x) => x.steamid === latest.mine?.steamid);
                  return player ? <Profile player={player} lobby={numbers} /> : null;
                })()}
                {own.length > 0 && (
                  <View style={s.card}>
                    <Text style={s.bold}>{t("yourHl")}</Text>
                    {own.slice(0, 5).map((h, i) => <Text key={i} style={s.text}>{t("round", { n: h.round_number })} · {h.label}</Text>)}
                  </View>
                )}
              </>
            )}
          </>
        );
      }}
    </Page>
  );
}
