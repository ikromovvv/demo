import { ThumbsDown, ThumbsUp } from "lucide-react-native";
import { useState } from "react";
import { Pressable, Text, View } from "react-native";
import type { Clip, Highlight } from "../api";
import { Link } from "../kit";
import { RecordDialog } from "../recordDialog";
import { isNewClip, mapLabel, weaponName } from "../logic";
import { c, Page, Pills, s, Tag, useApp } from "../ui";
import { useSeen } from "../seen";
import { ClipCard } from "../video";
import { WeaponList } from "../weapons";

// Entry frags and round-winning kills happen every round: "notable" leaves them out, as on the website.
const ROUTINE = ["entry_frag", "round_winner"];
const ORDER = ["ace", "4k", "clutch", "3k", "multi_kill", "wallbang", "noscope", "entry_frag", "round_winner"];

const LIVE = ["demos", "clips"] as const;

export function Highlights() {
  const { api, t, openMatch, regional } = useApp();
  const [type, setType] = useState("");
  const [weapon, setWeapon] = useState("");
  const [editing, setEditing] = useState<Highlight | null>(null);
  const seen = useSeen();
  const [marks, setMarks] = useState<Record<number, string>>({});
  const mark = (h: Highlight, fb: "correct" | "wrong") => {
    const before = marks[h.id] ?? h.feedback;
    const next = before === fb ? "" : fb;
    setMarks((m) => ({ ...m, [h.id]: next }));
    api.rate(h.id, next).catch(() => setMarks((m) => ({ ...m, [h.id]: before })));
  };
  return (
    <Page key={weapon} get={(signal) => Promise.all([api.highlights(signal), api.weaponKills(weapon, signal)])} deps={[api, weapon]} live={LIVE} every={() => 10_000}>
      {([{ results, counts }, guns], reload) => {
        const notable = results.filter((h) => !ROUTINE.includes(h.type));
        // one card per video (several highlights of a round share it): new ones first, then the most recently recorded
        const byClip = new Map<number, Highlight[]>();
        for (const h of results) if (h.clip_url && h.clip_id) byClip.set(h.clip_id, [...(byClip.get(h.clip_id) ?? []), h]);
        const fresh = (h: Highlight) => isNewClip(h.clip_id!, h.clip_ready_at, seen, Date.now());
        const videos = [...byClip.values()].sort((a, b) => Number(fresh(b[0])) - Number(fresh(a[0])) || (b[0].clip_ready_at ?? "").localeCompare(a[0].clip_ready_at ?? ""));
        const chosen = type || (videos.length ? "video" : "all"); // open on the moments that can be watched
        const list = chosen === "video" ? [] : chosen === "all" ? notable : results.filter((h) => h.type === chosen);
        return (
          <>
            <Text style={s.h1}>{t("highlights")}</Text>
            {editing && (
              <RecordDialog initial={editing.clip_options}
                title={`${editing.map} · ${t("round", { n: editing.round })}`} close={() => setEditing(null)} done={() => { setEditing(null); reload(); }}
                submit={(options) => api.call<Clip>(`/matches/${editing.match_id}/clips`, { kind: "moment", steamid: editing.steamid, round_number: editing.round, options })} />
            )}
            {Object.keys(guns.weapons).length > 0 && (
              <Pills value={weapon} onChange={setWeapon} items={[{ id: "", label: t("wpMoments") },
                ...Object.entries(guns.weapons).map(([w, n]) => ({ id: w, label: `${weaponName(w)} ${n}` }))]} />
            )}
            {weapon ? <WeaponList weapon={weapon} data={guns} reload={reload} /> : <>
            <Pills value={chosen} onChange={setType} items={[...(videos.length ? [{ id: "video", label: t("withVideo", { n: videos.length }) }] : []), { id: "all", label: t("notable", { n: notable.length }) },
              ...ORDER.filter((k) => counts[k]).map((k) => ({ id: k, label: `${k.replace("_", " ").toUpperCase()} ${counts[k]}` }))]} />
            {chosen !== "video" && list.length === 0 && <Text style={s.muted}>{t("noHl")}</Text>}
            {chosen === "video" && videos.map((group) => {
              const h = group[0];
              return (
                <ClipCard key={h.clip_id} id={h.clip_id!} matchId={h.match_id} format={h.clip_options?.format} url={h.clip_url!} poster={h.poster_url} seconds={h.clip_seconds} readyAt={h.clip_ready_at}
                  title={`${h.map} · ${t("round", { n: h.round })}`} tag={group.map((x) => x.label).join(", ")} score={h.score} map={mapLabel(h.map)} date={regional.date(h.at)}>
                  <Link title={t("again")} onPress={() => setEditing(h)} />
                  <Pressable accessibilityRole="button" onPress={() => openMatch(h.match_id)} style={{ alignSelf: "flex-start", borderWidth: 1, borderColor: c.line, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 }}>
                    <Text style={[s.text, { fontSize: 12 }]}>{t("open")}</Text>
                  </Pressable>
                </ClipCard>
              );
            })}
            {list.slice(0, 60).map((h) => {
              const fb = marks[h.id] ?? h.feedback;
              return (
                <View key={h.id} style={s.card}>
                  <View style={s.row}><Text style={[s.bold, { flex: 1 }]}>{h.label}</Text><Tag label={`R${h.round}`} color={c.muted} /></View>
                  <Text style={s.muted}>{mapLabel(h.map)} · {regional.date(h.at)} · {t("kills", { n: h.kills })}</Text>
                  {h.clip_url && h.clip_id && (
                    <ClipCard id={h.clip_id} matchId={h.match_id} format={h.clip_options?.format} url={h.clip_url} poster={h.poster_url} seconds={h.clip_seconds} readyAt={h.clip_ready_at} title={`${h.map} · ${t("round", { n: h.round })}`} tag="">
                      <Link title={t("again")} onPress={() => setEditing(h)} />
                    </ClipCard>
                  )}
                  <View style={[s.row, { marginTop: 4 }]}>
                    <Pressable accessibilityRole="button" onPress={() => openMatch(h.match_id)} style={{ borderWidth: 1, borderColor: c.line, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 }}>
                      <Text style={[s.text, { fontSize: 12 }]}>{t("open")}</Text>
                    </Pressable>
                    <View style={{ flexDirection: "row", gap: 8 }}>
                      {([["correct", ThumbsUp, c.success, "rateOk"], ["wrong", ThumbsDown, c.error, "rateBad"]] as const).map(([v, Icon, color, label]) => (
                        <Pressable key={v} accessibilityRole="button" accessibilityLabel={t(label)} accessibilityState={{ selected: fb === v }} onPress={() => mark(h, v)}
                          style={{ borderWidth: 1, borderColor: fb === v ? color : c.line, borderRadius: 8, padding: 8 }}>
                          <Icon size={16} color={fb === v ? color : c.muted} />
                        </Pressable>
                      ))}
                    </View>
                  </View>
                </View>
              );
            })}
            </>}
          </>
        );
      }}
    </Page>
  );
}
