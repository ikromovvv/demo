import { ArrowLeft, Clapperboard, Play } from "lucide-react-native";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { adr, board, show } from "../logic";
import { IntegrityPanel } from "../match/IntegrityPanel";
import { Replay } from "../match/Replay";
import { CoachTab, EconomyTab, UtilityTab, VideoTab } from "../match/Tabs";
import { Hero, teamName } from "../parts";
import { Button, c, F, Page, Pills, s, useApp } from "../ui";

export function Match({ id, back }: { id: number; back: () => void }) {
  const { api, t } = useApp();
  const [tab, setTab] = useState<"board" | "replay" | "coach" | "economy" | "utility" | "video">("board");
  const [openMontage, setOpenMontage] = useState(false);
  return (
    <Page get={() => api.match(id)} deps={[api, id]}>
      {(m) => {
        const mine = m.mine?.steamid;
        const own = m.highlights.filter((h) => h.steamid === mine);
        return (
          <>
            <Button quiet title={t("back")} onPress={back} icon={<ArrowLeft size={16} color={c.ink} />} />
            <Hero m={m} />
            {mine && <IntegrityPanel matchId={id} />}
            <Pills value={tab} onChange={(next) => { setOpenMontage(false); setTab(next); }} items={(["board", "replay", "coach", "economy", "utility", "video"] as const).map((k) => ({ id: k, label: t(`t.${k}`) }))} />
            {tab === "replay" && <Replay matchId={id} rounds={m.rounds_played} me={mine} />}
            {tab === "coach" && <CoachTab id={id} />}
            {tab === "economy" && <EconomyTab id={id} />}
            {tab === "utility" && <UtilityTab id={id} />}
            {tab === "video" && <VideoTab m={m} openMontage={openMontage} />}
            {tab === "board" && (<>
            {board(m.teams, m.players).map(({ team, rows }) => (
              <View key={team.name} style={s.card}>
                <View style={s.row}>
                  <Text style={[s.bold, { flex: 1 }]} numberOfLines={1}>{teamName(team.name, t)}</Text>
                  {["K", "D", "A", "ADR"].map((h) => <Text key={h} style={[q.num, { color: c.muted }]}>{h}</Text>)}
                </View>
                {rows.map((p) => (
                  <View key={p.steamid} style={[s.row, q.line, p.steamid === mine && q.me]}>
                    <Text style={[s.text, { flex: 1 }, p.steamid === mine && { color: c.primary, fontFamily: F.b }]} numberOfLines={1}>{p.name}</Text>
                    <Text style={[q.num, { fontFamily: F.monoB }]}>{p.kills}</Text><Text style={q.num}>{p.deaths}</Text><Text style={q.num}>{p.assists}</Text><Text style={q.num}>{show(adr(p))}</Text>
                  </View>
                ))}
              </View>
            ))}
            <View style={s.card}>
              <Text style={s.bold}>{t("yourHl")}</Text>
              {own.length === 0 && <Text style={s.muted}>{t("noHl")}</Text>}
              {own.length > 0 && <Button quiet title={t("m.open")} onPress={() => { setOpenMontage(true); setTab("video"); }} icon={<Clapperboard size={16} color={c.cyan} />} />}
              {own.map((h, i) => (
                <Pressable key={i} accessibilityRole="button" onPress={() => { setOpenMontage(false); setTab("video"); }} style={[s.row, q.line, { justifyContent: "flex-start" }]}>
                  <Text style={q.badge}>R{h.round_number}</Text><Text style={[s.text, { flex: 1 }]}>{h.label}</Text>
                  <Play size={14} color={c.primary} />
                </Pressable>
              ))}
            </View>
            </>)}
          </>
        );
      }}
    </Page>
  );
}

const q = StyleSheet.create({
  num: { color: c.ink, fontSize: 13, fontFamily: F.mono, width: 36, textAlign: "right" },
  line: { borderTopWidth: 1, borderColor: c.line, paddingVertical: 7 },
  me: { backgroundColor: "rgba(133,92,255,0.12)", marginHorizontal: -14, paddingHorizontal: 14 },
  badge: { color: c.muted, backgroundColor: c.elevated, borderRadius: 6, paddingHorizontal: 7, paddingVertical: 2, fontSize: 11, fontFamily: F.mono, overflow: "hidden" },
});
