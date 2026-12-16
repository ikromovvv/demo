/* Clips are streamed from the server (it answers byte ranges, which the iPhone player needs). */
import { useEvent } from "expo";
import { useVideoPlayer, VideoView } from "expo-video";
import { Play } from "lucide-react-native";
import { useEffect, useState, type ReactNode } from "react";
import { Image, Modal, Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { duration, isNewClip } from "./logic";
import { markSeen, useSeen } from "./seen";
import { Button, c, F, s, Tag, useApp } from "./ui";

function Player({ uri, aspectRatio, retry }: { uri: string; aspectRatio: number; retry: () => void }) {
  const { t } = useApp();
  const { width, height } = useWindowDimensions();
  const player = useVideoPlayer(uri, (p) => { p.play(); });
  const { status } = useEvent(player, "statusChange", { status: player.status });
  const playerWidth = Math.min(Math.max(width - 24, 1), Math.max(height - 100, 1) * aspectRatio);
  return (
    <View style={{ gap: 10 }}>
      <VideoView player={player} style={{ width: playerWidth, aspectRatio, alignSelf: "center" }} contentFit="contain" nativeControls />
      {status === "loading" && <Text style={[s.muted, { textAlign: "center" }]}>{t("loadingVideo")}</Text>}
      {status === "error" && <Button title={t("retry")} onPress={retry} />}
    </View>
  );
}

function aspect(format: unknown): number {
  return format === "9:16" ? 9 / 16 : format === "4:3" ? 4 / 3 : 16 / 9;
}

type Playback = { url: string; format?: unknown; matchId?: number; clipId?: number };

function PlaybackModal({ url, format, matchId, clipId, close }: Playback & { close: () => void }) {
  const { api, t } = useApp();
  const [source, setSource] = useState<{ uri: string; format: unknown } | null>(null);
  const [attempt, setAttempt] = useState({ url });
  const retry = () => { setSource(null); setAttempt({ url }); };

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      const clip = matchId && clipId
        ? (await api.clips(matchId, controller.signal)).find((item) => item.id === clipId)
        : undefined;
      const path = matchId && clipId ? clip?.url : attempt.url;
      if (!controller.signal.aborted) {
        setSource({ uri: path ? new URL(path, api.base).toString() : "", format: clip?.options?.format ?? format });
      }
    };
    load().catch(() => { if (!controller.signal.aborted) setSource({ uri: "", format }); });
    return () => controller.abort();
  }, [api, attempt, matchId, clipId, format]);

  return (
    <Modal visible animationType="fade" transparent supportedOrientations={["portrait", "landscape"]} onRequestClose={close}>
      <View style={{ flex: 1, backgroundColor: "rgba(0,0,0,0.95)", justifyContent: "center", padding: 12, gap: 16 }}>
        {source === null ? <Text style={s.muted}>{t("loadingVideo")}</Text>
          : source.uri ? <Player uri={source.uri} aspectRatio={aspect(source.format)} retry={retry} />
          : <Button title={t("retry")} onPress={retry} />}
        <Pressable accessibilityRole="button" onPress={close} style={{ alignSelf: "center", borderWidth: 1, borderColor: c.line, borderRadius: 12, paddingHorizontal: 24, paddingVertical: 10 }}>
          <Text style={s.bold}>{t("close")}</Text>
        </Pressable>
      </View>
    </Modal>
  );
}

export function Watch(props: Playback) {
  const { t } = useApp();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button title={t("watch")} onPress={() => setOpen(true)} icon={<Play size={16} color="#fff" />} />
      {open && <PlaybackModal {...props} close={() => setOpen(false)} />}
    </>
  );
}

/** A video card with its poster, playback and match information. */
export function ClipCard({ id, url, poster, seconds, readyAt, title, tag, score, map, date, matchId, format, children }: {
  id: number; url: string; poster: string | null; seconds: number | null; readyAt: string | null; title: string; tag: string;
  score?: [number, number] | null; map?: string; date?: string; matchId?: number; format?: unknown; children?: ReactNode;
}) {
  const { api, t } = useApp();
  const seen = useSeen();
  const [open, setOpen] = useState(false);
  const fresh = isNewClip(id, readyAt, seen, Date.now());
  const full = (path: string) => new URL(path, api.base).toString();
  return (
    <View style={[s.card, { padding: 0, overflow: "hidden", gap: 0 }, fresh && { borderColor: c.primary }]}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${t("watch")}: ${title}`} onPress={() => { markSeen(id); setOpen(true); }}
        style={{ aspectRatio: 16 / 9, backgroundColor: c.elevated, alignItems: "center", justifyContent: "center" }}>
        {poster && <Image source={{ uri: full(poster) }} style={StyleSheet.absoluteFill} resizeMode="cover" />}
        <View style={v.play}><Play size={24} color="#fff" fill="#fff" /></View>
        {fresh && <Text style={[v.chip, v.fresh]}>{t("newClip")}</Text>}
        {!!seconds && <Text style={[v.chip, v.time]}>{duration(seconds)}</Text>}
      </Pressable>
      <View style={{ padding: 14, gap: 8 }}>
        <Text style={[s.bold, { fontSize: 16 }]}>{title}</Text>
        {!!tag && <View style={{ flexDirection: "row" }}><Tag label={tag} color={c.success} /></View>}
        {(score || map || date) && (
          <View style={[s.row, { borderTopWidth: 1, borderColor: c.line, paddingTop: 10 }]}>
            {score ? <Text style={[s.mono, { fontFamily: F.monoB, fontSize: 16, color: score[0] > score[1] ? c.success : score[0] < score[1] ? c.error : c.muted }]}>{score[0]}:{score[1]}</Text> : <View />}
            {!!map && <Text style={s.muted}>{map}</Text>}
            {!!date && <Text style={s.muted}>{date}</Text>}
          </View>
        )}
        {children}
      </View>
      {open && <PlaybackModal url={url} matchId={matchId} clipId={id} format={format} close={() => setOpen(false)} />}
    </View>
  );
}

const v = StyleSheet.create({
  play: { width: 58, height: 58, borderRadius: 29, backgroundColor: "rgba(0,0,0,0.55)", alignItems: "center", justifyContent: "center", paddingLeft: 4 },
  chip: { position: "absolute", color: "#fff", fontSize: 12, fontFamily: F.b, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8, overflow: "hidden" },
  fresh: { top: 10, left: 10, backgroundColor: c.primary },
  time: { bottom: 10, right: 10, backgroundColor: "rgba(0,0,0,0.75)", fontFamily: F.monoB },
});
