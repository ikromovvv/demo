import { ThumbsDown, ThumbsUp } from "lucide-react-native";
import { useRef, useState, type ComponentRef, type ReactNode } from "react";
import { ActivityIndicator, Pressable, ScrollView, Text, View } from "react-native";
import type { Clip, Highlight } from "../api";
import { Link } from "../kit";
import { RecordDialog } from "../recordDialog";
import { groupHighlightVideos, highlightPage, orderHighlightVideos, pinnedHighlights, type HighlightPagePin, type VideoGroup } from "../highlightPages";
import { mapLabel, weaponName } from "../logic";
import { Button, c, Page, Pills, s, Tag, useApp } from "../ui";
import { useSeenStatus } from "../seen";
import { ClipCard } from "../video";
import { WeaponList } from "../weapons";

// Entry frags and round-winning kills happen every round: "notable" leaves them out, as on the website.
const ROUTINE = ["entry_frag", "round_winner"];
const ORDER = ["ace", "4k", "clutch", "3k", "multi_kill", "wallbang", "noscope", "entry_frag", "round_winner"];

const LIVE = ["demos", "clips"] as const;

type RenderHighlight<T> = (item: T, onPlaybackChange: (open: boolean) => void) => ReactNode;
const videoKey = (group: VideoGroup) => group[0].clip_id;
const momentKey = (highlight: Highlight) => highlight.id;
const momentClip = (highlight: Highlight) => highlight.clip_url ? highlight.clip_id : null;

function HighlightPages<T>({ items, render, scrollToTop, keyOf, clipOf }: {
  items: readonly T[]; render: RenderHighlight<T>; scrollToTop: () => void;
  keyOf: (item: T) => number; clipOf: (item: T) => number | null;
}) {
  const { t, regional } = useApp();
  const [requested, setRequested] = useState(1);
  const [pin, setPin] = useState<HighlightPagePin | null>(null);
  const { page, pages, items: visible } = highlightPage(items, requested);
  const pinned = pinnedHighlights(items, pin, keyOf, clipOf);
  if (pin && !pinned) setPin(null);
  const displayed = pinned ?? visible;

  function onPlaybackChange(item: T, open: boolean) {
    const active = keyOf(item);
    const clip = clipOf(item);
    if (open && clip !== null) setPin({ active, clip, keys: displayed.map(keyOf) });
    if (!open) setPin((current) => current?.active === active && current.clip === clip ? null : current);
  }
  // Remember the clamped page so later results do not send the reader back to a discarded page.
  if (page !== requested) setRequested(page);

  function goTo(next: number) {
    setRequested(next);
    scrollToTop();
  }

  if (!items.length) return <Text style={s.muted}>{t("noHl")}</Text>;
  const pager = (announce: boolean) => pages > 1 && (
    <View style={[s.row, { flexWrap: "wrap", justifyContent: "space-between" }]}>
      <Button title={t("m.prevPage")} quiet disabled={page === 1} onPress={() => goTo(page - 1)} />
      <Text accessibilityLiveRegion={announce ? "polite" : "none"} style={s.muted}>{regional.number(page)} / {regional.number(pages)}</Text>
      <Button title={t("m.nextPage")} quiet disabled={page === pages} onPress={() => goTo(page + 1)} />
    </View>
  );
  return (
    <>
      {pager(true)}
      {displayed.map((item) => render(item, (open) => onPlaybackChange(item, open)))}
      {pager(false)}
    </>
  );
}

function VideoPages({ groups, render, seen, scrollToTop }: {
  groups: VideoGroup[]; render: RenderHighlight<VideoGroup>; seen: ReadonlySet<number>; scrollToTop: () => void;
}) {
  return <HighlightPages items={orderHighlightVideos(groups, seen, Date.now())} keyOf={videoKey} clipOf={videoKey}
    render={render} scrollToTop={scrollToTop} />;
}

export function Highlights() {
  const { api, t, openMatch, regional } = useApp();
  const scrollRef = useRef<ComponentRef<typeof ScrollView>>(null);
  const seen = useSeenStatus();
  const scrollToTop = () => scrollRef.current?.scrollTo({ y: 0, animated: false });
  const [type, setType] = useState("");
  const [weapon, setWeapon] = useState("");
  const [editing, setEditing] = useState<Highlight | null>(null);
  const [marks, setMarks] = useState<Record<number, string>>({});
  const mark = (h: Highlight, fb: "correct" | "wrong") => {
    const before = marks[h.id] ?? h.feedback;
    const next = before === fb ? "" : fb;
    setMarks((m) => ({ ...m, [h.id]: next }));
    api.rate(h.id, next).catch(() => setMarks((m) => ({ ...m, [h.id]: before })));
  };
  return (
    <Page scrollRef={scrollRef} key={weapon} get={(signal) => Promise.all([api.highlights(signal), api.weaponKills(weapon, signal)])} deps={[api, weapon]} live={LIVE} every={() => 60_000}>
      {([{ results, counts }, guns], reload) => {
        const notable = results.filter((h) => !ROUTINE.includes(h.type));
        const videos = groupHighlightVideos(results);
        const chosen = type === "video" && videos.length === 0 ? "all" : type || (videos.length ? "video" : "all");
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
              <Pills accent={c.cyan} value={weapon} onChange={setWeapon} items={[{ id: "", label: t("wpMoments") },
                ...Object.entries(guns.weapons).map(([w, n]) => ({ id: w, label: `${weaponName(w)} ${n}` }))]} />
            )}
            {weapon ? <WeaponList weapon={weapon} data={guns} reload={reload} /> : <>
            <Pills value={chosen} onChange={setType} items={[...(videos.length ? [{ id: "video", label: t("withVideo", { n: videos.length }) }] : []), { id: "all", label: t("notable", { n: notable.length }) },
              ...ORDER.filter((k) => counts[k]).map((k) => ({ id: k, label: `${k.replace("_", " ").toUpperCase()} ${counts[k]}` }))]} />
            {chosen === "video" && !seen.hydrated && <ActivityIndicator color={c.primary} />}
            {chosen === "video" ? seen.hydrated && <VideoPages groups={videos} seen={seen.clips} scrollToTop={scrollToTop} render={(group, onPlaybackChange) => {
              const h = group[0];
              return (
                <ClipCard key={h.clip_id} id={h.clip_id} matchId={h.match_id} format={h.clip_options?.format} url={h.clip_url} poster={h.poster_url} seconds={h.clip_seconds} readyAt={h.clip_ready_at}
                  title={t("round", { n: h.round })} tag={group.map((x) => x.label).join(", ")} score={h.score} map={mapLabel(h.map)} date={regional.date(h.at)} onPlaybackChange={onPlaybackChange}>
                  <Pressable accessibilityRole="button" onPress={() => openMatch(h.match_id)} style={{ borderWidth: 1, borderColor: c.line, borderRadius: 8, paddingHorizontal: 14, paddingVertical: 8 }}>
                    <Text style={[s.text, { fontSize: 12 }]}>{t("open")}</Text>
                  </Pressable>
                  <Link title={t("again")} onPress={() => setEditing(h)} />
                </ClipCard>
              );
            }} /> : <HighlightPages key={chosen} items={list} keyOf={momentKey} clipOf={momentClip} scrollToTop={scrollToTop} render={(h, onPlaybackChange) => {
              const fb = marks[h.id] ?? h.feedback;
              return (
                <View key={h.id} style={s.card}>
                  <View style={s.row}><Text style={[s.bold, { flex: 1 }]}>{h.label}</Text><Tag label={`R${h.round}`} color={c.muted} /></View>
                  <Text style={s.muted}>{mapLabel(h.map)} · {regional.date(h.at)} · {t("kills", { n: h.kills })}</Text>
                  {h.clip_url && h.clip_id && (
                    <ClipCard key={h.clip_id} id={h.clip_id} matchId={h.match_id} format={h.clip_options?.format} url={h.clip_url} poster={h.poster_url} seconds={h.clip_seconds} readyAt={h.clip_ready_at} title={t("round", { n: h.round })} map={mapLabel(h.map)} tag="" onPlaybackChange={onPlaybackChange}>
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
            }} />}
            </>}
          </>
        );
      }}
    </Page>
  );
}
