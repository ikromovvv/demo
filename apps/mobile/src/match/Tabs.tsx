/* The match page's other tabs: coach, economy, utility, videos. */
import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";
import { orEmpty, type BuyType, type Clip, type Economy, type MatchCoach, type MatchDetail, type Utility } from "../api";
import { Findings } from "../screens/Coach";
import { Link, useAction } from "../kit";
import { Button, c, F, Page, s, Tag, useApp } from "../ui";
import { Watch } from "../video";
import { Montage } from "./Montage";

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

export function VideoTab({ m, openMontage }: { m: MatchDetail; openMontage: boolean }) {
  const { api } = useApp();
  return (
    <Page get={() => api.clips(m.id)} deps={[api, m.id]} inline>
      {(clips) => <MatchVideos key={m.id} m={m} loaded={clips} openMontage={openMontage} />}
    </Page>
  );
}

function MatchVideos({ m, loaded, openMontage }: { m: MatchDetail; loaded: Clip[]; openMontage: boolean }) {
  const { api, t } = useApp();
  const act = useAction();
  const me = m.mine?.steamid;
  const [clips, setClips] = useState(loaded);
  const revision = useRef(0);
  const tracking = clips.some((clip) => clip.status === "queued" || clip.status === "rendering");

  useEffect(() => {
    let request: AbortController | null = null;
    const interval = setInterval(() => {
      if (request) return;
      const current = new AbortController();
      const before = revision.current;
      request = current;
      const timeout = setTimeout(() => current.abort(), 5_000);
      api.clips(m.id, current.signal).then((latest) => {
        if (!current.signal.aborted && revision.current === before) setClips(latest);
      }).catch(() => {}).finally(() => {
        clearTimeout(timeout);
        request = null;
      });
    }, tracking ? 4_000 : 15_000);
    return () => { clearInterval(interval); request?.abort(); };
  }, [api, m.id, tracking]);

  const acceptClip = (clip: Clip) => {
    revision.current += 1;
    setClips((current) => [clip, ...current.filter(({ id }) => id !== clip.id)]);
  };
  const rounds = new Map<number, string[]>();
  for (const h of m.highlights) if (h.steamid === me) rounds.set(h.round_number, [...(rounds.get(h.round_number) ?? []), h.label]);
  const moment = (round: number) => clips.filter((x) => x.kind === "moment" && x.steamid === me && x.round_number === round)
    .sort((a, b) => Number(b.status === "ready") - Number(a.status === "ready") || b.id - a.id)[0];
  const montages = clips.filter((clip) => clip.kind === "montage");
  const others = clips.filter((x) => x.kind !== "montage" && !(x.kind === "moment" && x.steamid === me && rounds.has(x.round_number)));
  const list = [...rounds].sort((a, b) => Number(!!moment(b[0])?.url) - Number(!!moment(a[0])?.url) || a[0] - b[0]);

  return (
    <>
      <Montage match={m} clips={clips} onQueued={acceptClip} initiallyOpen={openMontage} />
      {montages.length > 0 && <Text accessibilityRole="header" style={s.h2}>{t("m.videos")}</Text>}
      {montages.map((clip) => <VideoCard key={clip.id} matchId={m.id} clip={clip} />)}
      {list.length > 0 && <Text style={s.h2}>{t("moments")}</Text>}
      {list.map(([round, labels]) => {
        const clip = moment(round);
        return (
          <View key={round} style={s.card}>
            <View style={s.row}>
              <Text style={[s.bold, { flex: 1 }]}>{t("round", { n: round })} · {labels.join(", ")}</Text>
              {clip && clip.status !== "ready" && <Tag label={t(`cl.${clip.status}`)} color={clip.status === "failed" ? c.error : c.cyan} />}
            </View>
            {clip?.status === "ready" && clip.url ? <Watch url={clip.url} matchId={m.id} clipId={clip.id} portrait={clip.options?.format === "9:16"} />
              : (!clip || clip.status === "failed") && <Link title={t("record")} onPress={() => act.run(async () => {
                acceptClip(await api.call<Clip>(`/matches/${m.id}/clips`, { kind: "moment", steamid: me, round_number: round }));
              })} />}
          </View>
        );
      })}
      {act.note}
      {clips.length === 0 && <Text style={s.muted}>{t("noClips")}</Text>}
      <Text style={s.muted}>{t("recordNote")}</Text>
      {others.map((clip) => <VideoCard key={clip.id} matchId={m.id} clip={clip} />)}
    </>
  );
}

function VideoCard({ clip, matchId }: { clip: Clip; matchId: number }) {
  const { t } = useApp();
  const template = clip.options?.template;
  const montage = clip.kind === "montage";
  const title = montage ? t("m.title") : t("round", { n: clip.round_number });
  const color = clip.status === "ready" ? c.success : clip.status === "failed" ? c.error : c.cyan;
  return (
    <View style={s.card}>
      <View style={s.row}>
        <Text style={[s.bold, { flex: 1 }]}>{title} · {clip.player_name}</Text>
        <View accessibilityLiveRegion="polite"><Tag label={t(`cl.${clip.status}`)} color={color} /></View>
      </View>
      {montage && (
        <Text style={s.muted}>{t(`m.template.${template === "pulse" || template === "cinema" || template === "hype" ? template : "classic"}`)} · {t("m.roundCount", { n: clip.rounds.length })}</Text>
      )}
      {!!clip.error && <Text style={s.error}>{clip.error}</Text>}
      {clip.status === "ready" && clip.url && <Watch url={clip.url} matchId={matchId} clipId={clip.id} portrait={clip.options?.format === "9:16"} />}
    </View>
  );
}
