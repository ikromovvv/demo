/* The match page's other tabs: coach, economy, utility, videos. */
import { useState, type ReactNode } from "react";
import { Text, View } from "react-native";
import { orEmpty, type BuyType, type Clip, type Economy, type MatchCoach, type MatchDetail, type Utility } from "../api";
import { Findings } from "../screens/Coach";
import { Link, useAction } from "../kit";
import { Button, c, F, Page, s, Tag, useApp } from "../ui";
import { day, mapLabel, score, weaponName } from "../logic";
import { RecordDialog } from "../recordDialog";
import { ClipCard } from "../video";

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
  const [asking, setAsking] = useState<{ kind: Clip["kind"]; round: number; clip?: Clip } | null>(null); // whose recording options are being chosen
  return (
    <Page get={() => api.call<Clip[]>(`/matches/${m.id}/clips`)} deps={[api, m.id]} inline
      every={(clips) => (clips.some((x) => x.status === "queued" || x.status === "rendering") ? 4000 : 15000)}>
      {(clips, reload) => {
        // My bright moments, one row per round: watch the video if there is one, otherwise queue it.
        const rounds = new Map<number, string[]>();
        for (const h of m.highlights) if (h.steamid === me) rounds.set(h.round_number, [...(rounds.get(h.round_number) ?? []), h.label]);
        const moment = (round: number) => clips.filter((x) => x.kind === "moment" && x.steamid === me && x.round_number === round && x.status === "ready")
          .sort((a, b) => b.id - a.id)[0];
        const others = clips.filter((x) => !(x.kind === "moment" && x.steamid === me && rounds.has(x.round_number)));
        // rounds that already have a video come first
        // new and recorded ones first, newest on top
        const list = [...rounds].sort((a, b) => Number(!!moment(b[0])?.url) - Number(!!moment(a[0])?.url)
          || (moment(b[0])?.finished_at ?? "").localeCompare(moment(a[0])?.finished_at ?? "") || a[0] - b[0]);
        const result = score(m.teams, me);
        const version = (clip: Clip) => [clip.options.weapon ? weaponName(clip.options.weapon) : "", clip.options.format, clip.options.quality, clip.options.victim_pov ? t("povTag") : ""].filter(Boolean).join(" · ");
        const edit = (clip: Clip) => <Link title={t("again")} onPress={() => setAsking({ kind: clip.kind, round: clip.round_number, clip })} />;
        const card = (clip: Clip, title: string, tag: string, children?: ReactNode) => (
          <ClipCard key={`clip-${clip.id}`} id={clip.id} url={clip.url!} poster={clip.poster} seconds={clip.duration_s} readyAt={clip.finished_at} title={title} tag={tag}
            score={result ? [result.mine, result.theirs] : null} map={mapLabel(m.map_name)} date={day(m.played_at ?? m.created_at)}>{children}</ClipCard>
        );
        return (
        <>
          {list.length > 0 && <Text style={s.h2}>{t("moments")}</Text>}
          {list.map(([round, labels]) => {
            const mineHere = clips.filter((x) => x.kind === "moment" && x.steamid === me && x.round_number === round);
            const ready = mineHere.filter((x) => x.status === "ready" && x.url).sort((a, b) => b.id - a.id); // every version of it
            const waiting = mineHere.find((x) => x.status === "queued" || x.status === "rendering");
            const badge = waiting && <View style={{ flexDirection: "row" }}><Tag label={`${t(`cl.${waiting.status}`)} · ${waiting.options.format ?? ""}`} color={c.cyan} /></View>;
            if (ready.length) return ready.map((clip, i) => card(clip, `${m.map_name} · ${t("round", { n: round })}`, `${labels.join(", ")} · ${version(clip)}`, (
              <>{i === 0 && badge}{edit(clip)}</>
            )));
            return (
              <View key={`round-${round}`} style={s.card}>
                <View style={s.row}>
                  <Text style={[s.bold, { flex: 1 }]}>{t("round", { n: round })} · {labels.join(", ")}</Text>
                  {!waiting && mineHere.some((x) => x.status === "failed") && <Tag label={t("cl.failed")} color={c.error} />}
                </View>
                {badge || <Link title={t("record")} onPress={() => setAsking({ kind: "moment", round })} />}
              </View>
            );
          })}
          {asking && (
            <RecordDialog kind={asking.kind} initial={asking.clip?.options} close={() => setAsking(null)} done={() => { setAsking(null); reload(); }}
              title={`${m.map_name} · ${asking.kind === "montage" ? "montage" : t("round", { n: asking.round })}`}
              submit={(options) => api.call<Clip>(`/matches/${m.id}/clips`, {
                kind: asking.kind, steamid: asking.clip?.steamid ?? me, options,
                ...(asking.kind !== "montage" ? { round_number: asking.round } : asking.clip?.all_kills ? { all_kills: true } : { rounds: asking.clip?.rounds }),
              })} />
          )}
          {clips.length === 0 && <Text style={s.muted}>{t("noClips")}</Text>}
          <Text style={s.muted}>{t("recordNote")}</Text>
          {others.map((clip) => clip.status === "ready" && clip.url
            ? card(clip, `${m.map_name} · ${clip.kind === "montage" ? "montage" : t("round", { n: clip.round_number })}`, clip.kind === "montage" ? "Montage" : t("roundTag"), <><Text style={s.muted}>{clip.player_name} · {version(clip)}</Text>{edit(clip)}</>)
            : (
            <View key={clip.id} style={s.card}>
              <View style={s.row}>
                <Text style={s.bold}>{clip.kind === "montage" ? "Montage" : t("round", { n: clip.round_number })} · {clip.player_name}</Text>
                <Tag label={t(`cl.${clip.status}`)} color={clip.status === "ready" ? c.success : clip.status === "failed" ? c.error : c.cyan} />
              </View>
              {!!clip.error && <Text style={s.error}>{clip.error}</Text>}
            </View>
          ))}
        </>
        );
      }}
    </Page>
  );
}
