/* Every kill made with one weapon, match by match: watch what is recorded, record a round or all of a match's kills at once. */
import { useState } from "react";
import { Text, View } from "react-native";
import type { Clip, Video, WeaponKills, WeaponMatch } from "./api";
import { Link } from "./kit";
import { day, mapLabel, weaponName } from "./logic";
import { RecordDialog } from "./recordDialog";
import { c, s, Tag, useApp } from "./ui";
import { ClipCard } from "./video";

export function WeaponList({ weapon, data, reload }: { weapon: string; data: WeaponKills; reload: () => void }) {
  const { api, t, openMatch } = useApp();
  const [asking, setAsking] = useState<{ match: WeaponMatch; round: number | null; initial?: Video["options"] } | null>(null);
  const name = weaponName(weapon);
  const shown = (m: WeaponMatch, round: number | null, video: Video | null, title: string) => {
    if (video?.status === "ready" && video.url) return (
      <ClipCard id={video.id} matchId={m.match_id} format={video.options?.format} url={video.url} poster={video.poster_url} seconds={video.seconds} readyAt={video.ready_at} title={`${m.map} · ${title}`} tag={name} score={m.score} map={mapLabel(m.map)} date={day(m.at)}>
        {m.can_record && <Link title={t("again")} onPress={() => setAsking({ match: m, round, initial: video.options })} />}
      </ClipCard>
    );
    if (video) return <View style={{ flexDirection: "row" }}><Tag label={t(`cl.${video.status}` as "cl.queued")} color={c.cyan} /></View>;
    if (!m.can_record) return <Text style={s.muted}>{t("noDemo")}</Text>;
    return <Link title={round === null ? t("allOfThem", { w: name }) : t("record")} onPress={() => setAsking({ match: m, round })} />;
  };
  return (
    <>
      {asking && (
        <RecordDialog kind={asking.round === null ? "montage" : "moment"} initial={asking.initial}
          verticalOnly={asking.initial?.template === "hype"} close={() => setAsking(null)} done={() => { setAsking(null); reload(); }}
          title={`${asking.match.map} · ${asking.round === null ? name : `${t("round", { n: asking.round })} · ${name}`}`}
          submit={(options) => api.call<Clip>(`/matches/${asking.match.match_id}/clips`, {
            kind: asking.round === null ? "montage" : "moment", steamid: data.steamid, weapon, options, ...(asking.round === null ? {} : { round_number: asking.round }),
          })} />
      )}
      {data.matches.map((m) => (
        <View key={`m-${m.match_id}`} style={s.card}>
          <View style={s.row}><Text style={[s.bold, { flex: 1 }]}>{mapLabel(m.map)} · {day(m.at)}</Text><Tag label={`${name}: ${t("kills", { n: m.kills })}`} color={c.cyan} /></View>
          {shown(m, null, m.video, name)}
          {m.rounds.map((r) => (
            <View key={`r-${r.round}`} style={{ gap: 6, borderTopWidth: 1, borderColor: c.line, paddingTop: 8 }}>
              <Text style={s.text}>{t("round", { n: r.round })} · {t("kills", { n: r.kills })}{r.headshots ? ` · HS ${r.headshots}` : ""}</Text>
              {shown(m, r.round, r.video, t("round", { n: r.round }))}
            </View>
          ))}
          <Link title={t("open")} onPress={() => openMatch(m.match_id)} />
        </View>
      ))}
    </>
  );
}
