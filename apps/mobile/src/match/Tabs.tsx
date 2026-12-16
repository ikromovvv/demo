/* The match page's other tabs: coach, economy, utility, videos. */
import { useState } from "react";
import { Text, View } from "react-native";
import { orEmpty, type BuyType, type Clip, type Economy, type MatchCoach, type MatchDetail, type Utility } from "../api";
import { Findings } from "../screens/Coach";
import { useAction } from "../kit";
import { Button, c, F, Page, s, Tag, useApp } from "../ui";
import { Watch } from "../video";

export function CoachTab({ id }: { id: number }) {
  const { api, t, lang } = useApp();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const act = useAction();
  return (
    <Page get={async () => ({ coach: await api.call<MatchCoach>(`/matches/${id}/coach`), ai: await api.call<{ enabled: boolean }>("/ai/usage").catch(() => ({ enabled: false })) })} deps={[api, id]} inline>
      {({ coach, ai }) => (
        <>
          <Findings items={coach.findings} />
          {ai.enabled && !text && <Button quiet disabled={busy} title={t(busy ? "thinking" : "explain")}
            onPress={() => { setBusy(true); act.run(async () => { setText((await api.call<{ text: string }>(`/ai/matches/${id}/explain`, { lang })).text); }, () => setBusy(false)); }} />}
          {act.note}
          {!!text && <View style={s.card}><Text style={s.text}>{text}</Text><Text style={s.muted}>{t("aiNote")}</Text></View>}
        </>
      )}
    </Page>
  );
}

const BUY: Record<BuyType, string> = { pistol: c.cyan, eco: c.error, force: c.warning, full: c.success };

export function EconomyTab({ id }: { id: number }) {
  const { api, t } = useApp();
  return (
    <Page get={() => api.call<Economy>(`/matches/${id}/economy`).catch(orEmpty({ rounds: [] } as unknown as Economy))} deps={[api, id]} inline>
      {(d) => d.rounds.length === 0 ? <Text style={s.muted}>{t("noEconomy")}</Text> : (
        <>
          {(["T", "CT"] as const).map((side) => (
            <View key={side} style={s.card}>
              <Text style={s.bold}>{side}</Text>
              {(["pistol", "eco", "force", "full"] as const).map((b) => (
                <View key={b} style={s.row}><Tag label={t(`buy.${b}`)} color={BUY[b]} /><Text style={s.mono}>{t("won", { w: d.record[side][b].won, n: d.record[side][b].rounds })}</Text></View>
              ))}
            </View>
          ))}
          <View style={s.card}>
            {d.rounds.map((r) => (
              <View key={r.round} style={[s.row, { borderTopWidth: 1, borderColor: c.line, paddingVertical: 6 }]}>
                <Text style={[s.mono, { width: 26, color: c.muted }]}>{r.round}</Text>
                {(["T", "CT"] as const).map((side) => (
                  <View key={side} style={{ flex: 1, flexDirection: "row", gap: 6, alignItems: "center" }}>
                    <Tag label={t(`buy.${r[side].type}`)} color={BUY[r[side].type]} />
                    <Text style={[s.mono, { fontFamily: r.winner === side ? F.monoB : F.mono, color: r.winner === side ? c.success : c.muted }]}>${r[side].equip}</Text>
                  </View>
                ))}
              </View>
            ))}
          </View>
        </>
      )}
    </Page>
  );
}

export function UtilityTab({ id }: { id: number }) {
  const { api, t } = useApp();
  return (
    <Page get={() => api.call<Utility>(`/matches/${id}/utility`).catch(orEmpty<Utility>({ players: [] }))} deps={[api, id]} inline>
      {(d) => d.players.length === 0 ? <Text style={s.muted}>{t("noUtility")}</Text> : (
        <>
          {d.players.map((p) => (
            <View key={p.steamid} style={s.card}>
              <Text style={s.bold}>{p.name}</Text>
              <Text style={s.muted}>{t("utilLine", { s: p.smokes, f: p.flashes, h: p.hes, m: p.fires })}</Text>
              <Text style={s.muted}>{t("utilLine2", { e: p.enemies_blinded, t: p.team_blinded, d: p.utility_damage })}</Text>
            </View>
          ))}
        </>
      )}
    </Page>
  );
}

export function VideoTab({ m }: { m: MatchDetail }) {
  const { api, t } = useApp();
  const me = m.mine?.steamid;
  const [round, setRound] = useState(m.highlights.find((h) => h.steamid === me)?.round_number ?? 1);
  const [done, setDone] = useState("");
  const act = useAction();
  return (
    <Page get={() => api.call<Clip[]>(`/matches/${m.id}/clips`)} deps={[api, m.id]} inline>
      {(clips, reload) => (
        <>
          {clips.length === 0 && <Text style={s.muted}>{t("noClips")}</Text>}
          {clips.map((clip) => (
            <View key={clip.id} style={s.card}>
              <View style={s.row}>
                <Text style={s.bold}>{clip.kind === "montage" ? "Montage" : t("round", { n: clip.round_number })} · {clip.player_name}</Text>
                <Tag label={t(`cl.${clip.status}`)} color={clip.status === "ready" ? c.success : clip.status === "failed" ? c.error : c.cyan} />
              </View>
              {!!clip.error && <Text style={s.error}>{clip.error}</Text>}
              {clip.url && <Watch url={clip.url} name={`clip-${clip.id}.mp4`} />}
            </View>
          ))}
          {me && (
            <View style={s.card}>
              <View style={s.row}>
                <Button quiet title="−" onPress={() => setRound(Math.max(1, round - 1))} />
                <Text style={s.bold}>{t("round", { n: round })}</Text>
                <Button quiet title="+" onPress={() => setRound(Math.min(m.rounds_played, round + 1))} />
              </View>
              <Button disabled={act.busy} title={t("record", { n: round })} onPress={() => act.run(() => api.call(`/matches/${m.id}/clips`, { kind: "round", steamid: me, round_number: round }), () => { setDone(t("queued")); reload(); })} />
              <Text style={s.muted}>{done || t("recordNote")}</Text>
              {act.note}
            </View>
          )}
        </>
      )}
    </Page>
  );
}
